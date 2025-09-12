"""Entity normalization for Bio Research Assistant ingestion pipeline.

This module handles entity normalization by routing entities to appropriate
registries and combining confidence scores.
"""

from typing import List, Optional
from bra.models import Entity, EntityType
from bra.ner import NERResult, NERSpan
from bra.registries import HGNCRegistry


class EntityNormalizer:
    """Entity normalizer that routes entities to appropriate registries."""
    
    def __init__(self):
        """Initialize normalizer with registry instances."""
        self.hgnc_registry = HGNCRegistry()
    
    async def normalize_ner_result(self, ner_result: NERResult, passage_id: str) -> List[Entity]:
        """Normalize NER spans to Entity objects with canonical IDs.
        
        Args:
            ner_result: Raw NER extraction results
            passage_id: Source passage identifier
            
        Returns:
            List of normalized Entity objects with confidence scores
            
        Note:
            Iteration 1 focuses on gene entities only with basic confidence scoring.
        """
        entities = []
        
        for span in ner_result.spans:
            entity = await self._normalize_span(span)
            if entity is not None:
                # Set passage ID and model info
                entity.evidence_passages = [passage_id]
                entity.model_info = ner_result.model
                entities.append(entity)
        
        return entities
    
    async def _normalize_span(self, span: NERSpan) -> Optional[Entity]:
        """Normalize a single NER span to an Entity object.
        
        Args:
            span: NER span to normalize
            
        Returns:
            Entity object if normalization successful, None otherwise
        """
        # Map NER label to EntityType
        entity_type = self._map_ner_label_to_entity_type(span.label)
        if entity_type is None:
            return None  # Unsupported entity type
        
        # Try to normalize entity
        registry_match = None
        if entity_type == EntityType.GENE:
            registry_match = await self.hgnc_registry.lookup_entity(span.text, entity_type)
        
        # Create Entity object
        if registry_match:
            # Successful normalization
            final_conf = self._calculate_final_confidence(span.score, registry_match.confidence)
            
            return Entity(
                entity_id=registry_match.entity_id,
                type=entity_type,
                surface=span.text,
                norm=registry_match.normalized_name,
                registry_source=self.hgnc_registry.registry_name,
                evidence_passages=[],  # Will be set by caller
                char_start=span.start,
                char_end=span.end,
                final_conf=final_conf,
                ner_conf=span.score,
                norm_conf=registry_match.confidence,
                is_ambiguous=registry_match.is_ambiguous,
                model_info={},  # Will be set by caller
                ingestion_run_id=None
            )
        else:
            # Failed normalization - check if confidence is high enough for surface-only
            if span.score >= 0.5:
                return Entity(
                    entity_id="",  # Empty for unresolved
                    type=entity_type,
                    surface=span.text,
                    norm=None,
                    registry_source=None,
                    evidence_passages=[],
                    char_start=span.start,
                    char_end=span.end,
                    final_conf=span.score * 0.7,  # No normalization confidence
                    ner_conf=span.score,
                    norm_conf=0.0,
                    is_ambiguous=True,
                    model_info={},
                    ingestion_run_id=None
                )
            else:
                # Below threshold, reject
                return None
    
    def _map_ner_label_to_entity_type(self, ner_label: str) -> Optional[EntityType]:
        """Map BioBERT NER label to internal EntityType.
        
        Args:
            ner_label: Label from BioBERT model (e.g., "GENE", "DNA", "RNA")
            
        Returns:
            Corresponding EntityType or None if not supported
        """
        # Map BioBERT JNLPBA labels to internal types
        label_mapping = {
            "GENE": EntityType.GENE,
            "Gene": EntityType.GENE,
            "DNA": EntityType.GENE,  # Treat DNA as gene for iteration 1
            "RNA": EntityType.GENE,  # Treat RNA as gene for iteration 1
            "Protein": EntityType.GENE,  # Treat protein as gene for iteration 1
        }
        
        return label_mapping.get(ner_label)
    
    def _calculate_final_confidence(self, ner_conf: float, norm_conf: float) -> float:
        """Calculate combined confidence score.
        
        Args:
            ner_conf: NER model confidence
            norm_conf: Normalization confidence
            
        Returns:
            Combined confidence score using ADR formula: 0.7*ner + 0.3*norm
        """
        # ADR formula: final_conf = 0.7*ner_conf + 0.3*norm_conf
        return 0.7 * ner_conf + 0.3 * norm_conf