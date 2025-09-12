"""Ingestion pipeline data models for Bio Research Assistant.

This module defines the data structures used in the offline batch processing pipeline.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any, Union
from enum import Enum

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    """Document source types for ingestion."""
    PUBMED = "pubmed"
    EUROPEPMC = "europepmc"
    PDF_UPLOAD = "pdf_upload"
    ARXIV = "arxiv"  # Future extension


class ProcessingStatus(str, Enum):
    """Status of processing for batch operations."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"  # Some documents processed successfully


class RawDocument(BaseModel):
    """Raw document from external sources before processing."""
    
    source_id: str = Field(..., description="ID from source system (PMID, DOI, etc.)")
    source_type: SourceType = Field(..., description="Type of source")
    content: Union[str, bytes] = Field(..., description="Raw content (text or binary)")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Source metadata")
    retrieved_at: datetime = Field(default_factory=datetime.utcnow, description="When fetched")
    content_type: str = Field(default="text/plain", description="MIME type of content")
    
    class Config:
        arbitrary_types_allowed = True


class SourceConfig(BaseModel):
    """Configuration for source connectors."""
    
    source_type: SourceType = Field(..., description="Type of source to connect")
    filters: Dict[str, Any] = Field(default_factory=dict, description="Search/filter parameters")
    batch_size: int = Field(default=100, description="Documents per batch")
    max_documents: Optional[int] = Field(None, description="Maximum documents to process")
    collection_id: str = Field(default="public", description="Target collection")
    user_id: Optional[str] = Field(None, description="User ID for private collections")
    
    # Source-specific parameters
    query: Optional[str] = Field(None, description="Search query for PubMed/PMC")
    date_range: Optional[Dict[str, str]] = Field(None, description="Date filters")
    journal_filters: List[str] = Field(default_factory=list, description="Journal restrictions")
    mesh_terms: List[str] = Field(default_factory=list, description="MeSH term filters")


class ParsedDocument(BaseModel):
    """Document after parsing and section extraction."""
    
    raw_doc_id: str = Field(..., description="Reference to source RawDocument")
    canonical_id: str = Field(..., description="Canonical document identifier")
    title: str = Field(..., description="Document title")
    authors: List[str] = Field(default_factory=list, description="Author list")
    journal: str = Field(default="", description="Journal name")
    year: Optional[int] = Field(None, description="Publication year")
    abstract: str = Field(default="", description="Abstract text")
    sections: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Sections with name and text"
    )
    doi: Optional[str] = Field(None, description="DOI if available")
    pmid: Optional[str] = Field(None, description="PMID if available")
    pmcid: Optional[str] = Field(None, description="PMCID if available")
    quality_score: float = Field(default=0.0, description="Parsing quality score")
    parse_errors: List[str] = Field(default_factory=list, description="Parsing issues")


class BatchResult(BaseModel):
    """Result of a batch ingestion operation."""
    
    batch_id: str = Field(..., description="Unique batch identifier")
    source_config: SourceConfig = Field(..., description="Configuration used")
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = Field(None)
    status: ProcessingStatus = Field(default=ProcessingStatus.PENDING)
    
    # Metrics
    documents_fetched: int = Field(default=0)
    documents_parsed: int = Field(default=0)
    passages_created: int = Field(default=0)
    entities_extracted: int = Field(default=0)
    documents_indexed: int = Field(default=0)
    
    # Error tracking
    errors: List[Dict[str, Any]] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    
    # Processing manifest
    manifest: Optional[Dict[str, Any]] = Field(None, description="Detailed processing log")


class ParseResult(BaseModel):
    """Result of document parsing operation."""
    
    input_count: int = Field(..., description="Number of input documents")
    passages_created: int = Field(..., description="Number of passages created")
    documents_skipped: int = Field(..., description="Number of documents skipped")
    errors: List[Dict[str, Any]] = Field(default_factory=list, description="Parsing errors")
    config: Dict[str, Any] = Field(default_factory=dict, description="Parser configuration")


class IngestionManifest(BaseModel):
    """Complete manifest for an ingestion run for reproducibility."""
    
    batch_id: str = Field(..., description="Unique batch identifier")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    # Component versions
    connector_version: str = Field(..., description="Connector component version")
    deduplicator_version: str = Field(..., description="Deduplication version") 
    parser_version: str = Field(..., description="Parser version")
    passageizer_version: str = Field(..., description="Passageizer version")
    enricher_version: str = Field(..., description="Entity enricher version")
    indexer_version: str = Field(..., description="Indexer version")
    
    # Configuration
    source_config: SourceConfig = Field(..., description="Source configuration used")
    processing_settings: Dict[str, Any] = Field(
        default_factory=dict,
        description="Processing parameters"
    )
    
    # Results
    final_stats: Dict[str, int] = Field(
        default_factory=dict,
        description="Final processing statistics"
    )
    
    # Environment
    collection_ids: List[str] = Field(
        default_factory=list,
        description="Target collections"
    )
    index_versions: Dict[str, str] = Field(
        default_factory=dict,
        description="OpenSearch index versions"
    )


class UserCollection(BaseModel):
    """User-defined private document collection."""
    
    collection_id: str = Field(..., description="Unique collection identifier")
    user_id: str = Field(..., description="Owner user ID")
    name: str = Field(..., description="Display name")
    description: str = Field(default="", description="Collection description")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    document_count: int = Field(default=0, description="Number of documents")
    
    # Access control
    is_public: bool = Field(default=False, description="Public visibility")
    shared_with: List[str] = Field(default_factory=list, description="Shared user IDs")
    
    # Processing status
    last_indexed_at: Optional[datetime] = Field(None, description="Last indexing time")
    indexing_status: ProcessingStatus = Field(default=ProcessingStatus.PENDING)


class DeduplicationResult(BaseModel):
    """Result of document deduplication process."""
    
    input_count: int = Field(..., description="Number of input documents")
    canonical_count: int = Field(..., description="Number of unique documents")
    duplicates_removed: int = Field(..., description="Number of duplicates")
    merge_operations: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Document merge operations performed"
    )
    id_mappings: Dict[str, str] = Field(
        default_factory=dict,
        description="Source ID to canonical ID mappings"
    )