"""Semantic search service for Bio Research Assistant.

This module provides semantic search capabilities using vector embeddings
and kNN search with optional entity prefiltering.
"""

from typing import List, Dict, Any, Optional, Tuple
import time
import logging

from bra.models import (
    SemanticSearchConfig, SemanticQuery, SemanticSearchResult, 
    SemanticSearchResponse, SearchMode
)
from bra.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)


class SemanticSearchService:
    """Service for semantic search using vector embeddings and kNN."""
    
    def __init__(self, 
                 embedding_service: EmbeddingService,
                 config: Optional[SemanticSearchConfig] = None):
        """Initialize semantic search service.
        
        Args:
            embedding_service: Embedding service for query vector generation
            config: Semantic search configuration
        """
        self.embedding_service = embedding_service
        self.config = config or SemanticSearchConfig()
        self.version = "1.0.0"
    
    async def create_semantic_query(self, 
                                  query_text: str,
                                  k: Optional[int] = None,
                                  entity_filters: Optional[Dict[str, List[str]]] = None,
                                  metadata_filters: Optional[Dict[str, Any]] = None,
                                  score_threshold: Optional[float] = None) -> SemanticQuery:
        """Create semantic query with vector embedding.
        
        Args:
            query_text: Text query to embed
            k: Number of results to retrieve
            entity_filters: Entity-based filters
            metadata_filters: Metadata filters
            score_threshold: Minimum similarity score
            
        Returns:
            SemanticQuery with embedded vector
            
        Raises:
            EmbeddingGenerationError: If query embedding fails
        """
        # Generate query embedding
        query_vector_embedding = await self.embedding_service.generate_single_embedding(
            query_text, f"query_{hash(query_text)}"
        )
        
        return SemanticQuery(
            query_text=query_text,
            query_vector=query_vector_embedding.vector,
            k=k or self.config.k,
            entity_filters=entity_filters,
            metadata_filters=metadata_filters,
            score_threshold=score_threshold or self.config.score_threshold
        )
    
    def build_knn_query(self, 
                       semantic_query: SemanticQuery,
                       ef_search: Optional[int] = None) -> Dict[str, Any]:
        """Build OpenSearch kNN query from semantic query.
        
        Args:
            semantic_query: Semantic query with vector and filters
            ef_search: HNSW ef_search parameter override
            
        Returns:
            OpenSearch kNN query DSL
        """
        # Base kNN query
        knn_query = {
            "size": semantic_query.k,
            "query": {
                "knn": {
                    "vector": {
                        "vector": semantic_query.query_vector,
                        "k": semantic_query.k
                    }
                }
            }
        }
        
        # Add ef_search parameter if specified
        if ef_search or self.config.ef_search:
            knn_query["query"]["knn"]["vector"]["ef_search"] = ef_search or self.config.ef_search
        
        # Add score threshold if specified
        if semantic_query.score_threshold:
            knn_query["min_score"] = semantic_query.score_threshold
        
        # Add entity and metadata filters
        filters = self._build_filters(semantic_query)
        if filters:
            # Wrap kNN in bool query with filters
            knn_query["query"] = {
                "bool": {
                    "must": knn_query["query"],
                    "filter": filters
                }
            }
        
        return knn_query
    
    def build_knn_query_with_prefilter(self,
                                     semantic_query: SemanticQuery,
                                     prefilter_size: int = 1000) -> Dict[str, Any]:
        """Build kNN query with entity prefiltering for better precision.
        
        Args:
            semantic_query: Semantic query with vector and filters
            prefilter_size: Size of prefilter candidate set
            
        Returns:
            OpenSearch kNN query with prefiltering
        """
        if not self.config.enable_entity_prefilter or not semantic_query.entity_filters:
            return self.build_knn_query(semantic_query)
        
        # Build prefilter query
        filters = self._build_filters(semantic_query)
        
        query = {
            "size": semantic_query.k,
            "query": {
                "bool": {
                    "filter": filters,
                    "must": {
                        "knn": {
                            "vector": {
                                "vector": semantic_query.query_vector,
                                "k": prefilter_size,  # Larger candidate set for prefiltering
                                "ef_search": self.config.ef_search
                            }
                        }
                    }
                }
            }
        }
        
        if semantic_query.score_threshold:
            query["min_score"] = semantic_query.score_threshold
        
        return query
    
    def _build_filters(self, semantic_query: SemanticQuery) -> List[Dict[str, Any]]:
        """Build filter clauses from semantic query.
        
        Args:
            semantic_query: Semantic query with filters
            
        Returns:
            List of filter clauses
        """
        filters = []
        
        # Entity filters
        if semantic_query.entity_filters:
            for filter_type, values in semantic_query.entity_filters.items():
                if filter_type == "entity_ids":
                    filters.append({"terms": {"entity_ids": values}})
                elif filter_type == "entity_types":
                    filters.append({"terms": {"entity_types": values}})
        
        # Metadata filters
        if semantic_query.metadata_filters:
            for field, value in semantic_query.metadata_filters.items():
                if isinstance(value, dict):
                    # Range query (e.g., year >= 2020)
                    filters.append({"range": {field: value}})
                elif isinstance(value, list):
                    # Terms query
                    filters.append({"terms": {field: value}})
                else:
                    # Term query
                    filters.append({"term": {field: value}})
        
        return filters
    
    def process_knn_results(self, 
                          raw_results: List[Dict[str, Any]],
                          semantic_query: SemanticQuery,
                          search_time_ms: float) -> SemanticSearchResponse:
        """Process raw kNN search results into structured response.
        
        Args:
            raw_results: Raw OpenSearch results
            semantic_query: Original semantic query
            search_time_ms: Search execution time
            
        Returns:
            Structured semantic search response
        """
        results = []
        
        for i, hit in enumerate(raw_results):
            source = hit.get("_source", {})
            
            # Extract entities if present
            entities = source.get("entities", [])
            
            # Extract source metadata
            source_metadata = source.get("source", {})
            
            # Normalize similarity score from OpenSearch score
            similarity_score = self._normalize_similarity_score(hit.get("_score", 0.0))
            
            result = SemanticSearchResult(
                passage_id=source.get("passage_id", ""),
                doc_id=source.get("doc_id", ""),
                text=source.get("text", ""),
                section=source.get("section", ""),
                similarity_score=similarity_score,
                collection_id=source.get("from_collection", ""),
                entities=entities,
                source_metadata=source_metadata,
                rank=i + 1
            )
            results.append(result)
        
        # Build filters applied info
        filters_applied = {}
        if semantic_query.entity_filters:
            filters_applied["entity_filters"] = semantic_query.entity_filters
        if semantic_query.metadata_filters:
            filters_applied["metadata_filters"] = semantic_query.metadata_filters
        if semantic_query.score_threshold:
            filters_applied["score_threshold"] = semantic_query.score_threshold
        
        return SemanticSearchResponse(
            query_text=semantic_query.query_text,
            results=results,
            total_hits=len(results),
            search_time_ms=search_time_ms,
            k=semantic_query.k,
            filters_applied=filters_applied,
            model_info={
                "model_name": self.embedding_service.model_name,
                "dimension": self.embedding_service.dimension
            }
        )
    
    def _normalize_similarity_score(self, opensearch_score: float) -> float:
        """Normalize OpenSearch cosine similarity score to 0-1 range.
        
        Args:
            opensearch_score: Raw OpenSearch score
            
        Returns:
            Normalized similarity score (0-1)
        """
        # OpenSearch cosine similarity returns (1 + cosine_sim) / 2
        # We want the raw cosine similarity which is in [-1, 1]
        # Then normalize to [0, 1]
        if opensearch_score <= 0:
            return 0.0
        
        # Assuming OpenSearch returns normalized scores already
        # This might need adjustment based on actual OpenSearch behavior
        return min(1.0, opensearch_score)
    
    def get_search_stats(self, response: SemanticSearchResponse) -> Dict[str, Any]:
        """Get search statistics from semantic search response.
        
        Args:
            response: Semantic search response
            
        Returns:
            Dictionary with search statistics
        """
        if not response.results:
            return {
                "total_results": 0,
                "avg_similarity": 0.0,
                "min_similarity": 0.0,
                "max_similarity": 0.0
            }
        
        similarities = [r.similarity_score for r in response.results]
        
        return {
            "total_results": len(response.results),
            "avg_similarity": sum(similarities) / len(similarities),
            "min_similarity": min(similarities),
            "max_similarity": max(similarities),
            "search_time_ms": response.search_time_ms,
            "k_requested": response.k,
            "model_used": response.model_info.get("model_name", "unknown")
        }