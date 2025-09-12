"""LangGraph workflow orchestration for Bio Research Assistant ingestion pipeline.

This module defines the DAG workflow that coordinates the offline batch processing pipeline.
"""

import uuid
from datetime import datetime
from typing import Dict, Any, List
from langgraph.graph import StateGraph, END
from pydantic import BaseModel

from bra.models.ingestion import (
    SourceConfig, RawDocument, BatchResult, IngestionManifest, 
    ProcessingStatus, DeduplicationResult, SourceType
)
from bra.models import CorpusDoc, Passage, Entity
from bra.config import settings
from bra.pipelines.ingestion import (
    PubMedConnector, EuropePMCConnector, PDFConnector,
    DocumentParser, Passageizer, BiomedicalEnricher, OpenSearchIndexer
)
from bra.pipelines.ingestion.canonicalizer import DocumentCanonicalizer


class IngestionState(BaseModel):
    """State object passed through ingestion pipeline stages."""
    
    # Input and tracking
    batch_id: str
    source_config: SourceConfig
    started_at: datetime
    
    # Stage outputs
    raw_documents: List[RawDocument] = []
    canonical_documents: List[CorpusDoc] = []
    parsed_passages: List[Passage] = []  # From parser stage
    all_passages: List[Passage] = []     # From passageizer stage (legacy)
    entities: List[Entity] = []
    
    # Processing results
    deduplication_result: DeduplicationResult = None
    indexing_stats: Dict[str, Any] = {}
    
    # Progress tracking
    current_stage: str = "initialized"
    error: str = ""
    warnings: List[str] = []
    
    class Config:
        arbitrary_types_allowed = True


def create_batch_id() -> str:
    """Generate a unique batch ID for ingestion run.
    
    Returns:
        str: Unique batch identifier
    """
    return f"batch_{uuid.uuid4().hex[:16]}"


async def connector_node(state: IngestionState) -> IngestionState:
    """Connector stage: Acquire documents from external sources.
    
    Args:
        state: Current pipeline state with source_config
        
    Returns:
        IngestionState: Updated state with raw_documents populated
    """
    state.current_stage = "connecting"
    
    try:
        # Select appropriate connector based on source type
        connector = None
        if state.source_config.source_type == SourceType.PUBMED:
            connector = PubMedConnector()
        elif state.source_config.source_type == SourceType.EUROPEPMC:
            connector = EuropePMCConnector()
        elif state.source_config.source_type == SourceType.PDF_UPLOAD:
            connector = PDFConnector()
        
        if connector:
            state.raw_documents = await connector.fetch_documents(state.source_config)
        else:
            state.error = f"Unsupported source type: {state.source_config.source_type}"
            
    except Exception as e:
        state.error = f"Connector failed: {str(e)}"
    
    return state


async def canonicalizer_node(state: IngestionState) -> IngestionState:
    """Canonicalization stage: Resolve document identities and merge duplicates.
    
    Args:
        state: Pipeline state with raw_documents
        
    Returns:
        IngestionState: Updated state with canonical_documents populated
    """
    state.current_stage = "canonicalizing"
    
    try:
        canonicalizer = DocumentCanonicalizer()
        state.canonical_documents, state.deduplication_result = await canonicalizer.canonicalize(
            state.raw_documents
        )
        
        if state.deduplication_result.duplicates_removed > 0:
            state.warnings.append(
                f"Merged {state.deduplication_result.duplicates_removed} duplicate documents using Union-Find clustering"
            )
            
    except Exception as e:
        state.error = f"Canonicalization failed: {str(e)}"
    
    return state


async def parser_node(state: IngestionState) -> IngestionState:
    """Parser stage: Parse documents into passages following PRD specification.
    
    Args:
        state: Pipeline state with canonical_documents
        
    Returns:
        IngestionState: Updated state with parsed_passages populated
    """
    state.current_stage = "parsing"
    
    try:
        parser = DocumentParser()
        
        # Parse all canonical documents into passages
        passages, parse_stats = await parser.parse_documents(state.canonical_documents)
        state.parsed_passages = passages
        
        # For I1 abstract-only: bypass passageizer by setting all_passages directly
        state.all_passages = passages
        
        # Add warnings for any parsing errors
        if parse_stats.get("errors"):
            for error in parse_stats["errors"]:
                state.warnings.append(f"Parser {error['error_code']}: {error['reason']}")
        
        # Add info about parsing results
        if parse_stats.get("documents_skipped", 0) > 0:
            state.warnings.append(
                f"Skipped {parse_stats['documents_skipped']} documents during parsing"
            )
                
    except Exception as e:
        state.error = f"Parsing failed: {str(e)}"
    
    return state


async def passageizer_node(state: IngestionState) -> IngestionState:
    """Passageizer stage: Create overlapping passages from documents.
    
    Args:
        state: Pipeline state with canonical_documents
        
    Returns:
        IngestionState: Updated state with all_passages populated
    """
    state.current_stage = "passageizing"
    
    try:
        passageizer = Passageizer()
        
        for doc in state.canonical_documents:
            passages = await passageizer.create_passages(doc)
            state.all_passages.extend(passages)
            
    except Exception as e:
        state.error = f"Passageization failed: {str(e)}"
    
    return state


async def enricher_node(state: IngestionState) -> IngestionState:
    """Enricher stage: Extract and normalize biomedical entities.
    
    Args:
        state: Pipeline state with all_passages
        
    Returns:
        IngestionState: Updated state with entities populated
    """
    state.current_stage = "enriching"
    
    try:
        enricher = BiomedicalEnricher()
        
        # Extract entities from passages
        _, state.entities = await enricher.extract_entities(state.all_passages)
        
        if not enricher.enabled:
            state.warnings.append("Entity extraction disabled in current version")
            
    except Exception as e:
        state.error = f"Entity enrichment failed: {str(e)}"
    
    return state


async def indexer_node(state: IngestionState) -> IngestionState:
    """Indexer stage: Index passages and entities in OpenSearch.
    
    Args:
        state: Pipeline state with all_passages and entities
        
    Returns:
        IngestionState: Updated state with indexing_stats populated
    """
    state.current_stage = "indexing"
    
    try:
        indexer = OpenSearchIndexer()
        
        # Index passages
        passage_stats = await indexer.index_passages(
            state.all_passages, 
            state.source_config.collection_id
        )
        
        # Index entities
        entity_stats = await indexer.index_entities(
            state.entities,
            state.source_config.collection_id
        )
        
        state.indexing_stats = {
            "passages": passage_stats,
            "entities": entity_stats
        }
        
    except Exception as e:
        state.error = f"Indexing failed: {str(e)}"
    
    return state


def create_ingestion_workflow() -> StateGraph:
    """Create the LangGraph workflow for the ingestion pipeline.
    
    Returns:
        StateGraph: Configured workflow with all ingestion stages
    """
    workflow = StateGraph(IngestionState)
    
    # Add all ingestion stages as nodes
    workflow.add_node("connector", connector_node)
    workflow.add_node("canonicalizer", canonicalizer_node)
    workflow.add_node("parser", parser_node)
    workflow.add_node("passageizer", passageizer_node)
    workflow.add_node("enricher", enricher_node)
    workflow.add_node("indexer", indexer_node)
    
    # Define the linear pipeline flow
    workflow.set_entry_point("connector")
    workflow.add_edge("connector", "canonicalizer")
    workflow.add_edge("canonicalizer", "parser")
    workflow.add_edge("parser", "enricher")  # Skip passageizer for I1 abstract-only
    workflow.add_edge("enricher", "indexer")
    workflow.add_edge("indexer", END)
    
    return workflow.compile()


class IngestionOrchestrator:
    """Main orchestrator for running the ingestion pipeline."""
    
    def __init__(self):
        """Initialize the ingestion orchestrator with compiled workflow."""
        self.workflow = create_ingestion_workflow()
    
    async def run_ingestion_batch(self, source_config: SourceConfig) -> BatchResult:
        """Execute the complete ingestion pipeline for a batch.
        
        Args:
            source_config: Configuration for source connector
            
        Returns:
            BatchResult: Final batch processing results
            
        Raises:
            Exception: If pipeline execution fails at any stage
        """
        # Initialize ingestion state
        batch_id = create_batch_id()
        initial_state = IngestionState(
            batch_id=batch_id,
            source_config=source_config,
            started_at=datetime.utcnow(),
        )
        
        try:
            # Execute the workflow
            final_state_dict = await self.workflow.ainvoke(initial_state)
            
            # Convert dict back to IngestionState object
            final_state = IngestionState(**final_state_dict)
            
            # Create batch result
            result = BatchResult(
                batch_id=batch_id,
                source_config=source_config,
                started_at=initial_state.started_at,
                completed_at=datetime.utcnow(),
                status=ProcessingStatus.COMPLETED if not final_state.error.strip() else ProcessingStatus.FAILED,
                documents_fetched=len(final_state.raw_documents),
                documents_parsed=len(final_state.canonical_documents),
                passages_created=len(final_state.all_passages),
                entities_extracted=len(final_state.entities),
                documents_indexed=final_state.indexing_stats.get("passages", {}).get("indexed", 0),
                errors=[{"error": final_state.error}] if final_state.error.strip() else [],
                warnings=final_state.warnings,
                manifest=self._create_manifest(final_state)
            )
            
            return result
            
        except Exception as e:
            # Create failed result
            return BatchResult(
                batch_id=batch_id,
                source_config=source_config,
                started_at=initial_state.started_at,
                completed_at=datetime.utcnow(),
                status=ProcessingStatus.FAILED,
                errors=[{"error": f"Pipeline execution failed: {str(e)}"}]
            )
    
    def _create_manifest(self, final_state: IngestionState) -> Dict[str, Any]:
        """Create processing manifest from final state.
        
        Args:
            final_state: Final pipeline state
            
        Returns:
            Processing manifest dictionary
        """
        return {
            "batch_id": final_state.batch_id,
            "processing_stages": [
                "connector", "canonicalizer", "parser", 
                "enricher", "indexer"  # passageizer bypassed for I1
            ],
            "component_versions": {
                "connector": "0.1.0",
                "canonicalizer": "1.0.0", 
                "parser": "1.0.0",  # Updated to new parser
                "enricher": "0.1.0",
                "indexer": "0.1.0"
            },
            "final_stats": {
                "raw_documents": len(final_state.raw_documents),
                "canonical_documents": len(final_state.canonical_documents),
                "passages": len(final_state.all_passages),
                "entities": len(final_state.entities)
            },
            "deduplication": final_state.deduplication_result.dict() if final_state.deduplication_result else None,
            "indexing": final_state.indexing_stats,
            "warnings": final_state.warnings
        }