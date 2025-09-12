"""Biomedical entity enrichment for Bio Research Assistant ingestion pipeline.

This module handles entity extraction and normalization using biomedical NLP models.
Shared with query pipeline for consistent entity processing.
"""

from typing import List, Dict, Any, Optional, Tuple
import re

from bra.models import Passage, Entity, EntityType
from bra.ner import BioBERTNEREngine
from .normalizer import EntityNormalizer


class BiomedicalEnricher:
    """Biomedical entity extraction and normalization using NLP models."""
    
    def __init__(self):
        """Initialize enricher with NER engine and normalizer.
        
        Note: Enabled for iteration 1 with BioBERT NER and basic gene normalization.
        """
        self.version = "1.0.0"
        self.enabled = True  # Enabled for iteration 1
        
        # Initialize NER engine and normalizer
        self.ner_engine = BioBERTNEREngine()
        self.normalizer = EntityNormalizer()
        
        # Entity type mappings
        self.entity_patterns = {
            EntityType.GENE: [
                r'\b[A-Z][A-Z0-9]{2,}\b',  # Gene names (e.g., BRCA1, TP53)
                r'\bp53\b', r'\bBRCA[12]\b'  # Specific important genes
            ],
            EntityType.DRUG: [
                r'\b\w+mab\b',  # Monoclonal antibodies
                r'\btamoxifen\b', r'\bcisplatin\b', r'\bpaclitaxel\b'  # Common drugs
            ],
            EntityType.PATHWAY: [
                r'\bDNA repair\b', r'\bhomologous recombination\b',
                r'\bp53 pathway\b', r'\bcell cycle\b'
            ]
        }
    
    async def extract_entities(self, passages: List[Passage]) -> Tuple[List[Passage], List[Entity]]:
        """Extract biomedical entities from passages using BioBERT NER.
        
        Args:
            passages: List of passages to process
            
        Returns:
            Tuple of (unchanged passages, extracted entities)
            
        Note:
            Iteration 1: Uses BioBERT NER + HGNC normalization for gene entities.
        """
        if not self.enabled:
            return passages, []
        
        all_entities = []
        
        # Process each passage through NER → normalization pipeline
        for passage in passages:
            # Step 1: Extract NER spans using BioBERT
            ner_result = await self.ner_engine.extract_entities_from_passage(passage)
            
            # Step 2: Normalize spans to Entity objects
            entities = await self.normalizer.normalize_ner_result(ner_result, passage.passage_id)
            
            all_entities.extend(entities)
        
        return passages, all_entities
    
    async def _extract_passage_entities(self, passage: Passage) -> List[Entity]:
        """Extract entities from a single passage using pattern matching.
        
        Args:
            passage: Passage to process
            
        Returns:
            List of entities found
            
        Note:
            This is a basic pattern-based implementation for demo purposes.
            TODO: Replace with SciSpaCy NER models.
        """
        entities = []
        text = passage.text
        
        for entity_type, patterns in self.entity_patterns.items():
            for pattern in patterns:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    surface_form = match.group()
                    normalized = self._normalize_entity(surface_form, entity_type)
                    
                    entity_id = self._generate_entity_id(normalized, entity_type)
                    entities.append(Entity(
                        entity_id=entity_id,
                        type=entity_type,
                        surface=surface_form,
                        norm=normalized,
                        registry_source=self._get_registry_source(entity_type),
                        evidence_passages=[passage.passage_id]
                    ))
        
        return entities
    
    def _normalize_entity(self, surface_form: str, entity_type: EntityType) -> str:
        """Normalize entity surface form.
        
        Args:
            surface_form: Raw entity mention
            entity_type: Type of entity
            
        Returns:
            Normalized entity name
        """
        # Basic normalization - uppercase for genes
        if entity_type == EntityType.GENE:
            return surface_form.upper()
        
        # Title case for drugs and pathways
        return surface_form.title()
    
    def _generate_entity_id(self, normalized_form: str, entity_type: EntityType) -> str:
        """Generate stable entity ID.
        
        Args:
            normalized_form: Normalized entity name
            entity_type: Entity type
            
        Returns:
            Stable entity identifier
        """
        # Simple hash-based ID for demo
        # TODO: Map to actual registry IDs (HGNC, ChEMBL, etc.)
        type_prefix = {
            EntityType.GENE: "gene",
            EntityType.DRUG: "drug", 
            EntityType.PATHWAY: "pathway"
        }[entity_type]
        
        entity_hash = hash(normalized_form) % 10000
        return f"{type_prefix}:{entity_hash:04d}"
    
    def _get_registry_source(self, entity_type: EntityType) -> Optional[str]:
        """Get appropriate registry source for entity type.
        
        Args:
            entity_type: Type of entity
            
        Returns:
            Registry source name or None
        """
        registry_map = {
            EntityType.GENE: "HGNC",
            EntityType.DRUG: "ChEMBL",
            EntityType.PATHWAY: "Reactome"
        }
        return registry_map.get(entity_type)
    
    def _deduplicate_entities(self, entities: List[Entity]) -> List[Entity]:
        """Remove duplicate entities.
        
        Args:
            entities: List of entities with possible duplicates
            
        Returns:
            Deduplicated entity list
        """
        seen = {}
        unique_entities = []
        
        for entity in entities:
            key = (entity.entity_id, entity.type)
            if key not in seen:
                seen[key] = entity
                unique_entities.append(entity)
            else:
                # Merge evidence passages
                existing = seen[key]
                existing.evidence_passages.extend(entity.evidence_passages)
                existing.evidence_passages = list(set(existing.evidence_passages))
        
        return unique_entities
    
    async def normalize_to_registry(self, entities: List[Entity]) -> List[Entity]:
        """Normalize entities to canonical registry IDs.
        
        Args:
            entities: Entities to normalize
            
        Returns:
            Entities with canonical IDs
            
        Note:
            TODO: Implement actual registry lookup (HGNC, ChEMBL, UMLS, etc.)
        """
        # Placeholder for registry normalization
        return entities