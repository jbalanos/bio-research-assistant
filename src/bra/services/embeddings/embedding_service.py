"""Abstract embedding service interface for Bio Research Assistant.

This module defines the contract for embedding generation services
that can be implemented with different transformer models.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
import time

from bra.models import Passage, EmbeddingConfig, EmbeddingResult, VectorEmbedding


class EmbeddingService(ABC):
    """Abstract base class for vector embedding generation services."""
    
    def __init__(self, config: Optional[EmbeddingConfig] = None):
        """Initialize embedding service with configuration.
        
        Args:
            config: Embedding configuration, uses default if not provided
        """
        self.config = config or EmbeddingConfig()
        self.model_name = self.config.model_name
        self.dimension = self.config.dimension
    
    @abstractmethod
    async def initialize(self) -> bool:
        """Initialize the embedding model and resources.
        
        Returns:
            True if initialization successful
            
        Raises:
            InitializationError: If model loading fails
        """
        pass
    
    @abstractmethod
    async def generate_embeddings(self, passages: List[Passage]) -> EmbeddingResult:
        """Generate vector embeddings for a list of passages.
        
        Args:
            passages: List of passages to generate embeddings for
            
        Returns:
            EmbeddingResult with generated vectors and statistics
            
        Raises:
            EmbeddingGenerationError: If embedding generation fails
        """
        pass
    
    @abstractmethod
    async def generate_single_embedding(self, text: str, passage_id: str) -> VectorEmbedding:
        """Generate vector embedding for a single text passage.
        
        Args:
            text: Text content to embed
            passage_id: Identifier for the passage
            
        Returns:
            VectorEmbedding with generated vector
            
        Raises:
            EmbeddingGenerationError: If embedding generation fails
        """
        pass
    
    def _create_embedding_result(self, embeddings: List[VectorEmbedding], 
                                processing_time: float,
                                errors: List[dict] = None) -> EmbeddingResult:
        """Create standardized embedding result.
        
        Args:
            embeddings: Generated embeddings
            processing_time: Time taken for processing
            errors: Any errors encountered
            
        Returns:
            EmbeddingResult with statistics
        """
        return EmbeddingResult(
            embeddings=embeddings,
            processed_count=len(embeddings),
            failed_count=len(errors) if errors else 0,
            model_info={
                "model_name": self.model_name,
                "dimension": self.dimension,
                "device": self.config.device
            },
            processing_time_seconds=processing_time,
            errors=errors or []
        )
    
    def _validate_passages(self, passages: List[Passage]) -> bool:
        """Validate input passages for embedding generation.
        
        Args:
            passages: List of passages to validate
            
        Returns:
            True if all passages are valid
        """
        if not passages:
            return False
            
        for passage in passages:
            if not passage.text or not passage.passage_id:
                return False
                
        return True