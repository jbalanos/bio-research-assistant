"""Claim synthesis stage for Bio Research Assistant pipeline.

This module generates grounded claims with inline citations from evidence spans.
"""

from typing import List, Dict, Any
import uuid

from bra.models import QueryPlan, Entity, EvidenceSpan, Claim, Citation, SupportStrength
from bra.config import settings


class SynthesizerV0:
    """Claim synthesizer v0: Generate single claim with hardcoded citation token."""
    
    def __init__(self):
        """Initialize the synthesizer with configuration."""
        self.version = settings.synthesizer_version
    
    async def synthesize_claims(self, query_plan: QueryPlan, entities: List[Entity], 
                              evidence_spans: List[EvidenceSpan]) -> List[Claim]:
        """Generate grounded claims with inline citations from evidence.
        
        Args:
            query_plan: Original query plan for context
            entities: Extracted biomedical entities
            evidence_spans: Evidence spans supporting claims
            
        Returns:
            List[Claim]: Generated claims with citation tokens and confidence scores
            
        Raises:
            Exception: If claim synthesis fails
        """
        claims = []
        
        if not evidence_spans:
            return claims
        
        # For I1: Generate one claim from the first evidence span
        first_span = evidence_spans[0]
        
        # Find the document ID for the evidence span
        doc_id = first_span.passage_id.split('#')[0]  # Extract doc_id from passage_id
        
        # Generate templated claim with citation token
        claim_text = self._generate_templated_claim(first_span, entities)
        
        # Create citation
        citation = Citation(
            doc_id=doc_id,
            evidence_spans=[first_span.span_id]
        )
        
        # Determine support strength and confidence
        support_strength = self._determine_support_strength([first_span], entities)
        confidence = self._calculate_confidence(claim_text, [first_span], support_strength)
        
        # Create claim
        claim = Claim(
            claim_id=self._generate_claim_id(),
            text=claim_text,
            citations=[citation],
            support_strength=support_strength,
            confidence=confidence,
            critic_flags=[]
        )
        
        claims.append(claim)
        return claims
    
    def _generate_templated_claim(self, evidence_span: EvidenceSpan, entities: List[Entity]) -> str:
        """Generate a single claim using templates and evidence.
        
        Args:
            evidence_span: Primary evidence span for the claim
            entities: Relevant entities to incorporate
            
        Returns:
            str: Claim text with inline citation tokens
        """
        # Generate simple templated claim for I1
        doc_id = evidence_span.passage_id.split('#')[0]
        citation_token = f"[[doc:{doc_id}|span:{evidence_span.span_id}]]"
        
        # Simple template: citation + "reports that" + evidence quote
        claim_text = f"{citation_token} reports that {evidence_span.quote.lower()}"
        
        # Clean up the claim text
        if not claim_text.endswith('.'):
            claim_text += '.'
        
        return claim_text
    
    def _determine_support_strength(self, evidence_spans: List[EvidenceSpan], 
                                   entities: List[Entity]) -> SupportStrength:
        """Determine support strength based on evidence quality and quantity.
        
        Args:
            evidence_spans: Supporting evidence spans
            entities: Related entities
            
        Returns:
            SupportStrength: Strength rating (Strong/Moderate/Preliminary)
        """
        # Simple heuristic for I1
        if len(evidence_spans) >= 3:
            return SupportStrength.STRONG
        elif len(evidence_spans) >= 2:
            return SupportStrength.MODERATE
        else:
            return SupportStrength.PRELIMINARY
    
    def _calculate_confidence(self, claim_text: str, evidence_spans: List[EvidenceSpan], 
                            support_strength: SupportStrength) -> float:
        """Calculate confidence score for a claim based on evidence.
        
        Args:
            claim_text: Generated claim text
            evidence_spans: Supporting evidence
            support_strength: Determined support strength
            
        Returns:
            float: Confidence score between 0 and 1
        """
        # Simple confidence scoring for I1
        base_scores = {
            SupportStrength.STRONG: 0.9,
            SupportStrength.MODERATE: 0.7,
            SupportStrength.PRELIMINARY: 0.5
        }
        
        base_score = base_scores.get(support_strength, 0.5)
        
        # Small adjustment based on evidence span length (longer = more confident)
        if evidence_spans and len(evidence_spans[0].quote) > 100:
            base_score += 0.1
        
        return min(1.0, max(0.0, base_score))
    
    def _create_citations(self, evidence_spans: List[EvidenceSpan]) -> List[Citation]:
        """Create citation objects linking claims to evidence.
        
        Args:
            evidence_spans: Evidence spans supporting the claim
            
        Returns:
            List[Citation]: Citation objects with doc_id and evidence_spans
        """
        # TODO: Implement citation creation
        # - Group evidence spans by document
        # - Create Citation objects with doc_id and span lists
        # - Ensure every claim has at least one citation
        raise NotImplementedError("TODO: Implement citation creation")
    
    def _generate_claim_id(self) -> str:
        """Generate a unique claim identifier.
        
        Returns:
            str: Unique claim ID
        """
        # TODO: Implement claim ID generation
        # - Use UUID or deterministic hash
        # - Ensure uniqueness within run
        return f"claim_{uuid.uuid4().hex[:12]}"
    
    def _insert_citation_tokens(self, base_text: str, evidence_spans: List[EvidenceSpan]) -> str:
        """Insert inline citation tokens into claim text.
        
        Args:
            base_text: Base claim text without citations
            evidence_spans: Evidence spans to cite
            
        Returns:
            str: Claim text with inline citation tokens
        """
        # TODO: Implement citation token insertion
        # - Format: [[doc:doc_id|span:span_id]]
        # - Insert at appropriate positions in claim text
        # - Ensure tokens resolve to valid evidence spans
        # - Maintain readability
        raise NotImplementedError("TODO: Implement citation token insertion")
    
    def _extract_entities_from_spans(self, evidence_spans: List[EvidenceSpan], 
                                    all_entities: List[Entity]) -> List[Entity]:
        """Extract entities relevant to given evidence spans.
        
        Args:
            evidence_spans: Evidence spans to analyze
            all_entities: All extracted entities
            
        Returns:
            List[Entity]: Entities mentioned in the evidence spans
        """
        # TODO: Implement entity filtering
        # - Match entities to evidence spans by ID references
        # - Return entities that appear in the given spans
        # - Used for incorporating entity information into claims
        raise NotImplementedError("TODO: Implement entity filtering for spans")