"""Storage layer for Bio Research Assistant.

This module provides storage abstractions and implementations for:
- Search engines (OpenSearch, Elasticsearch)
- Document indexing and retrieval
- Vector storage and similarity search
"""

from .search.opensearch import OpenSearchClient, IndexMappingGenerator, DocumentTransformer, QueryBuilder
from .search.namespace import NamespaceManager, IndexLifecycleManager

__all__ = [
    "OpenSearchClient",
    "IndexMappingGenerator", 
    "DocumentTransformer",
    "QueryBuilder",
    "NamespaceManager",
    "IndexLifecycleManager",
]