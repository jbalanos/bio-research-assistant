"""Indexing stage for Bio Research Assistant ingestion pipeline.

This module implements Stage 5 of the ingestion pipeline:
- Accepts processed passages from the enricher stage
- Transforms passages into searchable documents
- Indexes documents into OpenSearch for query pipeline consumption

Iteration 1 Focus: Basic passage indexing with BM25 text search
"""

import asyncio
from typing import List, Dict, Any, Optional, Tuple
import json
import logging
import time

from bra.models import Passage, Entity, CorpusDoc, IndexingResult, OpenSearchConfig, SearchResult, NamespaceConfig, CollectionInfo, IndexManagementResult, EmbeddingConfig, EmbeddingResult, EntityEnrichment, EnrichedIndexingResult, DocumentSource, DocumentMeta, SemanticSearchConfig, SemanticSearchResponse, SemanticSearchResult, SearchMode, ProcessingStage, ModelInfo, DocumentProvenance, ProvenanceQuery, ProvenanceReport
from bra.models.ingestion import UserCollection, ProcessingStatus
from bra.storage.search.opensearch import OpenSearchClient, IndexMappingGenerator, DocumentTransformer, QueryBuilder
from bra.storage.search.namespace import NamespaceManager, IndexLifecycleManager
from bra.services.embeddings import EmbeddingService, BGEEmbedder
from bra.services.entity_integration import EntityIntegrationService
from bra.services.semantic_search import SemanticSearchService
from bra.services.provenance_tracking import ProvenanceTracker
from bra.config import settings

logger = logging.getLogger(__name__)


class OpenSearchIndexer:
    """Stage 5: Indexing pipeline component for unified hybrid search.
    
    Responsibilities:
    - Transform passages into OpenSearch documents
    - Index documents with proper collection isolation
    - Provide search interface for query pipeline
    """
    
    def __init__(self, config: Optional[OpenSearchConfig] = None, namespace_config: Optional[NamespaceConfig] = None, embedding_config: Optional[EmbeddingConfig] = None, semantic_config: Optional[SemanticSearchConfig] = None, enable_provenance: bool = True):
        """Initialize indexing stage with OpenSearch configuration.
        
        Args:
            config: OpenSearch configuration, uses default if not provided
            namespace_config: Namespace configuration for collection isolation
            embedding_config: Embedding configuration for vector generation (Iteration 3)
            semantic_config: Semantic search configuration (Iteration 5)
            enable_provenance: Enable comprehensive provenance tracking (Iteration 7)
        """
        self.config = config or OpenSearchConfig(
            url=settings.opensearch.url,
            public_index="public.passages.v1"
        )
        self.namespace_config = namespace_config or NamespaceConfig()
        self.embedding_config = embedding_config or EmbeddingConfig()
        self.semantic_config = semantic_config or SemanticSearchConfig()
        
        # Initialize storage layer components
        self.client = OpenSearchClient(self.config)
        self.mapping_generator = IndexMappingGenerator()
        self.document_transformer = DocumentTransformer()
        self.query_builder = QueryBuilder()
        
        # Initialize namespace management (Iteration 2)
        self.namespace_manager = NamespaceManager(self.namespace_config)
        self.index_lifecycle = IndexLifecycleManager(self.namespace_manager)
        
        # Initialize embedding service (Iteration 3)
        self.embedding_service: Optional[EmbeddingService] = None
        self.vector_enabled = False
        
        # Initialize entity integration service (Iteration 4)
        self.entity_integration = EntityIntegrationService()
        self.entity_enabled = True  # Enable entity processing by default
        
        # Initialize semantic search service (Iteration 5)
        self.semantic_search: Optional[SemanticSearchService] = None
        self.semantic_enabled = False
        
        # Initialize provenance tracking service (Iteration 7)
        self.enable_provenance = enable_provenance
        self.provenance_tracker: Optional[ProvenanceTracker] = None
        if self.enable_provenance:
            self.provenance_tracker = ProvenanceTracker()
            
        self.version = "7.0.0"
    
    async def initialize(self) -> bool:
        """Initialize the indexing stage by connecting to OpenSearch and embedding service.
        
        Returns:
            True if initialization successful
            
        Raises:
            InitializationError: If OpenSearch connection or embedding service fails
        """
        # Initialize OpenSearch connection
        opensearch_connected = await self.client.connect()
        if not opensearch_connected:
            return False
        
        # Initialize embedding service (Iteration 3)
        try:
            self.embedding_service = BGEEmbedder(self.embedding_config)
            embedding_initialized = await self.embedding_service.initialize()
            
            if embedding_initialized:
                self.vector_enabled = True
                logger.info("Vector embeddings enabled with BGE model")
            else:
                logger.warning("Embedding service initialization failed, continuing without vectors")
                
        except Exception as e:
            logger.warning(f"Failed to initialize embedding service: {e}. Continuing without vectors.")
            self.vector_enabled = False
        
        # Initialize semantic search service (Iteration 5)
        if self.vector_enabled and self.embedding_service:
            try:
                self.semantic_search = SemanticSearchService(
                    embedding_service=self.embedding_service,
                    config=self.semantic_config
                )
                self.semantic_enabled = True
                logger.info("Semantic search service enabled with kNN capabilities")
            except Exception as e:
                logger.warning(f"Failed to initialize semantic search service: {e}. Continuing without semantic search.")
                self.semantic_enabled = False
        else:
            logger.info("Semantic search disabled - requires vector embeddings")
        
        return True
    
    async def index_passages(self, passages: List[Passage], collection_info: CollectionInfo) -> IndexingResult:
        """Index passages into OpenSearch for searchability (Pipeline Stage 5).
        
        Args:
            passages: List of passages to index from enricher stage
            collection_info: Complete collection information for namespace isolation
            
        Returns:
            IndexingResult with statistics and any indexing errors
            
        Raises:
            IndexingError: If bulk indexing operation fails
        """
        # Delegate to collection-aware method
        return await self.index_passages_with_collection_info(passages, collection_info)
    
    async def search_passages(self, query_text: str, collection_ids: List[str], user_id: Optional[str] = None, max_results: int = 100) -> List[SearchResult]:
        """Search indexed passages using BM25 text matching with namespace isolation.
        
        Args:
            query_text: Text query for BM25 search
            collection_ids: List of collection identifiers to search
            user_id: User UUID for private collection access validation
            max_results: Maximum number of results to return
            
        Returns:
            List of search results with relevance scores
            
        Raises:
            SearchError: If search operation fails
        """
        # Delegate to multi-collection search method
        return await self.search_across_collections(query_text, collection_ids, user_id, max_results)
    
    async def ensure_index_exists(self, collection_info: CollectionInfo) -> bool:
        """Ensure the target index exists with proper mapping.
        
        Args:
            collection_info: Collection information for index creation
            
        Returns:
            True if index exists or was created successfully
            
        Raises:
            IndexCreationError: If index creation fails
        """
        # Delegate to collection index creation
        mapping = self.mapping_generator.get_basic_passage_mapping()
        result = await self.index_lifecycle.ensure_collection_index_exists(collection_info, mapping)
        return result.success
    
    async def index_passages_with_collection_info(self, passages: List[Passage], collection_info: CollectionInfo, run_id: Optional[str] = None, user_id: Optional[str] = None) -> IndexingResult:
        """Index passages with full collection information (Iteration 2).
        
        Args:
            passages: List of passages to index from enricher stage  
            collection_info: Complete collection information for namespace isolation
            run_id: Optional ingestion run ID for provenance tracking
            user_id: Optional user ID for provenance tracking
            
        Returns:
            IndexingResult with statistics and any indexing errors
            
        Raises:
            IndexingError: If bulk indexing operation fails
        """
        # Wire the call chain: collection_info -> namespace_manager -> index_lifecycle -> client
        start_time = time.time()
        
        # Start provenance tracking for indexing step
        step_id = None
        if self.enable_provenance and self.provenance_tracker and run_id:
            step_id = self.provenance_tracker.start_processing_step(
                run_id=run_id,
                stage=ProcessingStage.INDEXING,
                component_name="OpenSearchIndexer",
                component_version=self.version,
                input_ids=[p.passage_id for p in passages],
                parameters={
                    "collection_id": collection_info.collection_id,
                    "vector_enabled": self.vector_enabled,
                    "entity_enabled": self.entity_enabled
                }
            )
        
        # Generate proper index name using namespace manager
        index_name = self.namespace_manager.generate_index_name(collection_info)
        
        # Choose mapping based on capabilities (Iterations 3 & 4)
        if self.entity_enabled and self.vector_enabled and self.embedding_service:
            mapping = self.mapping_generator.get_entity_passage_mapping()
            logger.info(f"Using entity+vector-enhanced mapping for {index_name}")
        elif self.vector_enabled and self.embedding_service:
            mapping = self.mapping_generator.get_vector_passage_mapping()
            logger.info(f"Using vector-enhanced mapping for {index_name}")
        else:
            mapping = self.mapping_generator.get_basic_passage_mapping()
            logger.info(f"Using basic mapping for {index_name}")
        
        # Ensure collection index exists
        await self.index_lifecycle.ensure_collection_index_exists(collection_info, mapping)
        
        # Transform passages to documents with optional vector embeddings
        if self.vector_enabled and self.embedding_service:
            documents = await self._transform_passages_with_vectors(passages)
        else:
            documents = [
                self.document_transformer.passage_to_basic_document(passage) 
                for passage in passages
            ]
        
        # Bulk index via client
        result_stats = await self.client.bulk_index_documents(index_name, documents)
        
        processing_time = time.time() - start_time
        
        # Complete provenance tracking for indexing step
        if step_id and self.provenance_tracker:
            metrics = {
                "indexed_count": result_stats.get("indexed", 0),
                "failed_count": result_stats.get("failed", 0),
                "processing_time_ms": processing_time * 1000,
                "index_name": index_name
            }
            
            error_message = None
            if result_stats.get("failed", 0) > 0:
                error_message = f"Failed to index {result_stats.get('failed', 0)} documents"
            
            self.provenance_tracker.complete_processing_step(
                step_id=step_id,
                output_ids=[p.passage_id for p in passages],  # All passages attempt indexing
                metrics=metrics,
                error_message=error_message
            )
            
            # Track passage provenance
            for passage in passages:
                self.provenance_tracker.track_passage_provenance(
                    passage=passage,
                    extraction_method="passage_extraction",
                    extraction_params={"section": passage.section},
                    quality_score=passage.rank_scores.get("quality", None)
                )
        
        # Convert to IndexingResult
        return IndexingResult(
            indexed_count=result_stats.get("indexed", 0),
            failed_count=result_stats.get("failed", 0),
            index_name=index_name,
            collection_id=collection_info.collection_id,
            errors=result_stats.get("errors", [])
        )
    
    async def search_across_collections(self, query_text: str, collection_ids: List[str], user_id: Optional[str] = None, max_results: int = 100) -> List[SearchResult]:
        """Search across multiple collections with namespace isolation.
        
        Args:
            query_text: Text query for BM25 search
            collection_ids: List of collection identifiers to search
            user_id: User UUID for private collection access validation
            max_results: Maximum number of results to return
            
        Returns:
            List of search results from all accessible collections
            
        Raises:
            SearchError: If search operation fails
            PermissionError: If user cannot access requested collections
        """
        # Wire the call chain: collection_ids -> namespace_manager -> searchable_indices -> client.search
        
        # Get searchable index names with access control
        searchable_indices = self.namespace_manager.get_searchable_indices(collection_ids, user_id)
        
        # Build query
        query_dsl = self.query_builder.build_simple_text_query(query_text)
        
        # Search across all accessible indices
        all_results = []
        for index_name in searchable_indices:
            try:
                raw_results = await self.client.search_documents(index_name, query_dsl, max_results)
                
                # Transform raw results to SearchResult objects
                for hit in raw_results:
                    # Parse collection_id from index name or hit data
                    collection_info = self.namespace_manager.parse_collection_from_index(index_name)
                    collection_id = collection_info.collection_id if collection_info else "unknown"
                    
                    all_results.append(SearchResult(
                        passage_id=hit.get("passage_id", ""),
                        doc_id=hit.get("doc_id", ""),
                        text=hit.get("text", ""),
                        section=hit.get("section", ""),
                        score=hit.get("_score", 0.0),
                        collection_id=collection_id
                    ))
            except Exception as e:
                # Log error but continue with other indices
                continue
        
        # Sort by relevance score and limit results
        all_results.sort(key=lambda x: x.score, reverse=True)
        return all_results[:max_results]
    
    async def create_collection_index(self, collection_info: CollectionInfo) -> IndexManagementResult:
        """Create dedicated index for a collection (Iteration 2).
        
        Args:
            collection_info: Collection requiring new index
            
        Returns:
            Result of index creation operation
        """
        # Wire the call chain: collection_info -> index_lifecycle -> mapping_generator -> client
        mapping = self.mapping_generator.get_basic_passage_mapping()
        return await self.index_lifecycle.ensure_collection_index_exists(collection_info, mapping)
    
    async def delete_collection_index(self, collection_info: CollectionInfo) -> IndexManagementResult:
        """Delete index for a collection (Iteration 2).
        
        Args:
            collection_info: Collection whose index should be deleted
            
        Returns:
            Result of index deletion operation
        """
        # Wire the call chain: collection_info -> index_lifecycle -> client
        return await self.index_lifecycle.delete_collection_index(collection_info)
    
    def _get_index_name(self, collection_info: CollectionInfo) -> str:
        """Generate index name following ADR namespace conventions.
        
        Args:
            collection_info: Complete collection information
            
        Returns:
            Properly formatted index name (public.passages.v1 or user:uuid:collection.passages.v1)
        """
        return self.namespace_manager.generate_index_name(collection_info)
    
    async def _transform_passages_with_vectors(self, passages: List[Passage]) -> List[Dict[str, Any]]:
        """Transform passages to documents with vector embeddings (Iteration 3).
        
        Args:
            passages: List of passages to transform
            
        Returns:
            List of OpenSearch documents with vector embeddings
            
        Raises:
            EmbeddingGenerationError: If embedding generation fails
        """
        if not self.embedding_service:
            raise RuntimeError("Embedding service not available")
        
        # Generate embeddings for all passages
        embedding_result = await self.embedding_service.generate_embeddings(passages)
        
        # Create documents with vectors
        documents = []
        embedding_map = {emb.passage_id: emb for emb in embedding_result.embeddings}
        
        for passage in passages:
            if passage.passage_id in embedding_map:
                embedding = embedding_map[passage.passage_id]
                document = self.document_transformer.passage_to_vector_document(
                    passage, 
                    embedding.vector, 
                    embedding.model_name
                )
                documents.append(document)
            else:
                # Fallback to basic document if embedding failed
                logger.warning(f"No embedding found for passage {passage.passage_id}, using basic document")
                document = self.document_transformer.passage_to_basic_document(passage)
                documents.append(document)
        
        logger.info(f"Generated {len(embedding_result.embeddings)} embeddings for {len(passages)} passages")
        return documents
    
    async def index_passages_with_entities(self, 
                                         passages: List[Passage], 
                                         entities: List[Entity],
                                         collection_info: CollectionInfo,
                                         doc_metadata: Optional[Dict[str, Any]] = None) -> EnrichedIndexingResult:
        """Index passages with entity enrichment (Iteration 4).
        
        Args:
            passages: List of passages to index
            entities: Extracted entities associated with passages
            collection_info: Collection information for namespace isolation
            doc_metadata: Optional document source metadata
            
        Returns:
            EnrichedIndexingResult with entity statistics and indexing results
            
        Raises:
            IndexingError: If bulk indexing operation fails
        """
        start_time = time.time()
        
        # Generate proper index name using namespace manager
        index_name = self.namespace_manager.generate_index_name(collection_info)
        
        # Choose mapping based on capabilities
        if self.entity_enabled and self.vector_enabled and self.embedding_service:
            mapping = self.mapping_generator.get_entity_passage_mapping()
            logger.info(f"Using entity+vector-enhanced mapping for {index_name}")
        elif self.entity_enabled:
            # Create entity mapping without vectors (fallback)
            mapping = self.mapping_generator.get_entity_passage_mapping()
            logger.info(f"Using entity-enhanced mapping for {index_name}")
        else:
            mapping = self.mapping_generator.get_basic_passage_mapping()
            logger.info(f"Using basic mapping for {index_name}")
        
        # Ensure collection index exists
        await self.index_lifecycle.ensure_collection_index_exists(collection_info, mapping)
        
        # Transform passages to entity-enriched documents
        documents, entity_stats = await self._transform_passages_with_entities(
            passages, entities, doc_metadata
        )
        
        # Bulk index via client
        result_stats = await self.client.bulk_index_documents(index_name, documents)
        
        processing_time = time.time() - start_time
        
        # Convert to EnrichedIndexingResult
        return EnrichedIndexingResult(
            indexed_count=result_stats.get("indexed", 0),
            failed_count=result_stats.get("failed", 0),
            entity_count=entity_stats["total_entities"],
            unique_entity_ids=entity_stats["unique_entity_ids"],
            entity_types_distribution=entity_stats["entity_types_distribution"],
            index_name=index_name,
            collection_id=collection_info.collection_id,
            processing_time_seconds=processing_time,
            errors=result_stats.get("errors", [])
        )
    
    async def _transform_passages_with_entities(self, 
                                              passages: List[Passage], 
                                              entities: List[Entity],
                                              doc_metadata: Optional[Dict[str, Any]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Transform passages to entity-enriched documents (Iteration 4).
        
        Args:
            passages: List of passages to transform
            entities: Extracted entities
            doc_metadata: Optional document metadata
            
        Returns:
            Tuple of (documents, entity_statistics)
        """
        # Group entities by passage ID
        entity_map = {}
        for entity in entities:
            passage_ids = entity.evidence_passages or []
            if not passage_ids and hasattr(entity, 'passage_id'):
                # Fallback: use entity's passage_id if available
                passage_ids = [getattr(entity, 'passage_id')]
            
            for passage_id in passage_ids:
                if passage_id not in entity_map:
                    entity_map[passage_id] = []
                entity_map[passage_id].append(entity)
        
        # Generate base documents (with vectors if enabled)
        if self.vector_enabled and self.embedding_service:
            base_documents = await self._transform_passages_with_vectors(passages)
        else:
            base_documents = [
                self.document_transformer.passage_to_basic_document(passage) 
                for passage in passages
            ]
        
        # Enhance documents with entity data
        enhanced_documents = []
        entity_enrichments = []
        
        for i, (passage, base_doc) in enumerate(zip(passages, base_documents)):
            passage_entities = entity_map.get(passage.passage_id, [])
            
            # Create entity enrichment
            enrichment = self.entity_integration.create_entity_enrichment(
                passage.passage_id, passage_entities
            )
            entity_enrichments.append(enrichment)
            
            # Enhance document with entity data
            enhanced_doc = self.entity_integration.enhance_document_with_entities(
                base_doc,
                passage_entities,
                doc_metadata,
                quality_score=None,  # Could be computed from passage metadata
                embedding_model=self.embedding_service.model_name if self.embedding_service else None
            )
            
            enhanced_documents.append(enhanced_doc)
        
        # Calculate aggregate statistics
        entity_stats = self.entity_integration.get_entity_statistics(entity_enrichments)
        
        logger.info(f"Enhanced {len(passages)} passages with {entity_stats['total_entities']} entities")
        
        return enhanced_documents, entity_stats
    
    async def semantic_search(self, 
                            query_text: str, 
                            collection_ids: List[str], 
                            user_id: Optional[str] = None,
                            k: Optional[int] = None,
                            entity_filters: Optional[Dict[str, List[str]]] = None,
                            metadata_filters: Optional[Dict[str, Any]] = None,
                            score_threshold: Optional[float] = None) -> SemanticSearchResponse:
        """Perform semantic search using kNN vector similarity (Iteration 5).
        
        Args:
            query_text: Natural language query
            collection_ids: List of collection identifiers to search
            user_id: User UUID for private collection access validation
            k: Number of results to return
            entity_filters: Entity-based filters (entity_ids, entity_types)
            metadata_filters: Metadata filters (year, journal, etc.)
            score_threshold: Minimum similarity score threshold
            
        Returns:
            SemanticSearchResponse with ranked results and metadata
            
        Raises:
            RuntimeError: If semantic search is not enabled
            SearchError: If search operation fails
        """
        if not self.semantic_enabled or not self.semantic_search:
            raise RuntimeError("Semantic search not available - requires vector embeddings")
        
        start_time = time.time()
        
        # Create semantic query with embedding
        semantic_query = await self.semantic_search.create_semantic_query(
            query_text=query_text,
            k=k,
            entity_filters=entity_filters,
            metadata_filters=metadata_filters,
            score_threshold=score_threshold
        )
        
        # Get searchable indices with access control
        searchable_indices = self.namespace_manager.get_searchable_indices(collection_ids, user_id)
        
        # Build kNN query with optional prefiltering
        if self.semantic_search.config.enable_entity_prefilter and semantic_query.entity_filters:
            query_dsl = self.semantic_search.build_knn_query_with_prefilter(semantic_query)
        else:
            query_dsl = self.semantic_search.build_knn_query(semantic_query)
        
        # Execute search across all accessible indices
        all_results = []
        for index_name in searchable_indices:
            try:
                raw_results = await self.client.search_documents(index_name, query_dsl, semantic_query.k)
                all_results.extend(raw_results)
            except Exception as e:
                logger.warning(f"Semantic search failed for index {index_name}: {e}")
                continue
        
        # Sort by similarity score and limit results
        all_results.sort(key=lambda x: x.get("_score", 0.0), reverse=True)
        all_results = all_results[:semantic_query.k]
        
        search_time_ms = (time.time() - start_time) * 1000
        
        # Process results into structured response
        response = self.semantic_search.process_knn_results(
            raw_results=all_results,
            semantic_query=semantic_query,
            search_time_ms=search_time_ms
        )
        
        logger.info(f"Semantic search completed: {len(response.results)} results in {search_time_ms:.1f}ms")
        return response
    
    async def hybrid_search(self,
                          query_text: str,
                          collection_ids: List[str],
                          user_id: Optional[str] = None,
                          k: Optional[int] = None,
                          keyword_weight: float = 0.3,
                          semantic_weight: float = 0.7,
                          entity_filters: Optional[Dict[str, List[str]]] = None,
                          metadata_filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Perform hybrid search combining BM25 and kNN (Iteration 5).
        
        Args:
            query_text: Natural language query
            collection_ids: List of collection identifiers to search
            user_id: User UUID for private collection access validation
            k: Number of results to return
            keyword_weight: Weight for BM25 scores (0-1)
            semantic_weight: Weight for kNN scores (0-1)
            entity_filters: Entity-based filters
            metadata_filters: Metadata filters
            
        Returns:
            Combined search results with hybrid scoring
            
        Raises:
            RuntimeError: If semantic search is not enabled
        """
        if not self.semantic_enabled or not self.semantic_search:
            raise RuntimeError("Hybrid search requires semantic search capabilities")
        
        start_time = time.time()
        
        # Run both searches concurrently
        keyword_results_task = asyncio.create_task(
            self.search_across_collections(query_text, collection_ids, user_id, k or 100)
        )
        semantic_results_task = asyncio.create_task(
            self.semantic_search(
                query_text, collection_ids, user_id, k, 
                entity_filters, metadata_filters
            )
        )
        
        keyword_results, semantic_response = await asyncio.gather(
            keyword_results_task, semantic_results_task
        )
        
        # Combine and rank results with hybrid scoring
        combined_results = self._combine_hybrid_results(
            keyword_results, semantic_response.results, 
            keyword_weight, semantic_weight
        )
        
        search_time_ms = (time.time() - start_time) * 1000
        
        return {
            "query_text": query_text,
            "results": combined_results[:k or 100],
            "total_hits": len(combined_results),
            "search_time_ms": search_time_ms,
            "search_mode": SearchMode.HYBRID,
            "weights": {"keyword": keyword_weight, "semantic": semantic_weight},
            "model_info": semantic_response.model_info
        }
    
    def _combine_hybrid_results(self, 
                              keyword_results: List[SearchResult], 
                              semantic_results: List[SemanticSearchResult],
                              keyword_weight: float, 
                              semantic_weight: float) -> List[Dict[str, Any]]:
        """Combine keyword and semantic results with hybrid scoring.
        
        Args:
            keyword_results: BM25 search results
            semantic_results: kNN search results  
            keyword_weight: Weight for BM25 scores
            semantic_weight: Weight for kNN scores
            
        Returns:
            Combined results with hybrid scores
        """
        # Create lookup maps
        keyword_map = {r.passage_id: r for r in keyword_results}
        semantic_map = {r.passage_id: r for r in semantic_results}
        
        # Get all unique passage IDs
        all_passage_ids = set(keyword_map.keys()) | set(semantic_map.keys())
        
        combined_results = []
        for passage_id in all_passage_ids:
            keyword_result = keyword_map.get(passage_id)
            semantic_result = semantic_map.get(passage_id)
            
            # Normalize scores to 0-1 range
            keyword_score = self._normalize_bm25_score(keyword_result.score) if keyword_result else 0.0
            semantic_score = semantic_result.similarity_score if semantic_result else 0.0
            
            # Calculate hybrid score
            hybrid_score = (keyword_weight * keyword_score) + (semantic_weight * semantic_score)
            
            # Use the result with more complete information
            base_result = keyword_result or semantic_result
            
            combined_result = {
                "passage_id": passage_id,
                "doc_id": base_result.doc_id if hasattr(base_result, 'doc_id') else base_result.doc_id,
                "text": base_result.text,
                "section": base_result.section,
                "collection_id": base_result.collection_id,
                "hybrid_score": hybrid_score,
                "keyword_score": keyword_score,
                "semantic_score": semantic_score,
                "entities": getattr(semantic_result, 'entities', []) if semantic_result else [],
                "source_metadata": getattr(semantic_result, 'source_metadata', {}) if semantic_result else {}
            }
            combined_results.append(combined_result)
        
        # Sort by hybrid score
        combined_results.sort(key=lambda x: x["hybrid_score"], reverse=True)
        return combined_results
    
    def _normalize_bm25_score(self, bm25_score: float) -> float:
        """Normalize BM25 score to 0-1 range for hybrid combination.
        
        Args:
            bm25_score: Raw BM25 score
            
        Returns:
            Normalized score (0-1)
        """
        # Simple sigmoid normalization - could be refined based on score distribution
        import math
        return 1.0 / (1.0 + math.exp(-bm25_score / 10.0))
    
    # Iteration 7: Provenance and Metadata Methods
    
    def create_ingestion_run(self,
                           user_id: str,
                           collection_info: CollectionInfo,
                           pipeline_config: Dict[str, Any],
                           source_config: Dict[str, Any]) -> Optional[str]:
        """Create a new ingestion run for comprehensive provenance tracking."""
        if not self.enable_provenance or not self.provenance_tracker:
            return None
        
        # Track collection provenance
        self.provenance_tracker.track_collection_provenance(
            collection_info=collection_info,
            owner_user_id=user_id,
            collection_name=collection_info.collection_id
        )
        
        # Create ingestion run
        run_id = self.provenance_tracker.create_ingestion_run(
            user_id=user_id,
            collection_id=collection_info.collection_id,
            pipeline_config=pipeline_config,
            source_config=source_config
        )
        
        logger.info(f"Created ingestion run {run_id} with provenance tracking")
        return run_id
    
    def complete_ingestion_run(self,
                             run_id: str,
                             final_statistics: Dict[str, Any] = None,
                             quality_report: Dict[str, Any] = None) -> None:
        """Complete an ingestion run with final statistics."""
        if not self.enable_provenance or not self.provenance_tracker:
            return
        
        self.provenance_tracker.complete_ingestion_run(
            run_id=run_id,
            final_statistics=final_statistics,
            quality_report=quality_report
        )
        
        logger.info(f"Completed ingestion run {run_id}")
    
    def track_document_provenance(self,
                                document_id: str,
                                collection_id: str,
                                user_id: str,
                                run_id: str,
                                source_metadata: Dict[str, Any],
                                quality_scores: Dict[str, float] = None) -> None:
        """Track document-level provenance information."""
        if not self.enable_provenance or not self.provenance_tracker:
            return
        
        self.provenance_tracker.track_document_provenance(
            document_id=document_id,
            collection_id=collection_id,
            user_id=user_id,
            run_id=run_id,
            source_metadata=source_metadata,
            pipeline_config=f"indexer_v{self.version}",
            quality_scores=quality_scores
        )
    
    def track_entity_provenance(self,
                              entities: List[Entity],
                              run_id: str,
                              extraction_model_info: Dict[str, str]) -> None:
        """Track entity extraction provenance."""
        if not self.enable_provenance or not self.provenance_tracker:
            return
        
        # Create model info for NER model
        extraction_model = ModelInfo(
            model_name=extraction_model_info.get("ner_model", "unknown"),
            model_version=extraction_model_info.get("ner_version", "unknown"),
            model_type="ner",
            provider="scispacy"
        )
        
        normalization_model = None
        if "norm_model" in extraction_model_info:
            normalization_model = ModelInfo(
                model_name=extraction_model_info["norm_model"],
                model_version=extraction_model_info.get("norm_version", "unknown"),
                model_type="normalization",
                provider=extraction_model_info.get("registry_source", "unknown")
            )
        
        for entity in entities:
            self.provenance_tracker.track_entity_provenance(
                entity=entity,
                extraction_run_id=run_id,
                extraction_model=extraction_model,
                normalization_model=normalization_model
            )
    
    def log_search_access(self,
                         query_text: str,
                         user_id: str,
                         collection_ids: List[str],
                         results: List[SearchResult],
                         search_mode: str = "keyword") -> None:
        """Log search access events for provenance tracking."""
        if not self.enable_provenance or not self.provenance_tracker:
            return
        
        # Log access events for each document found
        document_ids = set()
        for result in results:
            if result.doc_id not in document_ids:
                document_ids.add(result.doc_id)
                
                self.provenance_tracker.log_access_event(
                    document_id=result.doc_id,
                    user_id=user_id,
                    access_type="search",
                    metadata={
                        "query": query_text,
                        "search_mode": search_mode,
                        "relevance_score": result.score,
                        "collection_ids": collection_ids
                    }
                )
    
    def get_provenance_report(self, query: ProvenanceQuery) -> Optional[ProvenanceReport]:
        """Generate comprehensive provenance report."""
        if not self.enable_provenance or not self.provenance_tracker:
            return None
        
        return self.provenance_tracker.query_provenance(query)
    
    def get_provenance_statistics(self) -> Optional[Dict[str, Any]]:
        """Get provenance tracking statistics."""
        if not self.enable_provenance or not self.provenance_tracker:
            return None
        
        base_stats = self.provenance_tracker.get_statistics()
        base_stats.update({
            "indexer_version": self.version,
            "vector_enabled": self.vector_enabled,
            "entity_enabled": self.entity_enabled,
            "semantic_enabled": self.semantic_enabled
        })
        
        return base_stats