"""Core Pydantic models for the Bio Research Assistant PoC I1.

This module defines the essential data structures for the biomedical question-answering pipeline:
QueryPlan, CorpusDoc, Passage, EvidenceSpan, Entity, Claim, Report, and RunManifest.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any
from enum import Enum

from pydantic import BaseModel, Field


class AccessLevel(str, Enum):
    """Document access level."""
    FULL_TEXT = "full_text"
    ABSTRACT_ONLY = "abstract_only"


class SupportStrength(str, Enum):
    """Claim support strength levels."""
    STRONG = "Strong"
    MODERATE = "Moderate"
    PRELIMINARY = "Preliminary"


class EntityType(str, Enum):
    """Supported biomedical entity types."""
    GENE = "Gene"
    DRUG = "Drug" 
    PATHWAY = "Pathway"


class QueryPlan(BaseModel):
    """Query planning configuration for biomedical search."""
    
    original_query: str = Field(..., description="Original user query")
    subqueries: List[str] = Field(default_factory=list, description="Up to 2 light variants")
    mesh_terms: List[str] = Field(default_factory=list, description="Empty in I1")
    mode: str = Field(default="overview", description="Query mode")
    filters: Dict[str, Any] = Field(default_factory=lambda: {"preprints": "include"})
    context_layers: Dict[str, Any] = Field(
        default_factory=lambda: {"mode": "boost", "collections": []},
        description="Placeholder for I2"
    )


class CorpusDoc(BaseModel):
    """Document metadata and content from biomedical literature."""
    
    doc_id: str = Field(..., description="Canonical ID (doi:..., pmid:..., pmcid:...)")
    aliases: List[str] = Field(default_factory=list, description="Alternative identifiers")
    source: str = Field(..., description="pubmed | europe_pmc")
    title: str = Field(..., description="Document title")
    journal: str = Field(..., description="Journal name")
    year: int = Field(..., description="Publication year")
    authors: List[str] = Field(default_factory=list, description="Author names")
    oa: bool = Field(default=False, description="Open access status")
    license: Optional[str] = Field(None, description="License if available")
    sections: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Sections with name (Abstract|FullText) and text"
    )
    quality_score: float = Field(..., description="Simple heuristic scoring")
    collection_id: str = Field(default="public", description="Always public in I1")
    access: AccessLevel = Field(..., description="Access level")
    pmid: Optional[str] = Field(None)
    pmcid: Optional[str] = Field(None)
    doi: Optional[str] = Field(None)
    lang: str = Field(default="en", description="Language code")


class Passage(BaseModel):
    """Text passage extracted from a document."""
    
    passage_id: str = Field(..., description="Format: doc_id#section#start-end")
    doc_id: str = Field(..., description="Reference to parent document")
    section: str = Field(..., description="Abstract|Results|Discussion|Introduction|FullText")
    text: str = Field(..., description="Passage text content")
    char_start: int = Field(..., description="Character offset start")
    char_end: int = Field(..., description="Character offset end")
    rank_scores: Dict[str, float] = Field(default_factory=dict, description="Ranking scores")
    from_collection: str = Field(default="public", description="Collection source")


class EvidenceSpan(BaseModel):
    """Specific text span serving as evidence for claims."""
    
    span_id: str = Field(..., description="Format: passage_id#c=start-end")
    passage_id: str = Field(..., description="Reference to parent passage")
    char_start: int = Field(..., description="Character offset in passage")
    char_end: int = Field(..., description="Character offset in passage")
    quote: str = Field(..., description="Minimal sentence/fragment text")
    entities: List[str] = Field(default_factory=list, description="Entity IDs mentioned")


class Entity(BaseModel):
    """Biomedical entity with normalization."""
    
    entity_id: str = Field(..., description="Registry ID or stable hash")
    type: EntityType = Field(..., description="Entity type")
    surface: str = Field(..., description="Surface form in text")
    norm: Optional[str] = Field(None, description="Normalized form")
    registry_source: Optional[str] = Field(None, description="HGNC|ChEMBL|Reactome")
    evidence_passages: List[str] = Field(default_factory=list, description="Passage IDs")
    
    # ADR-required fields for iteration 1
    char_start: int = Field(..., description="Character start position in passage")
    char_end: int = Field(..., description="Character end position in passage")
    final_conf: float = Field(..., description="Combined confidence score (0-1)")
    ner_conf: float = Field(..., description="NER model confidence score (0-1)")
    norm_conf: float = Field(..., description="Normalization confidence score (0-1)")
    is_ambiguous: bool = Field(default=False, description="Entity is ambiguous flag")
    model_info: Dict[str, str] = Field(default_factory=dict, description="Model name and version info")
    ingestion_run_id: Optional[str] = Field(None, description="Ingestion run identifier")


class Citation(BaseModel):
    """Citation linking claims to evidence."""
    
    doc_id: str = Field(..., description="Document ID")
    evidence_spans: List[str] = Field(..., description="Evidence span IDs")


class Claim(BaseModel):
    """Generated claim with citations and confidence."""
    
    claim_id: str = Field(..., description="Unique claim identifier")
    text: str = Field(..., description="Claim text with inline cite tokens")
    citations: List[Citation] = Field(..., description="Supporting citations")
    support_strength: SupportStrength = Field(..., description="Evidence strength")
    confidence: float = Field(..., description="Confidence score 0-1")
    critic_flags: List[str] = Field(default_factory=list, description="Validation flags")


class EvidenceTableEntry(BaseModel):
    """Entry in the evidence table for reports."""
    
    claim_id: str = Field(..., description="Referenced claim")
    quote: str = Field(..., description="Evidence quote")
    doc_id: str = Field(..., description="Source document")
    section: str = Field(..., description="Document section")
    passage_id: str = Field(..., description="Source passage")


class Report(BaseModel):
    """Complete research report with claims and evidence."""
    
    summary: List[str] = Field(..., description="Summary bullets with footnotes")
    claims: List[Claim] = Field(..., description="Detailed claims")
    evidence_table: List[EvidenceTableEntry] = Field(..., description="Evidence entries")
    entities: List[Entity] = Field(default_factory=list, description="Extracted entities")
    notes: List[str] = Field(default_factory=list, description="Processing notes")


class RunMetrics(BaseModel):
    """Performance and execution metrics."""
    
    latency_ms_by_stage: Dict[str, float] = Field(default_factory=dict)
    cache_hits_by_stage: Dict[str, bool] = Field(default_factory=dict)
    errors_by_stage: Dict[str, Optional[str]] = Field(default_factory=dict)


class RetrievalSettings(BaseModel):
    """Retrieval configuration parameters."""
    
    topN: int = Field(default=300, description="Initial retrieval count")
    topK: int = Field(default=40, description="Final passage count")
    per_paper_cap: int = Field(default=5, description="Max passages per paper")


class RunManifest(BaseModel):
    """Complete execution manifest for reproducibility."""
    
    run_id: str = Field(..., description="Unique run identifier")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    planner_version: str = Field(..., description="Component version")
    retriever_version: str = Field(..., description="Component version")
    parser_version: str = Field(..., description="Component version")
    ranker_version: str = Field(..., description="Component version")
    extractor_version: str = Field(..., description="Component version")
    synthesizer_version: str = Field(..., description="Component version")
    critic_version: str = Field(..., description="Component version")
    models: List[str] = Field(default_factory=list, description="Model versions used")
    retrieval_settings: RetrievalSettings = Field(default_factory=RetrievalSettings)
    context_layers_used: List[str] = Field(default_factory=list, description="None in I1")
    doc_ids: List[str] = Field(default_factory=list, description="Documents processed")
    metrics: RunMetrics = Field(default_factory=RunMetrics)


# OpenSearch Indexing Data Structures

class IndexingResult(BaseModel):
    """Result of indexing operation for passages."""
    
    indexed_count: int = Field(..., description="Number of passages successfully indexed")
    failed_count: int = Field(default=0, description="Number of failed indexing attempts")
    index_name: str = Field(..., description="Target OpenSearch index name")
    collection_id: str = Field(..., description="Collection identifier")
    errors: List[Dict[str, Any]] = Field(default_factory=list, description="Indexing errors")


class SearchResult(BaseModel):
    """Search result from OpenSearch with scoring information."""
    
    passage_id: str = Field(..., description="Passage identifier")
    doc_id: str = Field(..., description="Source document ID")
    text: str = Field(..., description="Passage text content")
    section: str = Field(..., description="Document section")
    score: float = Field(..., description="Search relevance score")
    collection_id: str = Field(..., description="Source collection")
    
    
class OpenSearchConfig(BaseModel):
    """Configuration for OpenSearch indexing operations."""
    
    url: str = Field(..., description="OpenSearch cluster URL")
    index_prefix: str = Field(default="bra", description="Index name prefix")
    public_index: str = Field(default="public.passages.v1", description="Public passages index")
    timeout_seconds: int = Field(default=30, description="Request timeout")
    max_retries: int = Field(default=3, description="Maximum retry attempts")


class NamespaceConfig(BaseModel):
    """Configuration for namespace isolation and index naming."""
    
    public_namespace: str = Field(default="public", description="Public collection namespace")
    user_namespace_prefix: str = Field(default="user", description="User collection namespace prefix")
    index_version: str = Field(default="v1", description="Index schema version")
    index_type: str = Field(default="passages", description="Index content type")
    
    
class CollectionInfo(BaseModel):
    """Information about a collection for namespace generation."""
    
    collection_id: str = Field(..., description="Collection identifier")
    user_id: Optional[str] = Field(None, description="User UUID for private collections")
    is_public: bool = Field(default=False, description="Whether collection is public")
    created_at: Optional[datetime] = Field(default_factory=datetime.utcnow, description="Collection creation time")


class IndexManagementResult(BaseModel):
    """Result of index management operations."""
    
    operation: str = Field(..., description="Operation performed (create, delete, exists)")
    index_name: str = Field(..., description="Target index name")
    success: bool = Field(..., description="Whether operation succeeded")
    details: Dict[str, Any] = Field(default_factory=dict, description="Additional operation details")
    error_message: Optional[str] = Field(None, description="Error message if operation failed")


class EmbeddingConfig(BaseModel):
    """Configuration for vector embedding generation."""
    
    model_name: str = Field(default="BAAI/bge-base-en-v1.5", description="Embedding model identifier")
    dimension: int = Field(default=768, description="Vector embedding dimension")
    max_sequence_length: int = Field(default=512, description="Maximum input sequence length")
    batch_size: int = Field(default=32, description="Batch size for embedding generation")
    device: str = Field(default="cpu", description="Device for model inference (cpu/cuda)")
    allow_mock: bool = Field(default=False, description="Allow fallback to mock embeddings if real model fails")
    

class VectorEmbedding(BaseModel):
    """Vector embedding representation for a text passage."""
    
    passage_id: str = Field(..., description="Passage identifier")
    vector: List[float] = Field(..., description="Dense vector embedding")
    model_name: str = Field(..., description="Model used for embedding generation")
    dimension: int = Field(..., description="Vector dimension")
    created_at: Optional[datetime] = Field(default_factory=datetime.utcnow, description="Embedding generation time")
    
    
class EmbeddingResult(BaseModel):
    """Result of embedding generation operation."""
    
    embeddings: List[VectorEmbedding] = Field(default_factory=list, description="Generated embeddings")
    processed_count: int = Field(default=0, description="Number of passages processed")
    failed_count: int = Field(default=0, description="Number of failed generations")
    model_info: Dict[str, Any] = Field(default_factory=dict, description="Model metadata")
    processing_time_seconds: Optional[float] = Field(None, description="Total processing time")
    errors: List[Dict[str, Any]] = Field(default_factory=list, description="Generation errors")


class EntityEnrichment(BaseModel):
    """Container for passage entities and flattened arrays."""
    
    passage_id: str = Field(..., description="Passage identifier")
    entities: List[Entity] = Field(default_factory=list, description="Extracted entities with full details")
    entity_ids: List[str] = Field(default_factory=list, description="Flattened entity IDs for fast filtering")
    entity_types: List[str] = Field(default_factory=list, description="Flattened entity types for fast filtering")
    extraction_stats: Dict[str, Any] = Field(default_factory=dict, description="Extraction metadata")


class DocumentSource(BaseModel):
    """Source metadata for indexed documents."""
    
    title: Optional[str] = Field(None, description="Document title")
    journal: Optional[str] = Field(None, description="Publication journal")
    year: Optional[int] = Field(None, description="Publication year")
    doi: Optional[str] = Field(None, description="DOI identifier")
    license: Optional[str] = Field(default="unknown", description="License information")


class DocumentMeta(BaseModel):
    """Metadata for indexed documents."""
    
    quality_score: Optional[float] = Field(None, description="Document quality score")
    embedding_model: Optional[str] = Field(None, description="Embedding model used")
    schema_version: str = Field(default="v1", description="Document schema version")
    indexed_at: Optional[datetime] = Field(default_factory=datetime.utcnow, description="Indexing timestamp")


class EnrichedIndexingResult(BaseModel):
    """Result of entity-enriched indexing operation."""
    
    indexed_count: int = Field(default=0, description="Number of documents indexed")
    failed_count: int = Field(default=0, description="Number of failed indexings")
    entity_count: int = Field(default=0, description="Total entities indexed")
    unique_entity_ids: int = Field(default=0, description="Unique entity IDs found")
    entity_types_distribution: Dict[str, int] = Field(default_factory=dict, description="Distribution of entity types")
    index_name: str = Field(..., description="Target index name")
    collection_id: str = Field(..., description="Collection identifier")
    processing_time_seconds: Optional[float] = Field(None, description="Total processing time")
    errors: List[Dict[str, Any]] = Field(default_factory=list, description="Indexing errors")


class SemanticSearchConfig(BaseModel):
    """Configuration for semantic search using kNN."""
    
    k: int = Field(default=100, description="Number of nearest neighbors to retrieve")
    ef_search: int = Field(default=128, description="HNSW ef_search parameter")
    score_threshold: Optional[float] = Field(None, description="Minimum similarity score threshold")
    rescore_window_size: Optional[int] = Field(None, description="Rescore window size for precision")
    enable_entity_prefilter: bool = Field(default=True, description="Enable entity-based prefiltering")


class SemanticQuery(BaseModel):
    """Semantic search query with vector and filters."""
    
    query_text: str = Field(..., description="Original query text")
    query_vector: List[float] = Field(..., description="Query embedding vector")
    k: int = Field(default=100, description="Number of results to retrieve")
    entity_filters: Optional[Dict[str, List[str]]] = Field(None, description="Entity-based filters")
    metadata_filters: Optional[Dict[str, Any]] = Field(None, description="Metadata filters (year, journal, etc.)")
    score_threshold: Optional[float] = Field(None, description="Minimum similarity score")


class SemanticSearchResult(BaseModel):
    """Single result from semantic search."""
    
    passage_id: str = Field(..., description="Passage identifier")
    doc_id: str = Field(..., description="Source document ID")
    text: str = Field(..., description="Passage text content")
    section: str = Field(..., description="Document section")
    similarity_score: float = Field(..., description="Vector similarity score (0-1)")
    collection_id: str = Field(..., description="Source collection")
    entities: List[Dict[str, Any]] = Field(default_factory=list, description="Associated entities")
    source_metadata: Optional[Dict[str, Any]] = Field(None, description="Source document metadata")
    rank: Optional[int] = Field(None, description="Result rank in search")


class SemanticSearchResponse(BaseModel):
    """Response from semantic search operation."""
    
    query_text: str = Field(..., description="Original query text")
    results: List[SemanticSearchResult] = Field(default_factory=list, description="Search results")
    total_hits: int = Field(default=0, description="Total number of matching documents")
    search_time_ms: float = Field(..., description="Search execution time in milliseconds")
    k: int = Field(..., description="k value used for search")
    filters_applied: Dict[str, Any] = Field(default_factory=dict, description="Filters applied to search")
    model_info: Dict[str, Any] = Field(default_factory=dict, description="Embedding model information")


class SearchMode(str, Enum):
    """Search mode enumeration."""
    KEYWORD = "keyword"  # BM25 text search
    SEMANTIC = "semantic"  # kNN vector search  
    HYBRID = "hybrid"  # Combined keyword + semantic


# Iteration 7: Provenance and Metadata Tracking Models

class ProcessingStage(str, Enum):
    """Pipeline processing stages for provenance tracking."""
    INGESTION = "ingestion"
    DEDUPLICATION = "deduplication" 
    PARSING = "parsing"
    PASSAGEIZATION = "passageization"
    ENTITY_EXTRACTION = "entity_extraction"
    EMBEDDING_GENERATION = "embedding_generation"
    INDEXING = "indexing"
    ENRICHMENT = "enrichment"


class ModelInfo(BaseModel):
    """AI model information for provenance tracking."""
    
    model_name: str = Field(..., description="Model identifier (e.g., 'BAAI/bge-base-en-v1.5')")
    model_version: str = Field(..., description="Model version or hash")
    model_type: str = Field(..., description="Model category (embedding, ner, norm, etc.)")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Model configuration parameters")
    performance_metrics: Dict[str, float] = Field(default_factory=dict, description="Model performance stats")
    training_date: Optional[datetime] = Field(None, description="Model training date")
    provider: str = Field(default="unknown", description="Model provider (huggingface, openai, etc.)")


class ProcessingStep(BaseModel):
    """Individual processing step in document pipeline."""
    
    step_id: str = Field(..., description="Unique step identifier")
    stage: ProcessingStage = Field(..., description="Pipeline stage")
    component_name: str = Field(..., description="Processing component name")
    component_version: str = Field(..., description="Component version")
    models_used: List[ModelInfo] = Field(default_factory=list, description="AI models used in this step")
    input_ids: List[str] = Field(default_factory=list, description="Input document/passage IDs")
    output_ids: List[str] = Field(default_factory=list, description="Output document/passage IDs") 
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Step configuration")
    metrics: Dict[str, Any] = Field(default_factory=dict, description="Step performance metrics")
    started_at: datetime = Field(default_factory=datetime.utcnow, description="Step start time")
    completed_at: Optional[datetime] = Field(None, description="Step completion time")
    duration_ms: Optional[float] = Field(None, description="Processing duration in milliseconds")
    status: str = Field(default="completed", description="Step status (completed, failed, skipped)")
    error_message: Optional[str] = Field(None, description="Error message if failed")


class DocumentProvenance(BaseModel):
    """Complete provenance tracking for a document."""
    
    document_id: str = Field(..., description="Primary document identifier")
    source_metadata: Dict[str, Any] = Field(default_factory=dict, description="Original source information")
    collection_id: str = Field(..., description="Target collection")
    user_id: Optional[str] = Field(None, description="User who ingested the document")
    ingestion_run_id: str = Field(..., description="Batch ingestion run identifier")
    processing_pipeline: str = Field(..., description="Pipeline configuration used")
    processing_steps: List[ProcessingStep] = Field(default_factory=list, description="All processing steps")
    quality_scores: Dict[str, float] = Field(default_factory=dict, description="Document quality metrics")
    validation_flags: List[str] = Field(default_factory=list, description="Quality validation results")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Initial creation time")
    last_modified: datetime = Field(default_factory=datetime.utcnow, description="Last modification time")
    access_history: List[Dict[str, Any]] = Field(default_factory=list, description="Access log entries")
    tags: List[str] = Field(default_factory=list, description="User-defined tags")
    annotations: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class PassageProvenance(BaseModel):
    """Provenance tracking for individual passages."""
    
    passage_id: str = Field(..., description="Passage identifier")
    parent_document_id: str = Field(..., description="Parent document ID")
    extraction_method: str = Field(..., description="Passage extraction method")
    extraction_parameters: Dict[str, Any] = Field(default_factory=dict, description="Extraction configuration")
    text_transformations: List[Dict[str, Any]] = Field(default_factory=list, description="Applied text transformations")
    entity_extractions: List[str] = Field(default_factory=list, description="Entity extraction run IDs")
    embedding_generations: List[str] = Field(default_factory=list, description="Embedding generation run IDs")
    quality_score: Optional[float] = Field(None, description="Passage quality score")
    confidence_scores: Dict[str, float] = Field(default_factory=dict, description="Various confidence metrics")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Passage creation time")
    indexed_at: Optional[datetime] = Field(None, description="Indexing completion time")
    index_name: Optional[str] = Field(None, description="Target OpenSearch index")


class EntityProvenance(BaseModel):
    """Provenance tracking for extracted entities."""
    
    entity_id: str = Field(..., description="Entity identifier")
    extraction_run_id: str = Field(..., description="Entity extraction run ID")
    source_passage_ids: List[str] = Field(..., description="Source passage IDs")
    extraction_model: ModelInfo = Field(..., description="NER model used")
    normalization_model: Optional[ModelInfo] = Field(None, description="Normalization model used")
    extraction_confidence: float = Field(..., description="NER confidence score")
    normalization_confidence: Optional[float] = Field(None, description="Normalization confidence")
    validation_status: str = Field(default="unvalidated", description="Human validation status")
    validation_user: Optional[str] = Field(None, description="User who validated entity")
    validation_timestamp: Optional[datetime] = Field(None, description="Validation timestamp")
    revision_history: List[Dict[str, Any]] = Field(default_factory=list, description="Entity revision history")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Entity creation time")


class CollectionProvenance(BaseModel):
    """Provenance tracking for collections."""
    
    collection_id: str = Field(..., description="Collection identifier")
    collection_name: str = Field(..., description="Human-readable collection name")
    owner_user_id: str = Field(..., description="Collection owner")
    visibility: str = Field(default="private", description="Collection visibility (private, public, shared)")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Collection creation time")
    last_modified: datetime = Field(default_factory=datetime.utcnow, description="Last modification time")
    document_count: int = Field(default=0, description="Number of documents in collection")
    total_passages: int = Field(default=0, description="Total number of passages")
    total_entities: int = Field(default=0, description="Total number of entities")
    ingestion_runs: List[str] = Field(default_factory=list, description="Associated ingestion run IDs")
    processing_statistics: Dict[str, Any] = Field(default_factory=dict, description="Processing statistics")
    quality_summary: Dict[str, Any] = Field(default_factory=dict, description="Collection quality metrics")
    access_permissions: List[Dict[str, str]] = Field(default_factory=list, description="User access permissions")
    tags: List[str] = Field(default_factory=list, description="Collection tags")
    description: Optional[str] = Field(None, description="Collection description")


class IngestionRun(BaseModel):
    """Complete ingestion run tracking."""
    
    run_id: str = Field(..., description="Unique run identifier")
    user_id: str = Field(..., description="User who initiated the run")
    collection_id: str = Field(..., description="Target collection")
    pipeline_configuration: Dict[str, Any] = Field(..., description="Pipeline configuration used")
    source_configuration: Dict[str, Any] = Field(..., description="Data source configuration")
    started_at: datetime = Field(default_factory=datetime.utcnow, description="Run start time")
    completed_at: Optional[datetime] = Field(None, description="Run completion time")
    duration_seconds: Optional[float] = Field(None, description="Total run duration")
    status: str = Field(default="running", description="Run status (running, completed, failed)")
    documents_processed: int = Field(default=0, description="Number of documents processed")
    passages_created: int = Field(default=0, description="Number of passages created")
    entities_extracted: int = Field(default=0, description="Number of entities extracted")
    embeddings_generated: int = Field(default=0, description="Number of embeddings generated")
    documents_indexed: int = Field(default=0, description="Number of documents indexed")
    error_count: int = Field(default=0, description="Number of processing errors")
    warnings_count: int = Field(default=0, description="Number of warnings")
    processing_logs: List[Dict[str, Any]] = Field(default_factory=list, description="Detailed processing logs")
    quality_report: Dict[str, Any] = Field(default_factory=dict, description="Run quality assessment")
    resource_usage: Dict[str, Any] = Field(default_factory=dict, description="Resource usage statistics")


class ProvenanceQuery(BaseModel):
    """Query structure for provenance data retrieval."""
    
    document_ids: Optional[List[str]] = Field(None, description="Filter by document IDs")
    collection_ids: Optional[List[str]] = Field(None, description="Filter by collection IDs") 
    user_ids: Optional[List[str]] = Field(None, description="Filter by user IDs")
    ingestion_runs: Optional[List[str]] = Field(None, description="Filter by ingestion run IDs")
    date_range: Optional[Dict[str, datetime]] = Field(None, description="Filter by date range")
    processing_stages: Optional[List[ProcessingStage]] = Field(None, description="Filter by processing stages")
    models_used: Optional[List[str]] = Field(None, description="Filter by models used")
    quality_threshold: Optional[float] = Field(None, description="Minimum quality score")
    tags: Optional[List[str]] = Field(None, description="Filter by tags")
    include_steps: bool = Field(default=False, description="Include detailed processing steps")
    include_access_history: bool = Field(default=False, description="Include access history")


class ProvenanceReport(BaseModel):
    """Comprehensive provenance report."""
    
    query: ProvenanceQuery = Field(..., description="Original query parameters")
    total_documents: int = Field(..., description="Total documents found")
    total_passages: int = Field(..., description="Total passages found")
    total_entities: int = Field(..., description="Total entities found")
    document_provenance: List[DocumentProvenance] = Field(default_factory=list, description="Document provenance data")
    passage_provenance: List[PassageProvenance] = Field(default_factory=list, description="Passage provenance data")
    entity_provenance: List[EntityProvenance] = Field(default_factory=list, description="Entity provenance data")
    collection_summary: List[CollectionProvenance] = Field(default_factory=list, description="Collection summaries")
    ingestion_runs: List[IngestionRun] = Field(default_factory=list, description="Related ingestion runs")
    processing_timeline: List[Dict[str, Any]] = Field(default_factory=list, description="Chronological processing events")
    model_usage_summary: Dict[str, Any] = Field(default_factory=dict, description="Summary of models used")
    quality_analysis: Dict[str, Any] = Field(default_factory=dict, description="Quality analysis results")
    generated_at: datetime = Field(default_factory=datetime.utcnow, description="Report generation time")