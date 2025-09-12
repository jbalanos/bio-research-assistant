"""BGE embedding service implementation for Bio Research Assistant.

This module implements the BGE (Beijing Academy of Artificial Intelligence) embedding model
'bge-base-en-v1.5' for generating 768-dimensional vector embeddings.
"""

from typing import List, Optional
import time
import logging
import numpy as np

from bra.models import Passage, EmbeddingConfig, EmbeddingResult, VectorEmbedding
from .embedding_service import EmbeddingService

try:
    from transformers import AutoTokenizer, AutoModel
    import torch
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    AutoTokenizer = None
    AutoModel = None
    torch = None

logger = logging.getLogger(__name__)


class BGEEmbedder(EmbeddingService):
    """BGE embedding service using bge-base-en-v1.5 model."""
    
    def __init__(self, config: Optional[EmbeddingConfig] = None):
        """Initialize BGE embedder with configuration.
        
        Args:
            config: Embedding configuration, uses BGE defaults if not provided
        """
        # Set BGE-specific defaults
        if config is None:
            config = EmbeddingConfig(
                model_name="BAAI/bge-base-en-v1.5",
                dimension=768,
                max_sequence_length=512,
                batch_size=32,
                device="cpu"
            )
        
        super().__init__(config)
        self.model = None
        self.tokenizer = None
    
    async def initialize(self) -> bool:
        """Initialize the BGE model and tokenizer.
        
        Returns:
            True if initialization successful
            
        Raises:
            InitializationError: If model loading fails
        """
        logger.info(f"Initializing BGE embedder: {self.config.model_name}")
        logger.info(f"Target dimension: {self.config.dimension}")
        logger.info(f"Device: {self.config.device}")
        
        if not TRANSFORMERS_AVAILABLE:
            logger.warning("Transformers library not available. Using mock embeddings.")
            # Use mock initialization for environments without transformers
            self.model = {"model_name": self.config.model_name, "status": "mock"}
            self.tokenizer = {"status": "mock"}
            return True
        
        try:
            # Load the BGE model and tokenizer
            logger.info("Loading BGE model and tokenizer...")
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.config.model_name,
                trust_remote_code=True
            )
            self.model = AutoModel.from_pretrained(
                self.config.model_name,
                trust_remote_code=True
            )
            
            # Set device
            if self.config.device == "cuda" and torch.cuda.is_available():
                self.model = self.model.cuda()
                logger.info("Using CUDA for BGE model")
            else:
                self.model = self.model.cpu()
                logger.info("Using CPU for BGE model")
            
            # Set model to evaluation mode
            self.model.eval()
            
            # Test with a sample input to verify model works
            test_input = "This is a test sentence."
            test_embedding = await self._encode_text(test_input)
            
            if test_embedding is not None and len(test_embedding) == self.config.dimension:
                logger.info(f"✅ BGE model initialized successfully")
                logger.info(f"   Model: {self.config.model_name}")
                logger.info(f"   Dimension: {len(test_embedding)}")
                logger.info(f"   Device: {next(self.model.parameters()).device}")
                return True
            else:
                logger.error(f"Model test failed - expected {self.config.dimension} dimensions, got {len(test_embedding) if test_embedding else 'None'}")
                raise RuntimeError(f"BGE model validation failed")
            
        except Exception as e:
            logger.error(f"BGE embedder initialization failed: {e}")
            # Only use mock mode if transformers is unavailable or explicitly requested
            # For production, we want real embeddings
            if hasattr(self.config, 'allow_mock') and self.config.allow_mock:
                logger.warning("Falling back to mock embeddings mode")
                self.model = {"model_name": self.config.model_name, "status": "mock"}
                self.tokenizer = {"status": "mock"}
                return True
            else:
                raise RuntimeError(f"BGE embedder initialization failed and mock mode not allowed: {e}") from e
    
    async def generate_embeddings(self, passages: List[Passage]) -> EmbeddingResult:
        """Generate BGE embeddings for a list of passages.
        
        Args:
            passages: List of passages to generate embeddings for
            
        Returns:
            EmbeddingResult with generated vectors and statistics
            
        Raises:
            EmbeddingGenerationError: If embedding generation fails
        """
        start_time = time.time()
        
        # Validate input
        if not self._validate_passages(passages):
            raise ValueError("Invalid passages provided for embedding generation")
        
        if self.model is None:
            raise RuntimeError("BGE embedder not initialized. Call initialize() first.")
        
        try:
            embeddings = []
            errors = []
            
            # Process passages in batches
            batch_size = self.config.batch_size
            for i in range(0, len(passages), batch_size):
                batch = passages[i:i + batch_size]
                batch_embeddings, batch_errors = await self._process_batch(batch)
                embeddings.extend(batch_embeddings)
                errors.extend(batch_errors)
            
            processing_time = time.time() - start_time
            logger.info(f"Generated {len(embeddings)} embeddings in {processing_time:.2f}s")
            
            return self._create_embedding_result(embeddings, processing_time, errors)
            
        except Exception as e:
            logger.error(f"BGE embedding generation failed: {e}")
            raise Exception(f"BGE embedding error: {e}") from e
    
    async def generate_single_embedding(self, text: str, passage_id: str) -> VectorEmbedding:
        """Generate BGE embedding for a single text passage.
        
        Args:
            text: Text content to embed
            passage_id: Identifier for the passage
            
        Returns:
            VectorEmbedding with generated vector
            
        Raises:
            EmbeddingGenerationError: If embedding generation fails
        """
        if self.model is None:
            raise RuntimeError("BGE embedder not initialized. Call initialize() first.")
        
        try:
            # Check if we're in mock mode
            if isinstance(self.model, dict) and self.model.get("status") == "mock":
                # Generate realistic-looking mock vector instead of all zeros
                np.random.seed(hash(text) % (2**32))  # Deterministic based on text
                mock_vector = np.random.normal(0, 0.1, self.config.dimension)
                mock_vector = mock_vector / np.linalg.norm(mock_vector)  # Normalize
                
                return VectorEmbedding(
                    passage_id=passage_id,
                    vector=mock_vector.tolist(),
                    model_name=self.config.model_name,
                    dimension=self.config.dimension
                )
            
            # Generate real embedding using BGE model
            embedding = await self._encode_text(text)
            
            if embedding is None:
                raise Exception("Failed to generate embedding")
            
            return VectorEmbedding(
                passage_id=passage_id,
                vector=embedding,
                model_name=self.config.model_name,
                dimension=self.config.dimension
            )
            
        except Exception as e:
            logger.error(f"Single embedding generation failed for {passage_id}: {e}")
            raise Exception(f"BGE single embedding error: {e}") from e
    
    async def _encode_text(self, text: str) -> Optional[List[float]]:
        """Encode text using the BGE model.
        
        Args:
            text: Text to encode
            
        Returns:
            List of embedding values or None if encoding fails
        """
        if not TRANSFORMERS_AVAILABLE or isinstance(self.model, dict):
            return None
        
        try:
            # Tokenize the input text
            inputs = self.tokenizer(
                text,
                max_length=self.config.max_sequence_length,
                padding=True,
                truncation=True,
                return_tensors="pt"
            )
            
            # Move inputs to the same device as model
            device = next(self.model.parameters()).device
            inputs = {k: v.to(device) for k, v in inputs.items()}
            
            # Generate embeddings
            with torch.no_grad():
                outputs = self.model(**inputs)
                # Use [CLS] token embedding (first token) for BGE models
                embeddings = outputs.last_hidden_state[:, 0]  # Shape: [batch_size, hidden_size]
                
                # Normalize embeddings (BGE models benefit from normalization)
                embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
                
                # Convert to CPU and numpy, then to list
                embedding_vector = embeddings.cpu().numpy()[0].tolist()
                
                return embedding_vector
                
        except Exception as e:
            logger.error(f"Text encoding failed: {e}")
            return None
    
    async def _process_batch(self, batch: List[Passage]) -> tuple:
        """Process a batch of passages for embedding generation.
        
        Args:
            batch: Batch of passages to process
            
        Returns:
            Tuple of (embeddings, errors)
        """
        embeddings = []
        errors = []
        
        for passage in batch:
            try:
                embedding = await self.generate_single_embedding(passage.text, passage.passage_id)
                embeddings.append(embedding)
            except Exception as e:
                errors.append({
                    "passage_id": passage.passage_id,
                    "error": str(e)
                })
        
        return embeddings, errors
    
    def get_model_info(self) -> dict:
        """Get information about the BGE model.
        
        Returns:
            Dictionary with model metadata
        """
        return {
            "model_name": self.config.model_name,
            "dimension": self.config.dimension,
            "max_sequence_length": self.config.max_sequence_length,
            "batch_size": self.config.batch_size,
            "device": self.config.device,
            "initialized": self.model is not None
        }