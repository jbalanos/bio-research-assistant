"""OpenSearch client and utilities for Bio Research Assistant.

This module provides OpenSearch-specific implementations for:
- Connection management and client operations
- Index mapping generation for different document types
- Document transformation between internal models and OpenSearch format
"""

from typing import List, Dict, Any, Optional
import json
import logging

from opensearchpy import AsyncOpenSearch
from opensearchpy.exceptions import OpenSearchException, NotFoundError

from bra.models import Passage, OpenSearchConfig, SearchResult

logger = logging.getLogger(__name__)


class OpenSearchClient:
    """Real OpenSearch client wrapper for indexing and search operations."""
    
    def __init__(self, config: OpenSearchConfig):
        """Initialize OpenSearch client with connection configuration.
        
        Args:
            config: OpenSearch connection and operational configuration
        """
        self.config = config
        self.client = None  # Will be initialized in connect()
    
    async def connect(self) -> bool:
        """Establish connection to OpenSearch cluster.
        
        Returns:
            True if connection successful, False otherwise
            
        Raises:
            ConnectionError: If unable to connect to OpenSearch
        """
        try:
            self.client = AsyncOpenSearch(
                hosts=[self.config.url],
                timeout=self.config.timeout_seconds,
                max_retries=self.config.max_retries,
                retry_on_timeout=True
            )
            
            # Test connection with cluster health check
            health = await self.client.cluster.health()
            logger.info(f"Connected to OpenSearch cluster: {health['cluster_name']}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to OpenSearch: {e}")
            raise ConnectionError(f"OpenSearch connection failed: {e}") from e
    
    async def create_index(self, index_name: str, mapping: Dict[str, Any]) -> bool:
        """Create OpenSearch index with specified mapping.
        
        Args:
            index_name: Name of the index to create
            mapping: OpenSearch mapping configuration
            
        Returns:
            True if index created successfully
            
        Raises:
            IndexCreationError: If index creation fails
        """
        try:
            # Check if index already exists
            exists = await self.client.indices.exists(index=index_name)
            if exists:
                logger.info(f"Index {index_name} already exists")
                return True
            
            # Create index with mapping
            response = await self.client.indices.create(
                index=index_name,
                body=mapping
            )
            
            logger.info(f"Created index {index_name}: {response}")
            return response.get("acknowledged", False)
            
        except Exception as e:
            logger.error(f"Failed to create index {index_name}: {e}")
            raise Exception(f"Index creation failed: {e}") from e
    
    async def bulk_index_documents(self, index_name: str, documents: List[Dict[str, Any]]) -> Dict[str, int]:
        """Bulk index documents into OpenSearch.
        
        Args:
            index_name: Target index name
            documents: List of documents to index
            
        Returns:
            Dictionary with indexing statistics (indexed, failed counts)
            
        Raises:
            BulkIndexingError: If bulk operation fails
        """
        try:
            # Prepare bulk data in OpenSearch format
            bulk_data = []
            for doc in documents:
                # Use passage_id as document ID
                doc_id = doc.get("passage_id", "")
                
                # Add index action
                bulk_data.append({
                    "index": {
                        "_index": index_name,
                        "_id": doc_id
                    }
                })
                # Add document
                bulk_data.append(doc)
            
            # Execute bulk indexing
            response = await self.client.bulk(body=bulk_data)
            
            # Parse response for statistics
            indexed_count = 0
            failed_count = 0
            errors = []
            
            for item in response.get("items", []):
                if "index" in item:
                    if item["index"].get("status") in [200, 201]:
                        indexed_count += 1
                    else:
                        failed_count += 1
                        errors.append({
                            "doc_id": item["index"].get("_id"),
                            "error": item["index"].get("error")
                        })
            
            logger.info(f"Bulk indexed {indexed_count} documents, {failed_count} failed")
            
            return {
                "indexed": indexed_count,
                "failed": failed_count,
                "errors": errors
            }
            
        except Exception as e:
            logger.error(f"Bulk indexing failed: {e}")
            raise Exception(f"Bulk indexing error: {e}") from e
    
    async def search_documents(self, index_name: str, query: Dict[str, Any], size: int = 100) -> List[Dict[str, Any]]:
        """Search documents using OpenSearch query DSL.
        
        Args:
            index_name: Index to search
            query: OpenSearch query DSL
            size: Maximum results to return
            
        Returns:
            List of search result documents
            
        Raises:
            SearchError: If search operation fails
        """
        try:
            # Add size parameter to query
            search_body = {**query, "size": size}
            
            # Execute search
            response = await self.client.search(
                index=index_name,
                body=search_body
            )
            
            # Extract hits and add score information
            results = []
            for hit in response.get("hits", {}).get("hits", []):
                # Combine source data with score
                result_doc = hit.get("_source", {})
                result_doc["_score"] = hit.get("_score", 0.0)
                results.append(result_doc)
            
            logger.info(f"Search returned {len(results)} results")
            return results
            
        except NotFoundError:
            logger.warning(f"Index {index_name} not found")
            return []
        except Exception as e:
            logger.error(f"Search failed: {e}")
            raise Exception(f"Search error: {e}") from e


class IndexMappingGenerator:
    """Generates OpenSearch index mappings for different document types."""
    
    @staticmethod
    def get_basic_passage_mapping() -> Dict[str, Any]:
        """Generate basic passage mapping for Iteration 1.
        
        Returns:
            OpenSearch mapping configuration for text-only passages
        """
        return {
            "settings": {
                "analysis": {
                    "analyzer": {
                        "biomed_text": {
                            "type": "custom",
                            "tokenizer": "standard",
                            "filter": ["lowercase", "asciifolding"]
                        }
                    }
                }
            },
            "mappings": {
                "properties": {
                    "passage_id": {"type": "keyword"},
                    "doc_id": {"type": "keyword"},
                    "section": {"type": "keyword"},
                    "text": {
                        "type": "text", 
                        "analyzer": "biomed_text",
                        "fields": {
                            "keyword": {"type": "keyword", "ignore_above": 256}
                        }
                    },
                    "char_start": {"type": "integer"},
                    "char_end": {"type": "integer"},
                    "from_collection": {"type": "keyword"}
                }
            }
        }
    
    @staticmethod
    def get_vector_passage_mapping() -> Dict[str, Any]:
        """Generate vector-enhanced passage mapping for Iteration 3.
        
        Returns:
            OpenSearch mapping with knn_vector field for semantic search
        """
        return {
            "settings": {
                "analysis": {
                    "analyzer": {
                        "biomed_text": {
                            "type": "custom",
                            "tokenizer": "standard",
                            "filter": ["lowercase", "asciifolding"]
                        }
                    }
                },
                "index": {
                    "knn": True,
                    "knn.algo_param.ef_search": 100
                }
            },
            "mappings": {
                "properties": {
                    "passage_id": {"type": "keyword"},
                    "doc_id": {"type": "keyword"},
                    "section": {"type": "keyword"},
                    "text": {
                        "type": "text", 
                        "analyzer": "biomed_text",
                        "fields": {
                            "keyword": {"type": "keyword", "ignore_above": 256}
                        }
                    },
                    "vector": {
                        "type": "knn_vector",
                        "dimension": 768,
                        "method": {
                            "name": "hnsw",
                            "space_type": "cosinesimil",
                            "engine": "nmslib",
                            "parameters": {
                                "ef_construction": 128,
                                "m": 24
                            }
                        }
                    },
                    "char_start": {"type": "integer"},
                    "char_end": {"type": "integer"},
                    "from_collection": {"type": "keyword"},
                    "embedding_model": {"type": "keyword"}
                }
            }
        }
    
    @staticmethod
    def get_entity_passage_mapping() -> Dict[str, Any]:
        """Generate entity-enhanced passage mapping for Iteration 4.
        
        Returns:
            OpenSearch mapping with nested entities and flattened arrays
        """
        return {
            "settings": {
                "analysis": {
                    "analyzer": {
                        "biomed_text": {
                            "type": "custom",
                            "tokenizer": "standard",
                            "filter": ["lowercase", "asciifolding"]
                        }
                    }
                },
                "index": {
                    "knn": True,
                    "knn.algo_param.ef_search": 100
                }
            },
            "mappings": {
                "properties": {
                    "passage_id": {"type": "keyword"},
                    "doc_id": {"type": "keyword"},
                    "section": {"type": "keyword"},
                    "text": {
                        "type": "text", 
                        "analyzer": "biomed_text",
                        "fields": {
                            "keyword": {"type": "keyword", "ignore_above": 256}
                        }
                    },
                    "vector": {
                        "type": "knn_vector",
                        "dimension": 768,
                        "method": {
                            "name": "hnsw",
                            "space_type": "cosinesimil",
                            "engine": "nmslib",
                            "parameters": {
                                "ef_construction": 128,
                                "m": 24
                            }
                        }
                    },
                    "entities": {
                        "type": "nested",
                        "properties": {
                            "entity_id": {"type": "keyword"},
                            "type": {"type": "keyword"},
                            "surface": {"type": "text", "analyzer": "biomed_text"},
                            "norm": {"type": "keyword"},
                            "registry": {"type": "keyword"},
                            "confidence": {"type": "half_float"},
                            "char_start": {"type": "integer"},
                            "char_end": {"type": "integer"},
                            "ner_confidence": {"type": "half_float"},
                            "norm_confidence": {"type": "half_float"}
                        }
                    },
                    "entity_ids": {"type": "keyword"},
                    "entity_types": {"type": "keyword"},
                    "source": {
                        "properties": {
                            "title": {"type": "text", "analyzer": "biomed_text"},
                            "journal": {"type": "keyword"},
                            "year": {"type": "short"},
                            "doi": {"type": "keyword"},
                            "license": {"type": "keyword"}
                        }
                    },
                    "meta": {
                        "properties": {
                            "quality_score": {"type": "half_float"},
                            "embedding_model": {"type": "keyword"},
                            "schema_version": {"type": "keyword"},
                            "indexed_at": {"type": "date"}
                        }
                    },
                    "entity_stats": {
                        "properties": {
                            "total_entities": {"type": "short"},
                            "unique_entity_ids": {"type": "short"},
                            "avg_confidence": {"type": "half_float"},
                            "high_confidence_entities": {"type": "short"}
                        }
                    },
                    "char_start": {"type": "integer"},
                    "char_end": {"type": "integer"},
                    "from_collection": {"type": "keyword"},
                    "embedding_model": {"type": "keyword"}
                }
            }
        }


class DocumentTransformer:
    """Transforms Passage objects into OpenSearch document format."""
    
    @staticmethod
    def passage_to_basic_document(passage: Passage) -> Dict[str, Any]:
        """Convert Passage to basic OpenSearch document (Iteration 1).
        
        Args:
            passage: Passage object to transform
            
        Returns:
            OpenSearch document with doc_id, section, text fields only
        """
        return {
            "passage_id": passage.passage_id,
            "doc_id": passage.doc_id,
            "section": passage.section,
            "text": passage.text,
            "char_start": passage.char_start,
            "char_end": passage.char_end,
            "from_collection": passage.from_collection
        }
    
    @staticmethod
    def passage_to_vector_document(passage: Passage, vector: List[float], model_name: str) -> Dict[str, Any]:
        """Convert Passage with vector embedding to OpenSearch document (Iteration 3).
        
        Args:
            passage: Passage object to transform
            vector: Vector embedding for the passage
            model_name: Name of the embedding model used
            
        Returns:
            OpenSearch document with vector field for semantic search
        """
        return {
            "passage_id": passage.passage_id,
            "doc_id": passage.doc_id,
            "section": passage.section,
            "text": passage.text,
            "vector": vector,
            "char_start": passage.char_start,
            "char_end": passage.char_end,
            "from_collection": passage.from_collection,
            "embedding_model": model_name
        }


class QueryBuilder:
    """Builds OpenSearch queries for different search types."""
    
    @staticmethod
    def build_simple_text_query(query_text: str) -> Dict[str, Any]:
        """Build simple BM25 text query for Iteration 1.
        
        Args:
            query_text: Text to search for
            
        Returns:
            OpenSearch query DSL for basic text matching
        """
        return {
            "query": {
                "multi_match": {
                    "query": query_text,
                    "fields": ["text^2", "section"],
                    "type": "best_fields",
                    "operator": "or"
                }
            },
            "sort": [
                {"_score": {"order": "desc"}}
            ]
        }
    
    @staticmethod
    def build_entity_boosted_query(query_text: str, entity_boosts: Dict[str, float] = None) -> Dict[str, Any]:
        """Build BM25 text query with entity-based boosting (Iteration 4).
        
        Args:
            query_text: Text to search for
            entity_boosts: Dictionary mapping entity IDs to boost values
            
        Returns:
            OpenSearch query DSL with entity boosting
        """
        base_query = {
            "query": {
                "bool": {
                    "must": {
                        "multi_match": {
                            "query": query_text,
                            "fields": ["text^2", "section", "source.title"],
                            "type": "best_fields",
                            "operator": "or"
                        }
                    }
                }
            },
            "sort": [
                {"_score": {"order": "desc"}}
            ]
        }
        
        # Add entity boosts if provided
        if entity_boosts:
            should_clauses = []
            for entity_id, boost in entity_boosts.items():
                should_clauses.append({
                    "terms": {
                        "entity_ids": [entity_id],
                        "boost": boost
                    }
                })
            
            base_query["query"]["bool"]["should"] = should_clauses
        
        return base_query
    
    @staticmethod
    def build_entity_filter_query(query_text: str, 
                                entity_ids: List[str] = None,
                                entity_types: List[str] = None,
                                min_year: int = None) -> Dict[str, Any]:
        """Build query with entity and metadata filtering (Iteration 4).
        
        Args:
            query_text: Text to search for
            entity_ids: Entity IDs to filter by
            entity_types: Entity types to filter by
            min_year: Minimum publication year
            
        Returns:
            OpenSearch query DSL with entity filtering
        """
        query = {
            "query": {
                "bool": {
                    "must": {
                        "multi_match": {
                            "query": query_text,
                            "fields": ["text^2", "section", "source.title"],
                            "type": "best_fields"
                        }
                    }
                }
            },
            "sort": [
                {"_score": {"order": "desc"}}
            ]
        }
        
        # Build filter clauses
        filters = []
        
        if entity_ids:
            filters.append({
                "terms": {"entity_ids": entity_ids}
            })
        
        if entity_types:
            filters.append({
                "terms": {"entity_types": entity_types}
            })
        
        if min_year:
            filters.append({
                "range": {"source.year": {"gte": min_year}}
            })
        
        # Add filters to query
        if filters:
            query["query"]["bool"]["filter"] = filters
        
        return query
    
    @staticmethod
    def build_nested_entity_query(query_text: str, 
                                 entity_surface: str = None,
                                 min_confidence: float = None) -> Dict[str, Any]:
        """Build query using nested entity search (Iteration 4).
        
        Args:
            query_text: Main text to search for
            entity_surface: Entity surface form to search in nested entities
            min_confidence: Minimum entity confidence threshold
            
        Returns:
            OpenSearch query DSL with nested entity queries
        """
        query = {
            "query": {
                "bool": {
                    "must": {
                        "multi_match": {
                            "query": query_text,
                            "fields": ["text^2", "section"],
                            "type": "best_fields"
                        }
                    }
                }
            },
            "sort": [
                {"_score": {"order": "desc"}}
            ]
        }
        
        # Build nested entity query
        nested_conditions = []
        
        if entity_surface:
            nested_conditions.append({
                "match": {"entities.surface": entity_surface}
            })
        
        if min_confidence:
            nested_conditions.append({
                "range": {"entities.confidence": {"gte": min_confidence}}
            })
        
        # Add nested query if conditions exist
        if nested_conditions:
            nested_query = {
                "nested": {
                    "path": "entities",
                    "query": {
                        "bool": {
                            "must": nested_conditions
                        }
                    }
                }
            }
            
            # Add as should clause to boost matching
            if "should" not in query["query"]["bool"]:
                query["query"]["bool"]["should"] = []
            query["query"]["bool"]["should"].append(nested_query)
        
        return query
    
    @staticmethod
    def build_knn_query(query_vector: List[float], 
                       k: int = 100,
                       ef_search: int = 128,
                       min_score: float = None) -> Dict[str, Any]:
        """Build pure kNN query for semantic search (Iteration 5).
        
        Args:
            query_vector: Query embedding vector
            k: Number of nearest neighbors to retrieve
            ef_search: HNSW ef_search parameter
            min_score: Minimum similarity score threshold
            
        Returns:
            OpenSearch kNN query DSL
        """
        query = {
            "size": k,
            "query": {
                "knn": {
                    "vector": {
                        "vector": query_vector,
                        "k": k,
                        "ef_search": ef_search
                    }
                }
            }
        }
        
        if min_score:
            query["min_score"] = min_score
        
        return query
    
    @staticmethod
    def build_filtered_knn_query(query_vector: List[float],
                                k: int = 100,
                                entity_ids: List[str] = None,
                                entity_types: List[str] = None,
                                min_year: int = None,
                                min_confidence: float = None) -> Dict[str, Any]:
        """Build kNN query with entity and metadata filtering (Iteration 5).
        
        Args:
            query_vector: Query embedding vector
            k: Number of nearest neighbors to retrieve
            entity_ids: Entity IDs to filter by
            entity_types: Entity types to filter by
            min_year: Minimum publication year
            min_confidence: Minimum entity confidence threshold
            
        Returns:
            OpenSearch kNN query with filters
        """
        # Build filter clauses
        filters = []
        
        if entity_ids:
            filters.append({"terms": {"entity_ids": entity_ids}})
        
        if entity_types:
            filters.append({"terms": {"entity_types": entity_types}})
        
        if min_year:
            filters.append({"range": {"source.year": {"gte": min_year}}})
        
        if min_confidence:
            # Filter by minimum entity confidence in nested entities
            filters.append({
                "nested": {
                    "path": "entities",
                    "query": {
                        "range": {"entities.confidence": {"gte": min_confidence}}
                    }
                }
            })
        
        # Base query structure
        query = {
            "size": k,
            "query": {
                "bool": {
                    "must": {
                        "knn": {
                            "vector": {
                                "vector": query_vector,
                                "k": k * 2  # Increase candidate set for better recall with filters
                            }
                        }
                    }
                }
            }
        }
        
        # Add filters if any exist
        if filters:
            query["query"]["bool"]["filter"] = filters
        
        return query
    
    @staticmethod
    def build_hybrid_query(query_text: str,
                          query_vector: List[float],
                          k: int = 100,
                          text_weight: float = 0.5,
                          vector_weight: float = 0.5) -> Dict[str, Any]:
        """Build hybrid query combining BM25 and kNN (Iteration 6 preview).
        
        Args:
            query_text: Text query for BM25
            query_vector: Query embedding for kNN
            k: Number of results to retrieve
            text_weight: Weight for BM25 scores
            vector_weight: Weight for kNN scores
            
        Returns:
            OpenSearch hybrid query DSL
        """
        # Note: This is a preview for Iteration 6
        # Full hybrid search will use client-side RRF
        query = {
            "size": k,
            "query": {
                "bool": {
                    "should": [
                        {
                            "multi_match": {
                                "query": query_text,
                                "fields": ["text^2", "section", "source.title"],
                                "type": "best_fields",
                                "boost": text_weight
                            }
                        },
                        {
                            "knn": {
                                "vector": {
                                    "vector": query_vector,
                                    "k": k,
                                    "boost": vector_weight
                                }
                            }
                        }
                    ],
                    "minimum_should_match": 1
                }
            }
        }
        
        return query