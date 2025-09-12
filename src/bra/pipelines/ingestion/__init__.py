"""Ingestion pipeline components for Bio Research Assistant.

This module contains all components for the offline batch processing pipeline:
- Connectors: Source acquisition from PubMed/PMC/PDFs
- Canonicalizer: Document identity resolution and merging (new PRD-based implementation)
- Deduplicator: Legacy document deduplication (deprecated)
- Parser: Abstract parsing and passage creation (new PRD-based implementation)
- Passageizer: Text chunking with overlap (legacy, bypassed for I1)
- Enricher: Biomedical entity extraction and normalization  
- Indexer: OpenSearch indexing and collection management
"""


# from .deduplicator import DocumentDeduplicator  # Legacy - deprecated - not implemented
from .canonicalizer import DocumentIdCanonicalizer  # New PRD-based implementation
from .parser import DocumentParser  # New PRD-based parser
from .passageizer import Passageizer
from .enricher import BiomedicalEnricher
from .indexer import OpenSearchIndexer

__all__ = [
    # "DocumentDeduplicator",  # Legacy - not implemented
    "DocumentIdCanonicalizer",  # New
    "DocumentParser",
    "Passageizer",
    "BiomedicalEnricher",
    "OpenSearchIndexer",
]