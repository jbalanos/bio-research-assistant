"""Claim validation stage for Bio Research Assistant pipeline.

This module validates claims for grounding, coverage, and quality before final reporting.
"""

from typing import List, Tuple, Dict, Set
import re

from bra.models import Claim, EvidenceSpan, Passage
from bra.config import settings


class CriticV0:
    """Claim critic v0: Basic validation that claims contain citation tokens."""
    
    def __init__(self):
        """Initialize the critic with configuration."""
        self.version = settings.critic_version
        self.citation_token_pattern = re.compile(r'\[\[doc:([^|]+)\|span:([^\]]+)\]\]')
    
    async def validate_claims(self, claims: List[Claim], evidence_spans: List[EvidenceSpan], 
                            passages: List[Passage]) -> List[Claim]:
        """Validate claims for grounding and quality.
        
        Args:
            claims: Generated claims to validate
            evidence_spans: Available evidence spans
            passages: Source passages for context
            
        Returns:
            List[Claim]: Validated claims with updated confidence and flags
            
        Raises:
            Exception: If validation fails critically
        """
        validated_claims = []
        
        for claim in claims:
            # Validate citation coverage
            is_valid, validation_flags = self._validate_citation_coverage(claim, evidence_spans)
            
            if is_valid:
                # Adjust confidence based on validation results
                adjusted_confidence = self._calculate_adjusted_confidence(claim, validation_flags)
                
                # Update claim with validation results
                claim.confidence = adjusted_confidence
                claim.critic_flags.extend(validation_flags)
            else:
                # Mark claim as invalid
                claim.confidence = 0.0
                claim.critic_flags.extend(validation_flags)
                claim.critic_flags.append("INVALID_CITATIONS")
            
            validated_claims.append(claim)
        
        return validated_claims
    
    def _validate_citation_coverage(self, claim: Claim, evidence_spans: List[EvidenceSpan]) -> Tuple[bool, List[str]]:
        """Validate that 100% of claim sentences contain valid citations.
        
        Args:
            claim: Claim to validate
            evidence_spans: Available evidence spans for resolution
            
        Returns:
            Tuple[bool, List[str]]: (is_valid, list_of_flags)
        """
        flags = []
        
        # Extract citation tokens from claim text
        citation_tokens = self._extract_citation_tokens(claim.text)
        
        if not citation_tokens:
            flags.append("NO_CITATION_TOKENS")
            return False, flags
        
        # Verify each citation token resolves to stored evidence span
        for doc_id, span_id in citation_tokens:
            if not self._resolve_citation_token(doc_id, span_id, evidence_spans):
                flags.append(f"UNRESOLVED_CITATION_{span_id}")
                return False, flags
        
        # For I1: Basic check passed
        return True, flags
    
    def _validate_predicate_overlap(self, claim: Claim, evidence_spans: List[EvidenceSpan]) -> Tuple[bool, List[str]]:
        """Validate lexical overlap between claims and cited evidence.
        
        Args:
            claim: Claim to validate
            evidence_spans: Evidence spans cited by the claim
            
        Returns:
            Tuple[bool, List[str]]: (is_valid, list_of_flags)
        """
        # TODO: Implement predicate overlap validation
        # - Extract predicate terms from claim text
        # - Find cited evidence spans for the claim
        # - Calculate lexical overlap between claim and evidence
        # - Check overlap exceeds minimum threshold
        raise NotImplementedError("TODO: Implement predicate overlap validation")
    
    def _validate_section_quality(self, claim: Claim, evidence_spans: List[EvidenceSpan], 
                                 passages: List[Passage]) -> Tuple[bool, List[str]]:
        """Validate evidence quality based on document sections.
        
        Args:
            claim: Claim to validate
            evidence_spans: Evidence spans cited by the claim
            passages: Source passages for section context
            
        Returns:
            Tuple[bool, List[str]]: (is_valid, list_of_flags)
        """
        # TODO: Implement section quality validation
        # - Find source passages for cited evidence spans
        # - Check section types (Abstract vs Results vs Discussion)
        # - Warn if claim only cites Abstract spans
        # - Flag low-quality section combinations
        raise NotImplementedError("TODO: Implement section quality validation")
    
    def _detect_preprints(self, claim: Claim, passages: List[Passage]) -> List[str]:
        """Detect and flag preprint sources in claims.
        
        Args:
            claim: Claim to analyze
            passages: Source passages for preprint detection
            
        Returns:
            List[str]: Flags for preprint usage
        """
        # TODO: Implement preprint detection
        # - Check source documents for preprint indicators
        # - Look for preprint server URLs, lack of peer review markers
        # - Return appropriate warning flags
        raise NotImplementedError("TODO: Implement preprint detection")
    
    def _calculate_adjusted_confidence(self, claim: Claim, validation_flags: List[str]) -> float:
        """Adjust claim confidence based on validation results.
        
        Args:
            claim: Claim with original confidence score
            validation_flags: Flags from validation checks
            
        Returns:
            float: Adjusted confidence score
        """
        # Start with original confidence
        adjusted = claim.confidence
        
        # Apply penalties for validation flags
        for flag in validation_flags:
            if "ABSTRACT_ONLY" in flag:
                adjusted -= 0.1
            elif "PREPRINT" in flag:
                adjusted -= 0.15
            elif "UNRESOLVED" in flag:
                adjusted -= 0.5
        
        # Ensure score stays within bounds
        return max(0.0, min(1.0, adjusted))
    
    def _extract_citation_tokens(self, claim_text: str) -> List[Tuple[str, str]]:
        """Extract citation tokens from claim text.
        
        Args:
            claim_text: Claim text potentially containing citation tokens
            
        Returns:
            List[Tuple[str, str]]: List of (doc_id, span_id) pairs
        """
        # TODO: Implement citation token extraction
        # - Use regex pattern to find [[doc:...|span:...]] tokens
        # - Extract doc_id and span_id components
        # - Return structured token data
        matches = self.citation_token_pattern.findall(claim_text)
        return matches
    
    def _resolve_citation_token(self, doc_id: str, span_id: str, 
                               evidence_spans: List[EvidenceSpan]) -> bool:
        """Check if a citation token resolves to a stored evidence span.
        
        Args:
            doc_id: Document ID from citation token
            span_id: Span ID from citation token
            evidence_spans: Available evidence spans
            
        Returns:
            bool: True if token resolves to valid evidence span
        """
        # Search for matching evidence span
        for span in evidence_spans:
            if span.span_id == span_id:
                # Verify document ID consistency
                span_doc_id = span.passage_id.split('#')[0]
                return span_doc_id == doc_id
        
        return False
    
    def _calculate_lexical_overlap(self, text1: str, text2: str) -> float:
        """Calculate lexical overlap between two text strings.
        
        Args:
            text1: First text (e.g., claim text)
            text2: Second text (e.g., evidence quote)
            
        Returns:
            float: Overlap score between 0 and 1
        """
        # TODO: Implement lexical overlap calculation
        # - Tokenize both texts
        # - Calculate intersection over union or similar metric
        # - Return overlap score for validation threshold
        raise NotImplementedError("TODO: Implement lexical overlap calculation")