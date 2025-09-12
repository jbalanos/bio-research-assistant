"""Search engine implementations for Bio Research Assistant.

This module provides search engine clients and utilities for:
- OpenSearch/Elasticsearch integration
- Index management and mapping generation
- Document transformation and query processing
"""

from .opensearch import OpenSearchClient, IndexMappingGenerator, DocumentTransformer, QueryBuilder
from .namespace import NamespaceManager, IndexLifecycleManager

__all__ = [
    "OpenSearchClient",
    "IndexMappingGenerator",
    "DocumentTransformer",
    "QueryBuilder",
    "NamespaceManager",
    "IndexLifecycleManager",
]