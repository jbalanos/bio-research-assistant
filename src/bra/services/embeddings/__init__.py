"""Vector embedding services for Bio Research Assistant.

This module provides vector embedding generation using transformer models
for semantic search and retrieval capabilities.
"""

from .embedding_service import EmbeddingService
from .bge_embedder import BGEEmbedder

__all__ = [
    "EmbeddingService",
    "BGEEmbedder",
]