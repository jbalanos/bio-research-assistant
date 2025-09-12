"""BioBERT NER Engine for Bio Research Assistant.

This module handles Named Entity Recognition using BioBERT models with windowing
support for long passages. Focuses on gene entities for iteration 1.
"""

from typing import List, Dict, Any, Optional, Tuple, Union
from dataclasses import dataclass, field
import logging
import time
from enum import Enum

from bra.models import Passage


class NERErrorCode(Enum):
    """Error codes for NER processing failures."""
    TOKENIZATION_FAILED = "tokenization_failed"
    MODEL_INFERENCE_FAILED = "model_inference_failed"
    SPAN_EXTRACTION_FAILED = "span_extraction_failed"
    WINDOW_PROCESSING_TIMEOUT = "window_processing_timeout"
    BATCH_SIZE_EXCEEDED = "batch_size_exceeded"


@dataclass
class NERError:
    """Represents an error during NER processing."""
    
    error_code: NERErrorCode
    message: str
    window_id: Optional[int] = None
    original_exception: Optional[Exception] = None


@dataclass
class NERSpan:
    """Internal representation of NER entity span."""
    
    label: str
    start: int
    end: int
    text: str
    score: float
    source_window: Optional[Dict[str, Any]] = None


@dataclass
class TextWindow:
    """Represents a text window for processing."""
    
    window_id: int
    text: str
    char_start: int
    char_end: int
    token_start: int
    token_end: int
    
    
@dataclass
class TokenizedWindow:
    """Tokenized window ready for model inference."""
    
    window: TextWindow
    input_ids: List[int]
    attention_mask: List[int]
    offset_mapping: List[Tuple[int, int]]


@dataclass
class WindowNERResult:
    """NER results for a single window."""
    
    window_id: int
    spans: List[NERSpan]
    processing_time_ms: float


@dataclass
class NERResult:
    """Result of NER processing for a passage."""
    
    passage_id: str
    model: Dict[str, str]
    spans: List[NERSpan]
    windows_processed: int
    total_processing_time_ms: float
    errors: List[NERError] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    @property
    def success(self) -> bool:
        """Check if NER processing was successful."""
        return len(self.errors) == 0
    
    @property
    def partial_success(self) -> bool:
        """Check if NER had partial success (some windows processed)."""
        return self.windows_processed > 0


class BioBERTNEREngine:
    """BioBERT-based Named Entity Recognition engine with windowing support."""
    
    def __init__(self, demo_mode: bool = True):
        """Initialize BioBERT NER engine.
        
        Args:
            demo_mode: If True, uses simulation; if False, loads real BioBERT model
            
        Note: Uses siddharthtumre/biobert-finetuned-ner model.
        """
        # Model configuration from tech spec
        self.model_name = "siddharthtumre/biobert-finetuned-ner"
        self.max_len = 512
        self.stride = 128
        self.batch_size = 32
        
        # Initialize model components (placeholders for iteration 2)
        self.tokenizer = None
        self.model = None
        self.pipeline = None
        
        # Configuration
        self.demo_mode = demo_mode
        self.logger = logging.getLogger(__name__)
        
        if not demo_mode:
            raise NotImplementedError("TODO: Initialize real BioBERT model and tokenizer")
    
    def set_deterministic_mode(self) -> None:
        """Enable deterministic processing for reproducible results.
        
        Note:
            Sets torch deterministic algorithms and disables dropout for inference.
        """
        """Set deterministic processing for reproducible results."""
        try:
            if not self.demo_mode:
                import torch
                
                # Set deterministic algorithms
                torch.use_deterministic_algorithms(True, warn_only=True)
                
                # Set random seeds
                torch.manual_seed(42)
                if torch.cuda.is_available():
                    torch.cuda.manual_seed_all(42)
                
                # Disable dropout and batch norm
                if self.model is not None:
                    self.model.eval()
                    for module in self.model.modules():
                        if hasattr(module, 'training'):
                            module.training = False
                
                self.logger.info("Deterministic mode enabled for reproducible results")
            else:
                self.logger.info("Deterministic mode: demo mode active")
                
        except ImportError:
            self.logger.warning("PyTorch not available, skipping deterministic setup")
        except Exception as e:
            self.logger.warning(f"Could not set deterministic mode: {e}")
    
    async def extract_entities_batch(self, passages: List[Passage]) -> List[NERResult]:
        """Extract entities from multiple passages efficiently.
        
        Args:
            passages: List of passages to process
            
        Returns:
            List of NER results for each passage
            
        Note:
            Processes passages in parallel while respecting batch size limits.
        """
        results = []
        
        for passage in passages:
            try:
                result = await self.extract_entities_from_passage(passage)
                results.append(result)
            except Exception as e:
                # Create error result for failed passage
                error_result = NERResult(
                    passage_id=passage.passage_id,
                    model={"name": self.model_name, "demo": self.demo_mode},
                    spans=[],
                    windows_processed=0,
                    total_processing_time_ms=0.0,
                    errors=[self._handle_processing_error(e)],
                    warnings=[]
                )
                results.append(error_result)
                self.logger.error(f"Failed to process passage {passage.passage_id}: {e}")
        
        return results
    
    def _handle_processing_error(self, error: Exception, window_id: Optional[int] = None) -> NERError:
        """Convert processing exception to structured error.
        
        Args:
            error: Exception that occurred
            window_id: Window ID where error occurred (if applicable)
            
        Returns:
            Structured NER error object
        """
        # Classify error based on exception type and message
        if isinstance(error, ValueError) and "token" in str(error).lower():
            error_code = NERErrorCode.TOKENIZATION_FAILED
        elif isinstance(error, RuntimeError) and any(term in str(error).lower() for term in ["model", "inference", "forward"]):
            error_code = NERErrorCode.MODEL_INFERENCE_FAILED
        elif isinstance(error, TimeoutError):
            error_code = NERErrorCode.WINDOW_PROCESSING_TIMEOUT
        elif isinstance(error, MemoryError) or "batch" in str(error).lower():
            error_code = NERErrorCode.BATCH_SIZE_EXCEEDED
        else:
            error_code = NERErrorCode.SPAN_EXTRACTION_FAILED
        
        return NERError(
            error_code=error_code,
            message=str(error),
            window_id=window_id,
            original_exception=error
        )
    
    async def extract_entities_from_passage(self, passage: Passage) -> NERResult:
        """Extract named entities from a single passage.
        
        Args:
            passage: Input passage to process
            
        Returns:
            NERResult with extracted entity spans
            
        Note:
            Uses windowing for passages longer than 512 tokens with 128-token stride.
            Focuses on gene entities for iteration 1 walking skeleton.
        """
        start_time = time.time()
        result = NERResult(
            passage_id=passage.passage_id,
            model={"name": self.model_name, "demo": self.demo_mode},
            spans=[],
            windows_processed=0,
            total_processing_time_ms=0.0,
            errors=[],
            warnings=[]
        )
        
        try:
            if self.demo_mode:
                # Use simulated processing for iteration 2 testing
                return self._simulate_ner_extraction_v2(passage)
            
            # Real BioBERT windowing pipeline
            # Step 1: Create text windows
            text_windows = self._create_text_windows(passage.text)
            
            # Step 2: Tokenize windows
            tokenized_windows = self._tokenize_windows(text_windows)
            
            # Step 3: Process windows in batches
            all_window_results = []
            for i in range(0, len(tokenized_windows), self.batch_size):
                batch = tokenized_windows[i:i + self.batch_size]
                batch_results = await self._process_windows_batch(batch)
                all_window_results.extend(batch_results)
            
            # Step 4: Merge results across windows
            merged_spans = self._merge_window_results(all_window_results, passage.text)
            
            # Update result
            result.spans = merged_spans
            result.windows_processed = len(text_windows)
            
        except Exception as e:
            error = self._handle_processing_error(e)
            result.errors.append(error)
            self.logger.error(f"NER processing failed for passage {passage.passage_id}: {e}")
        
        result.total_processing_time_ms = (time.time() - start_time) * 1000
        return result
    
    def _simulate_ner_extraction(self, passage: Passage) -> NERResult:
        """Simulate BioBERT NER extraction for walking skeleton.
        
        Args:
            passage: Input passage
            
        Returns:
            NERResult with simulated gene entity spans
        """
        import re
        
        # Known genes to detect (matching HGNC registry)
        gene_patterns = {
            "BRCA1": r'\bBRCA1\b',
            "TP53": r'\bTP53\b', 
            "EGFR": r'\bEGFR\b',
            "MYC": r'\bMYC\b',
            "PIK3CA": r'\bPIK3CA\b',
            "P53": r'\bp53\b'  # Alternative form
        }
        
        spans = []
        text = passage.text
        
        for gene_name, pattern in gene_patterns.items():
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                spans.append(NERSpan(
                    label="GENE",
                    start=match.start(),
                    end=match.end(),
                    text=match.group(),
                    score=0.9  # High confidence for exact matches
                ))
        
        return NERResult(
            passage_id=passage.passage_id,
            model={"name": self.model_name, "demo": True},
            spans=spans,
            windows_processed=1,
            total_processing_time_ms=50.0,  # Simulate processing time
            errors=[],
            warnings=[]
        )
    
    def _simulate_ner_extraction_v2(self, passage: Passage) -> NERResult:
        """Enhanced simulation for iteration 2 with windowing awareness.
        
        Args:
            passage: Input passage
            
        Returns:
            NERResult with simulated windowing metrics
        """
        # Simulate windowing decision
        text_length = len(passage.text)
        estimated_windows = max(1, text_length // 2000)  # Rough estimate
        
        # Use original simulation for entity detection
        old_result = self._simulate_ner_extraction(passage)
        
        # Enhance with iteration 2 features
        return NERResult(
            passage_id=passage.passage_id,
            model={"name": self.model_name, "demo": True, "windowing": True},
            spans=old_result.spans,
            windows_processed=estimated_windows,
            total_processing_time_ms=estimated_windows * 75.0,  # Simulate per-window time
            errors=[],
            warnings=[] if estimated_windows == 1 else ["Long passage processed with windowing"]
        )
    
    def _make_windows(self, text: str, max_len: int = 512, stride: int = 128) -> List[Tuple[str, int]]:
        """Create overlapping text windows for processing long passages.
        
        Args:
            text: Input text to window
            max_len: Maximum tokens per window
            stride: Token overlap between windows
            
        Returns:
            List of (window_text, char_offset) tuples
        """
        # For iteration 1, simple implementation
        # Real implementation would use tokenizer for proper token-based windowing
        if len(text) <= max_len * 4:  # Rough character-to-token ratio
            return [(text, 0)]
        
        # Simple character-based windowing for demo
        windows = []
        char_stride = stride * 4  # Rough conversion
        window_size = max_len * 4
        
        start = 0
        while start < len(text):
            end = min(start + window_size, len(text))
            windows.append((text[start:end], start))
            
            if end == len(text):
                break
            start += char_stride
        
        return windows
    
    def _create_text_windows(self, text: str) -> List[TextWindow]:
        """Create overlapping text windows with proper token boundaries.
        
        Args:
            text: Input text to window
            
        Returns:
            List of TextWindow objects with proper token alignment
            
        Note:
            Iteration 2: Uses real tokenizer for precise token boundaries
        """
        # Real tokenizer-based windowing implementation
        if self.tokenizer is None:
            # Initialize tokenizer if not already done
            try:
                from transformers import AutoTokenizer
                self.tokenizer = AutoTokenizer.from_pretrained(self.model_name, use_fast=True)
            except ImportError:
                raise RuntimeError("transformers library required for tokenizer-based windowing")
            except Exception as e:
                raise RuntimeError(f"Failed to load tokenizer for {self.model_name}: {e}")
        
        # Tokenize the full text to get token boundaries
        encoding = self.tokenizer(
            text, 
            return_offsets_mapping=True, 
            add_special_tokens=False,
            return_tensors=None
        )
        
        token_offsets = encoding["offset_mapping"]
        n_tokens = len(token_offsets)
        
        # If text fits in one window
        usable_tokens = self.max_len - 2  # Account for [CLS] and [SEP]
        if n_tokens <= usable_tokens:
            return [TextWindow(
                window_id=0,
                text=text,
                char_start=0,
                char_end=len(text),
                token_start=0,
                token_end=n_tokens
            )]
        
        # Create overlapping windows
        windows = []
        window_id = 0
        start_token = 0
        
        while start_token < n_tokens:
            end_token = min(start_token + usable_tokens, n_tokens)
            
            # Get character boundaries from token offsets
            char_start = token_offsets[start_token][0]
            char_end = token_offsets[end_token - 1][1]
            
            window_text = text[char_start:char_end]
            
            windows.append(TextWindow(
                window_id=window_id,
                text=window_text,
                char_start=char_start,
                char_end=char_end,
                token_start=start_token,
                token_end=end_token
            ))
            
            if end_token == n_tokens:
                break
            
            # Move forward by stride, but ensure we don't go backwards
            start_token = max(start_token + 1, end_token - self.stride)
            window_id += 1
        
        return windows
    
    def _tokenize_windows(self, windows: List[TextWindow]) -> List[TokenizedWindow]:
        """Tokenize text windows for model input.
        
        Args:
            windows: List of text windows to tokenize
            
        Returns:
            List of tokenized windows ready for model inference
        """
        tokenized_windows = []
        
        for window in windows:
            try:
                # Tokenize with proper special tokens and padding
                encoding = self.tokenizer(
                    window.text,
                    max_length=self.max_len,
                    padding="max_length",
                    truncation=True,
                    return_offsets_mapping=True,
                    return_tensors=None
                )
                
                tokenized_windows.append(TokenizedWindow(
                    window=window,
                    input_ids=encoding["input_ids"],
                    attention_mask=encoding["attention_mask"],
                    offset_mapping=encoding["offset_mapping"]
                ))
                
            except Exception as e:
                # Log error but continue with other windows
                self.logger.warning(f"Failed to tokenize window {window.window_id}: {e}")
                continue
        
        return tokenized_windows
    
    async def _process_windows_batch(self, tokenized_windows: List[TokenizedWindow]) -> List[WindowNERResult]:
        """Process multiple windows through BioBERT model.
        
        Args:
            tokenized_windows: Batch of tokenized windows
            
        Returns:
            NER results for each window
        """
        if not tokenized_windows:
            return []
        
        results = []
        
        if self.demo_mode:
            # Simulate batch processing for demo mode
            for tok_window in tokenized_windows:
                start_time = time.time()
                
                # Simulate entity detection in window text
                spans = []
                window_text = tok_window.window.text
                
                # Apply our gene patterns to window text
                gene_patterns = {
                    "BRCA1": r'\bBRCA1\b',
                    "TP53": r'\bTP53\b', 
                    "EGFR": r'\bEGFR\b',
                    "MYC": r'\bMYC\b',
                    "PIK3CA": r'\bPIK3CA\b',
                    "P53": r'\bp53\b'
                }
                
                import re
                for gene_name, pattern in gene_patterns.items():
                    matches = re.finditer(pattern, window_text, re.IGNORECASE)
                    for match in matches:
                        # Convert window-relative offsets to passage-absolute offsets
                        abs_start = tok_window.window.char_start + match.start()
                        abs_end = tok_window.window.char_start + match.end()
                        
                        spans.append(NERSpan(
                            label="GENE",
                            start=abs_start,
                            end=abs_end,
                            text=match.group(),
                            score=0.9,
                            source_window={"window_id": tok_window.window.window_id}
                        ))
                
                processing_time = (time.time() - start_time) * 1000
                results.append(WindowNERResult(
                    window_id=tok_window.window.window_id,
                    spans=spans,
                    processing_time_ms=processing_time
                ))
        else:
            # Real BioBERT model inference
            if self.pipeline is None:
                try:
                    from transformers import AutoModelForTokenClassification, TokenClassificationPipeline
                    
                    model = AutoModelForTokenClassification.from_pretrained(self.model_name)
                    model.eval()
                    
                    self.pipeline = TokenClassificationPipeline(
                        model=model,
                        tokenizer=self.tokenizer,
                        aggregation_strategy="simple",
                        device=-1 if not hasattr(self, '_use_gpu') else 0
                    )
                except Exception as e:
                    raise RuntimeError(f"Failed to initialize BioBERT pipeline: {e}")
            
            # Process batch
            try:
                batch_texts = [tok_window.window.text for tok_window in tokenized_windows]
                batch_predictions = self.pipeline(batch_texts, batch_size=len(batch_texts))
                
                # Ensure predictions is list of lists
                if not isinstance(batch_predictions[0], list):
                    batch_predictions = [batch_predictions]
                
                # Process results for each window
                for i, (tok_window, predictions) in enumerate(zip(tokenized_windows, batch_predictions)):
                    start_time = time.time()
                    
                    spans = []
                    for pred in predictions:
                        # Convert to absolute passage coordinates
                        abs_start = tok_window.window.char_start + pred["start"]
                        abs_end = tok_window.window.char_start + pred["end"]
                        
                        spans.append(NERSpan(
                            label=pred.get("entity_group", pred.get("entity", "UNKNOWN")),
                            start=abs_start,
                            end=abs_end,
                            text=pred.get("word", ""),
                            score=float(pred["score"]),
                            source_window={"window_id": tok_window.window.window_id}
                        ))
                    
                    processing_time = (time.time() - start_time) * 1000
                    results.append(WindowNERResult(
                        window_id=tok_window.window.window_id,
                        spans=spans,
                        processing_time_ms=processing_time
                    ))
                    
            except Exception as e:
                # Create error results for all windows
                for tok_window in tokenized_windows:
                    results.append(WindowNERResult(
                        window_id=tok_window.window.window_id,
                        spans=[],
                        processing_time_ms=0.0
                    ))
                raise RuntimeError(f"Batch inference failed: {e}")
        
        return results
    
    def _merge_window_results(self, window_results: List[WindowNERResult], original_text: str) -> List[NERSpan]:
        """Merge NER results from all windows, handling overlaps.
        
        Args:
            window_results: Results from individual windows
            original_text: Original passage text
            
        Returns:
            Merged and deduplicated NER spans
        """
        if not window_results:
            return []
        
        # Collect all spans from all windows
        all_spans = []
        for window_result in window_results:
            all_spans.extend(window_result.spans)
        
        if not all_spans:
            return []
        
        # Sort spans by start position and entity type
        sorted_spans = sorted(all_spans, key=lambda x: (x.start, x.end, x.label))
        
        # Merge overlapping spans of same type
        merged_spans = [sorted_spans[0]]
        
        for current_span in sorted_spans[1:]:
            last_merged = merged_spans[-1]
            
            # Check if spans overlap and are same entity type
            if (current_span.label == last_merged.label and 
                self._spans_overlap(current_span, last_merged)):
                
                # Calculate IoU for overlap decision
                iou = self._calculate_span_iou(current_span, last_merged)
                
                if iou >= 0.5:  # Merge if significant overlap
                    # Merge spans - keep higher confidence and extend boundaries
                    if current_span.score > last_merged.score:
                        # Update text from higher confidence span
                        start = min(last_merged.start, current_span.start)
                        end = max(last_merged.end, current_span.end)
                        last_merged.text = original_text[start:end] if start >= 0 and end <= len(original_text) else current_span.text
                        last_merged.score = current_span.score
                    
                    # Extend boundaries
                    last_merged.start = min(last_merged.start, current_span.start)
                    last_merged.end = max(last_merged.end, current_span.end)
                else:
                    # Low overlap, keep as separate entity
                    merged_spans.append(current_span)
            else:
                # Different entity type or no overlap
                merged_spans.append(current_span)
        
        # Final validation and cleanup
        valid_spans = []
        for span in merged_spans:
            # Ensure span boundaries are valid
            if (0 <= span.start < span.end <= len(original_text) and 
                span.end > span.start):
                
                # Update text to match final boundaries
                span.text = original_text[span.start:span.end]
                valid_spans.append(span)
        
        return valid_spans
    
    def _spans_overlap(self, span1: NERSpan, span2: NERSpan) -> bool:
        """Check if two spans overlap."""
        return not (span1.end <= span2.start or span2.end <= span1.start)
    
    def _calculate_span_iou(self, span1: NERSpan, span2: NERSpan) -> float:
        """Calculate Intersection over Union for two spans."""
        # Calculate intersection
        intersection_start = max(span1.start, span2.start)
        intersection_end = min(span1.end, span2.end)
        intersection = max(0, intersection_end - intersection_start)
        
        # Calculate union
        union_start = min(span1.start, span2.start)
        union_end = max(span1.end, span2.end)
        union = union_end - union_start
        
        # Avoid division by zero
        if union == 0:
            return 0.0
        
        return intersection / union
    
    def _merge_doc_spans(self, spans: List[Dict[str, Any]], original_text: str) -> List[Dict[str, Any]]:
        """Legacy merge function - kept for backward compatibility.
        
        Args:
            spans: Raw entity spans from windowed processing
            original_text: Original passage text for validation
            
        Returns:
            Merged and deduplicated entity spans
        """
        if not spans:
            return []
        
        # Sort spans by start position
        sorted_spans = sorted(spans, key=lambda x: (x["start"], x["end"], x["entity"]))
        merged = [sorted_spans[0].copy()]
        
        for span in sorted_spans[1:]:
            last_merged = merged[-1]
            
            # Check for overlap and same entity type
            if (span["entity"] == last_merged["entity"] and 
                span["start"] <= last_merged["end"]):
                
                # Merge spans - use higher confidence
                if span["score"] > last_merged["score"]:
                    last_merged["text"] = original_text[span["start"]:span["end"]]
                    last_merged["score"] = span["score"]
                
                # Extend boundaries
                last_merged["start"] = min(last_merged["start"], span["start"])
                last_merged["end"] = max(last_merged["end"], span["end"])
            else:
                # No overlap, add as new span
                merged.append(span.copy())
        
        return merged