"""Document parser for Bio Research Assistant ingestion pipeline.

This module implements the parsing step that follows the PRD specification 
in doc_ai/PRDs/ingestion.pipeline/parser.md for abstract-only processing.
"""

import re
import html
import unicodedata
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass

from bra.models import CorpusDoc, Passage
from bra.models.ingestion import ParseResult


@dataclass
class ParsingConfig:
    """Configuration for document parsing."""
    max_single_passage_chars: int = 2000
    chunk_size: int = 1400
    overlap_size: int = 200
    min_quality_chars: int = 280
    min_quality_sentences: int = 2
    version: str = "1.0.0"


class AbstractParser:
    """Parser for abstract-only documents following PRD specification."""
    
    def __init__(self, config: Optional[ParsingConfig] = None):
        """Initialize parser with configuration."""
        self.config = config or ParsingConfig()
        
        # Inline citation patterns to remove (deterministic regex list)
        self.citation_patterns = [
            re.compile(r'\[\d+\]'),           # [1], [12], [123]
            re.compile(r'\[\d+\s*-\s*\d+\]'), # [1-5], [10 - 15]
            re.compile(r'\[\d+\s*,\s*\d+\]'), # [1, 2], [10, 15]
            re.compile(r'\(\d+\)'),           # (1), (12)
            re.compile(r'\(\w+\s+et\s+al\.?\s*,?\s*\d{4}\)'), # (Smith et al., 2023)
        ]
    
    def normalize_text(self, text: str) -> str:
        """Normalize text according to PRD specification.
        
        Args:
            text: Raw text to normalize
            
        Returns:
            Normalized text following deterministic rules
        """
        if not text:
            return ""
        
        # Step 1: Trim whitespace and collapse multiple spaces/newlines
        text = re.sub(r'\s+', ' ', text.strip())
        
        # Step 2: Unicode normalization (NFKC)
        text = unicodedata.normalize('NFKC', text)
        
        # Step 3: Decode HTML entities
        text = html.unescape(text)
        
        # Step 4: Strip inline citation brackets (deterministic)
        for pattern in self.citation_patterns:
            # Only remove if not part of scientific text (basic heuristic)
            text = pattern.sub('', text)
        
        # Final cleanup: remove extra spaces created by citation removal
        text = re.sub(r'\s+', ' ', text.strip())
        
        return text
    
    def calculate_quality_score(self, text: str) -> float:
        """Calculate quality score following PRD rules.
        
        Args:
            text: Normalized abstract text
            
        Returns:
            Quality score (0.0, 0.6, or 1.0)
        """
        if not text or not text.strip():
            return 0.0
        
        text_length = len(text)
        sentence_count = len([s for s in text.split('.') if s.strip()])
        
        # Check for "No abstract available" or similar
        if any(phrase in text.lower() for phrase in [
            'no abstract available',
            'abstract not available',
            'no abstract provided'
        ]):
            return 0.6
        
        # Quality score = 1.0 if substantial content
        if text_length >= self.config.min_quality_chars or sentence_count >= self.config.min_quality_sentences:
            return 1.0
        
        # Very short content
        if text_length < 50:
            return 0.0
        
        # Short but present
        return 0.6
    
    def create_passage_id(self, doc_id: str, section: str, start_offset: int, end_offset: int) -> str:
        """Create structured passage ID following PRD format.
        
        Args:
            doc_id: Document identifier
            section: Section name (always "Abstract" for I1)
            start_offset: Character start position
            end_offset: Character end position
            
        Returns:
            Formatted passage ID: {doc_id}#s={section}#c={start}-{end}
        """
        return f"{doc_id}#s={section}#c={start_offset}-{end_offset}"
    
    def chunk_text(self, text: str) -> List[Tuple[str, int, int]]:
        """Chunk text with overlap if it exceeds max single passage length.
        
        Args:
            text: Normalized text to chunk
            
        Returns:
            List of (chunk_text, start_offset, end_offset) tuples
        """
        if len(text) <= self.config.max_single_passage_chars:
            return [(text, 0, len(text))]
        
        chunks = []
        start = 0
        
        while start < len(text):
            # Calculate end position
            end = min(start + self.config.chunk_size, len(text))
            
            # Try to break at word boundary if not at end of text
            if end < len(text) and not text[end].isspace():
                # Look for last space within reasonable distance
                space_pos = text.rfind(' ', start + self.config.chunk_size - 100, end)
                if space_pos > start:
                    end = space_pos + 1  # Include the space
            
            chunk_text = text[start:end].strip()
            if chunk_text:  # Only add non-empty chunks
                chunks.append((chunk_text, start, end))
            
            # Move start position with overlap
            start = max(start + 1, end - self.config.overlap_size)
            
            # Prevent infinite loop
            if start >= len(text):
                break
        
        return chunks
    
    async def parse_document(self, corpus_doc: CorpusDoc) -> Tuple[List[Passage], ParseResult]:
        """Parse a CorpusDoc into Passages following PRD specification.
        
        Args:
            corpus_doc: Canonical document with abstract content
            
        Returns:
            Tuple of (passages list, parse result with stats/errors)
        """
        passages = []
        errors = []
        
        try:
            # Extract abstract text from sections
            abstract_text = ""
            for section in corpus_doc.sections:
                if section.get("name", "").lower() in ["abstract", ""]:
                    abstract_text = section.get("text", "")
                    break
            
            # If no abstract found, try using first section
            if not abstract_text and corpus_doc.sections:
                abstract_text = corpus_doc.sections[0].get("text", "")
            
            # Handle missing abstract
            if not abstract_text or not abstract_text.strip():
                errors.append({
                    "error_code": "no_abstract",
                    "reason": "Abstract missing or empty",
                    "doc_id": corpus_doc.doc_id
                })
                return passages, ParseResult(
                    input_count=1,
                    passages_created=0,
                    documents_skipped=1,
                    errors=errors,
                    config={
                        "chunk_size": self.config.chunk_size,
                        "overlap_size": self.config.overlap_size,
                        "parser_version": self.config.version
                    }
                )
            
            # Normalize the abstract text
            try:
                normalized_text = self.normalize_text(abstract_text)
            except Exception as e:
                errors.append({
                    "error_code": "normalization_failed",
                    "reason": f"Text normalization failed: {str(e)}",
                    "doc_id": corpus_doc.doc_id
                })
                return passages, ParseResult(
                    input_count=1,
                    passages_created=0,
                    documents_skipped=1,
                    errors=errors,
                    config={
                        "chunk_size": self.config.chunk_size,
                        "overlap_size": self.config.overlap_size,
                        "parser_version": self.config.version
                    }
                )
            
            # Calculate quality score
            quality_score = self.calculate_quality_score(normalized_text)
            
            # Skip if quality too low
            if quality_score == 0.0:
                errors.append({
                    "error_code": "quality_too_low",
                    "reason": "Abstract quality score 0.0 - skipping",
                    "doc_id": corpus_doc.doc_id
                })
                return passages, ParseResult(
                    input_count=1,
                    passages_created=0,
                    documents_skipped=1,
                    errors=errors,
                    config={
                        "chunk_size": self.config.chunk_size,
                        "overlap_size": self.config.overlap_size,
                        "parser_version": self.config.version
                    }
                )
            
            # Chunk the text
            chunks = self.chunk_text(normalized_text)
            
            # Create passages
            for chunk_text, start_offset, end_offset in chunks:
                passage_id = self.create_passage_id(
                    corpus_doc.doc_id, 
                    "Abstract", 
                    start_offset, 
                    end_offset
                )
                
                passage = Passage(
                    passage_id=passage_id,
                    doc_id=corpus_doc.doc_id,
                    section="Abstract",
                    text=chunk_text,
                    char_start=start_offset,
                    char_end=end_offset,
                    rank_scores={"quality_score": quality_score},
                    from_collection=corpus_doc.collection_id
                )
                
                passages.append(passage)
            
            # Create successful parse result
            result = ParseResult(
                input_count=1,
                passages_created=len(passages),
                documents_skipped=0,
                errors=errors,
                config={
                    "chunk_size": self.config.chunk_size,
                    "overlap_size": self.config.overlap_size,
                    "parser_version": self.config.version
                }
            )
            
            return passages, result
            
        except Exception as e:
            # Catch-all error handling
            errors.append({
                "error_code": "parsing_failed",
                "reason": f"Document parsing failed: {str(e)}",
                "doc_id": corpus_doc.doc_id
            })
            return [], ParseResult(
                input_count=1,
                passages_created=0,
                documents_skipped=1,
                errors=errors,
                config={
                    "chunk_size": self.config.chunk_size,
                    "overlap_size": self.config.overlap_size,
                    "parser_version": self.config.version
                }
            )


class DocumentParser:
    """Main document parser that orchestrates abstract parsing."""
    
    def __init__(self):
        """Initialize document parser."""
        self.abstract_parser = AbstractParser()
        self.version = "1.0.0"
    
    async def parse_documents(self, corpus_docs: List[CorpusDoc]) -> Tuple[List[Passage], Dict]:
        """Parse multiple CorpusDoc objects into Passages.
        
        Args:
            corpus_docs: List of canonical documents to parse
            
        Returns:
            Tuple of (all passages, aggregate statistics)
        """
        all_passages = []
        total_errors = []
        total_input = len(corpus_docs)
        total_passages = 0
        total_skipped = 0
        
        for corpus_doc in corpus_docs:
            passages, parse_result = await self.abstract_parser.parse_document(corpus_doc)
            all_passages.extend(passages)
            total_errors.extend(parse_result.errors)
            total_passages += parse_result.passages_created
            total_skipped += parse_result.documents_skipped
        
        # Aggregate statistics
        stats = {
            "input_documents": total_input,
            "passages_created": total_passages,
            "documents_skipped": total_skipped,
            "documents_processed": total_input - total_skipped,
            "errors": total_errors,
            "parser_version": self.version,
            "config": {
                "chunk_size": self.abstract_parser.config.chunk_size,
                "overlap_size": self.abstract_parser.config.overlap_size,
                "max_single_passage_chars": self.abstract_parser.config.max_single_passage_chars
            }
        }
        
        return all_passages, stats