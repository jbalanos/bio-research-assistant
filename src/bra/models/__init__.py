"""Data models for Bio Research Assistant."""

from .core import (
    QueryPlan,
    CorpusDoc,
    Passage,
    EvidenceSpan,
    Entity,
    Claim,
    Citation,
    EvidenceTableEntry,
    Report,
    RunManifest,
    AccessLevel,
    SupportStrength,
    EntityType,
    # OpenSearch indexing models
    IndexingResult,
    SearchResult,
    OpenSearchConfig,
    # Namespace management models
    NamespaceConfig,
    CollectionInfo,
    IndexManagementResult,
    # Vector embedding models
    EmbeddingConfig,
    VectorEmbedding,
    EmbeddingResult,
    # Entity integration models
    EntityEnrichment,
    DocumentSource,
    DocumentMeta,
    EnrichedIndexingResult,
    # Semantic search models
    SemanticSearchConfig,
    SemanticQuery,
    SemanticSearchResult,
    SemanticSearchResponse,
    SearchMode,
    # Provenance and metadata models
    ProcessingStage,
    ModelInfo,
    ProcessingStep,
    DocumentProvenance,
    PassageProvenance,
    EntityProvenance,
    CollectionProvenance,
    IngestionRun,
    ProvenanceQuery,
    ProvenanceReport,
)

from .api import (
    QueryRequest,
    QueryResponse,
    RunStatusResponse,
    RunResultResponse,
    HealthResponse,
)

from .ingestion import (
    RawDocument,
    SourceConfig,
    SourceType,
    ParsedDocument,
    BatchResult,
    IngestionManifest,
    UserCollection,
    DeduplicationResult,
    ProcessingStatus,
)

__all__ = [
    # Core models
    "QueryPlan",
    "CorpusDoc", 
    "Passage",
    "EvidenceSpan",
    "Entity",
    "Claim",
    "Citation",
    "EvidenceTableEntry",
    "Report",
    "RunManifest",
    "AccessLevel",
    "SupportStrength",
    "EntityType",
    # OpenSearch indexing models
    "IndexingResult",
    "SearchResult",
    "OpenSearchConfig",
    # Namespace management models
    "NamespaceConfig",
    "CollectionInfo", 
    "IndexManagementResult",
    # Vector embedding models
    "EmbeddingConfig",
    "VectorEmbedding",
    "EmbeddingResult",
    # Entity integration models
    "EntityEnrichment",
    "DocumentSource",
    "DocumentMeta",
    "EnrichedIndexingResult",
    # Semantic search models
    "SemanticSearchConfig",
    "SemanticQuery",
    "SemanticSearchResult",
    "SemanticSearchResponse",
    "SearchMode",
    # Provenance and metadata models
    "ProcessingStage",
    "ModelInfo",
    "ProcessingStep",
    "DocumentProvenance",
    "PassageProvenance",
    "EntityProvenance",
    "CollectionProvenance",
    "IngestionRun",
    "ProvenanceQuery",
    "ProvenanceReport",
    # API models
    "QueryRequest",
    "QueryResponse",
    "RunStatusResponse", 
    "RunResultResponse",
    "HealthResponse",
    # Ingestion models
    "RawDocument",
    "SourceConfig",
    "SourceType",
    "ParsedDocument",
    "BatchResult",
    "IngestionManifest", 
    "UserCollection",
    "DeduplicationResult",
    "ProcessingStatus",
]