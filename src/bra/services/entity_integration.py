"""Entity integration service for Bio Research Assistant.

This module provides entity flattening and document enhancement functionality
for ADR-compliant indexing with entity support.
"""

from typing import List, Dict, Any, Tuple, Optional
from collections import Counter
import logging

from bra.models import Passage, Entity, EntityEnrichment, DocumentSource, DocumentMeta

logger = logging.getLogger(__name__)


class EntityIntegrationService:
    """Service for integrating entity data into indexable documents."""
    
    def __init__(self):
        """Initialize entity integration service."""
        self.version = "1.0.0"
    
    def flatten_entities(self, entities: List[Entity]) -> Tuple[List[str], List[str]]:
        """Flatten entity objects into ID and type arrays for fast filtering.
        
        Args:
            entities: List of extracted entities
            
        Returns:
            Tuple of (entity_ids, entity_types) arrays
        """
        entity_ids = []
        entity_types = []
        
        for entity in entities:
            if entity.entity_id:  # Only include entities with valid IDs
                entity_ids.append(entity.entity_id)
                entity_types.append(entity.type.value)  # Convert enum to string
        
        return entity_ids, entity_types
    
    def create_entity_enrichment(self, passage_id: str, entities: List[Entity]) -> EntityEnrichment:
        """Create entity enrichment container for a passage.
        
        Args:
            passage_id: Passage identifier
            entities: Extracted entities for the passage
            
        Returns:
            EntityEnrichment container with flattened arrays
        """
        entity_ids, entity_types = self.flatten_entities(entities)
        
        # Generate extraction statistics
        type_counts = Counter(entity_types)
        extraction_stats = {
            "total_entities": len(entities),
            "unique_entity_ids": len(set(entity_ids)),
            "entity_type_distribution": dict(type_counts),
            "avg_confidence": sum(e.final_conf for e in entities) / len(entities) if entities else 0.0,
            "high_confidence_entities": sum(1 for e in entities if e.final_conf >= 0.8)
        }
        
        return EntityEnrichment(
            passage_id=passage_id,
            entities=entities,
            entity_ids=entity_ids,
            entity_types=entity_types,
            extraction_stats=extraction_stats
        )
    
    def create_document_source(self, doc_metadata: Optional[Dict[str, Any]] = None) -> DocumentSource:
        """Create document source metadata.
        
        Args:
            doc_metadata: Optional document metadata dictionary
            
        Returns:
            DocumentSource with available metadata
        """
        if not doc_metadata:
            return DocumentSource()
        
        return DocumentSource(
            title=doc_metadata.get("title"),
            journal=doc_metadata.get("journal"),
            year=doc_metadata.get("year"),
            doi=doc_metadata.get("doi"),
            license=doc_metadata.get("license", "unknown")
        )
    
    def create_document_meta(self, 
                           quality_score: Optional[float] = None,
                           embedding_model: Optional[str] = None,
                           schema_version: str = "v1") -> DocumentMeta:
        """Create document metadata.
        
        Args:
            quality_score: Document quality score
            embedding_model: Embedding model used
            schema_version: Document schema version
            
        Returns:
            DocumentMeta with metadata
        """
        return DocumentMeta(
            quality_score=quality_score,
            embedding_model=embedding_model,
            schema_version=schema_version
        )
    
    def enhance_document_with_entities(self, 
                                     base_document: Dict[str, Any],
                                     entities: List[Entity],
                                     source_metadata: Optional[Dict[str, Any]] = None,
                                     quality_score: Optional[float] = None,
                                     embedding_model: Optional[str] = None) -> Dict[str, Any]:
        """Enhance document with entity data following ADR contract.
        
        Args:
            base_document: Base document dictionary
            entities: Extracted entities
            source_metadata: Optional source metadata
            quality_score: Optional quality score
            embedding_model: Optional embedding model name
            
        Returns:
            Enhanced document with nested entities and flattened arrays
        """
        # Get passage ID from base document
        passage_id = base_document.get("passage_id", "unknown")
        
        # Create entity enrichment
        enrichment = self.create_entity_enrichment(passage_id, entities)
        
        # Create source and meta objects
        source = self.create_document_source(source_metadata)
        meta = self.create_document_meta(quality_score, embedding_model)
        
        # Enhance document with entity data
        enhanced_doc = base_document.copy()
        
        # Add nested entities (full entity objects)
        enhanced_doc["entities"] = [self._entity_to_dict(entity) for entity in entities]
        
        # Add flattened arrays for fast filtering/boosting
        enhanced_doc["entity_ids"] = enrichment.entity_ids
        enhanced_doc["entity_types"] = enrichment.entity_types
        
        # Add source metadata
        enhanced_doc["source"] = {
            "title": source.title,
            "journal": source.journal,
            "year": source.year,
            "doi": source.doi,
            "license": source.license
        }
        
        # Add meta information
        enhanced_doc["meta"] = {
            "quality_score": meta.quality_score,
            "embedding_model": meta.embedding_model,
            "schema_version": meta.schema_version,
            "indexed_at": meta.indexed_at.isoformat() if meta.indexed_at else None
        }
        
        # Add entity statistics
        enhanced_doc["entity_stats"] = enrichment.extraction_stats
        
        logger.debug(f"Enhanced document {passage_id} with {len(entities)} entities")
        
        return enhanced_doc
    
    def _entity_to_dict(self, entity: Entity) -> Dict[str, Any]:
        """Convert Entity object to dictionary for OpenSearch storage.
        
        Args:
            entity: Entity object
            
        Returns:
            Entity as dictionary
        """
        return {
            "entity_id": entity.entity_id,
            "type": entity.type.value,
            "surface": entity.surface,
            "norm": entity.norm,
            "registry": entity.registry_source,
            "confidence": entity.final_conf,
            "char_start": entity.char_start,
            "char_end": entity.char_end,
            "ner_confidence": entity.ner_conf,
            "norm_confidence": entity.norm_conf
        }
    
    def validate_entity_document(self, document: Dict[str, Any]) -> bool:
        """Validate that document follows ADR entity contract.
        
        Args:
            document: Document to validate
            
        Returns:
            True if document is valid
        """
        required_fields = ["entities", "entity_ids", "entity_types", "source", "meta"]
        
        for field in required_fields:
            if field not in document:
                logger.error(f"Missing required field: {field}")
                return False
        
        # Validate entity arrays consistency
        if len(document["entity_ids"]) != len(document["entity_types"]):
            logger.error("entity_ids and entity_types arrays have different lengths")
            return False
        
        # Validate nested entities structure
        for entity in document["entities"]:
            if not isinstance(entity, dict):
                logger.error("Invalid entity structure in nested entities")
                return False
            
            required_entity_fields = ["entity_id", "type", "surface", "confidence"]
            for field in required_entity_fields:
                if field not in entity:
                    logger.error(f"Missing entity field: {field}")
                    return False
        
        return True
    
    def get_entity_statistics(self, enrichments: List[EntityEnrichment]) -> Dict[str, Any]:
        """Get aggregated statistics across multiple entity enrichments.
        
        Args:
            enrichments: List of entity enrichments
            
        Returns:
            Aggregated statistics dictionary
        """
        if not enrichments:
            return {"total_passages": 0, "total_entities": 0}
        
        total_entities = sum(len(e.entities) for e in enrichments)
        all_entity_ids = set()
        all_entity_types = []
        
        for enrichment in enrichments:
            all_entity_ids.update(enrichment.entity_ids)
            all_entity_types.extend(enrichment.entity_types)
        
        type_distribution = dict(Counter(all_entity_types))
        
        return {
            "total_passages": len(enrichments),
            "total_entities": total_entities,
            "unique_entity_ids": len(all_entity_ids),
            "entity_types_distribution": type_distribution,
            "avg_entities_per_passage": total_entities / len(enrichments) if enrichments else 0
        }