"""Evidence extraction stage for Bio Research Assistant pipeline.

This module handles extraction of evidence spans and biomedical entities from ranked passages.
"""

from typing import List, Tuple, Dict, Set
import re

from bra.models import Passage, EvidenceSpan, Entity, EntityType
from bra.config import settings


class ExtractorV0:
    """Evidence extractor v0: Extract first sentence as evidence span, no entity extraction."""
    
    def __init__(self):
        """Initialize the extractor with configuration."""
        self.version = settings.extractor_version
    
    async def extract_evidence(self, passages: List[Passage]) -> Tuple[List[EvidenceSpan], List[Entity]]:
        """Extract evidence spans and entities from ranked passages.
        
        Args:
            passages: Top-ranked passages to process
            
        Returns:
            Tuple[List[EvidenceSpan], List[Entity]]: Evidence spans and extracted entities
            
        Raises:
            Exception: If extraction fails
        """
        evidence_spans = []
        entities = []  # Empty for I1
        
        for passage in passages:
            # For I1: Extract first sentence as evidence span
            sentences = self._segment_sentences(passage.text)
            
            if sentences:
                # Take first sentence
                sentence_text, start_offset, end_offset = sentences[0]
                
                # Create evidence span
                span_id = self._generate_span_id(passage.passage_id, start_offset, end_offset)
                evidence_span = EvidenceSpan(
                    span_id=span_id,
                    passage_id=passage.passage_id,
                    char_start=start_offset,
                    char_end=end_offset,
                    quote=sentence_text.strip(),
                    entities=[]  # No entity extraction in I1
                )
                evidence_spans.append(evidence_span)
        
        return evidence_spans, entities
    
    def _segment_sentences(self, text: str) -> List[Tuple[str, int, int]]:
        """Segment text into sentences with character offsets.
        
        Args:
            text: Text to segment
            
        Returns:
            List[Tuple[str, int, int]]: Sentences with (text, start_offset, end_offset)
        """
        # Simple sentence segmentation for I1
        import re
        
        # Simple sentence boundaries (improved for biomedical text)
        sentence_pattern = r'(?<=[.!?])\s+(?=[A-Z])'
        
        sentences = []
        parts = re.split(sentence_pattern, text)
        
        start_pos = 0
        for part in parts:
            if part.strip():
                end_pos = start_pos + len(part)
                sentences.append((part, start_pos, end_pos))
                start_pos = end_pos + 1  # Account for space
        
        # If no sentence boundaries found, treat whole text as one sentence
        if not sentences and text.strip():
            sentences = [(text, 0, len(text))]
        
        return sentences
    
    def _select_predicate_sentences(self, sentences: List[Tuple[str, int, int]], 
                                   query_terms: List[str]) -> List[Tuple[str, int, int]]:
        """Select sentences containing query predicate terms.
        
        Args:
            sentences: All sentences with offsets
            query_terms: Terms from the original query
            
        Returns:
            List[Tuple[str, int, int]]: Sentences containing query terms
        """
        # TODO: Implement predicate sentence selection
        # - Check for overlap between sentence tokens and query terms
        # - Use fuzzy matching for biomedical terminology
        # - Prioritize sentences with entity mentions (when available)
        # - Return qualifying sentences
        raise NotImplementedError("TODO: Implement predicate sentence selection")
    
    def _create_evidence_spans(self, passage: Passage, 
                              selected_sentences: List[Tuple[str, int, int]]) -> List[EvidenceSpan]:
        """Create EvidenceSpan objects from selected sentences.
        
        Args:
            passage: Source passage
            selected_sentences: Sentences with offsets
            
        Returns:
            List[EvidenceSpan]: Evidence spans with proper IDs and metadata
        """
        # TODO: Implement evidence span creation
        # - Generate span_id in format: passage_id#c=start-end
        # - Set char_start and char_end relative to passage
        # - Copy sentence text as quote
        # - Link to any entities found (empty in I1)
        raise NotImplementedError("TODO: Implement evidence span creation")
    
    def _extract_biomedical_entities(self, text: str) -> List[Entity]:
        """Extract biomedical entities using NER models.
        
        Args:
            text: Text to process for entity extraction
            
        Returns:
            List[Entity]: Extracted and normalized biomedical entities
        """
        # TODO: Implement biomedical NER
        # - Use SciSpaCy for gene/drug/pathway extraction
        # - Apply normalization to HGNC/ChEMBL/Reactome
        # - Handle ambiguous entities (keep surface form)
        # - Create Entity objects with proper IDs
        raise NotImplementedError("TODO: Implement biomedical NER extraction")
    
    def _normalize_entity(self, surface_form: str, entity_type: EntityType) -> Tuple[str, str]:
        """Normalize an entity to standard identifiers.
        
        Args:
            surface_form: Text mention of the entity
            entity_type: Type of entity (Gene/Drug/Pathway)
            
        Returns:
            Tuple[str, str]: (normalized_id, registry_source) or ("", "") if ambiguous
        """
        # TODO: Implement entity normalization
        # - Match against appropriate registry (HGNC for genes, etc.)
        # - Handle ambiguous cases by returning empty normalization
        # - Return stable identifiers when unambiguous
        raise NotImplementedError("TODO: Implement entity normalization")
    
    def _generate_span_id(self, passage_id: str, start: int, end: int) -> str:
        """Generate a unique evidence span identifier.
        
        Args:
            passage_id: Source passage ID
            start: Character start offset within passage
            end: Character end offset within passage
            
        Returns:
            str: Unique span ID in format: passage_id#c=start-end
        """
        return f"{passage_id}#c={start}-{end}"
    
    def _generate_entity_id(self, surface_form: str, entity_type: EntityType) -> str:
        """Generate a stable entity identifier.
        
        Args:
            surface_form: Text mention of the entity
            entity_type: Type of entity
            
        Returns:
            str: Stable entity ID (registry ID or hash of surface form)
        """
        import hashlib
        
        # For I1: Simple hash-based ID generation
        content = f"{surface_form.lower()}#{entity_type.value}"
        hash_value = hashlib.md5(content.encode()).hexdigest()[:12]
        return f"{entity_type.value.lower()}_{hash_value}"