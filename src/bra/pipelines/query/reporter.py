"""Report generation stage for Bio Research Assistant pipeline.

This module generates final JSON reports and markdown outputs from validated claims.
"""

from typing import List, Dict, Any
import json
from datetime import datetime

from bra.models import QueryPlan, Claim, EvidenceSpan, Entity, Report, EvidenceTableEntry, RunManifest
from bra.config import settings


class ReporterV0:
    """Report generator v0: Output minimal JSON with summary, claims, evidence_table."""
    
    def __init__(self):
        """Initialize the reporter with configuration."""
        self.version = settings.version if hasattr(settings, 'version') else "0.1.0"
    
    async def generate_report(self, query_plan: QueryPlan, claims: List[Claim], 
                            evidence_spans: List[EvidenceSpan], entities: List[Entity],
                            manifest: RunManifest) -> Report:
        """Generate complete research report from validated claims and evidence.
        
        Args:
            query_plan: Original query plan
            claims: Validated claims with citations
            evidence_spans: Supporting evidence spans
            entities: Extracted biomedical entities
            manifest: Execution manifest for the run
            
        Returns:
            Report: Complete report with summary, claims, and evidence table
            
        Raises:
            Exception: If report generation fails
        """
        # Generate summary bullets
        summary = self._generate_summary_bullets(claims)
        
        # Build evidence table
        evidence_table = self._build_evidence_table(claims, evidence_spans)
        
        # Generate processing notes
        notes = self._generate_processing_notes(evidence_spans, entities)
        
        # Create and return report
        report = Report(
            summary=summary,
            claims=claims,
            evidence_table=evidence_table,
            entities=entities,
            notes=notes
        )
        
        return report
    
    def _generate_summary_bullets(self, claims: List[Claim]) -> List[str]:
        """Generate summary bullets from claim texts.
        
        Args:
            claims: Validated claims to summarize
            
        Returns:
            List[str]: Summary bullet points with inline citation tokens
        """
        # Extract claim sentences for summary
        summary_bullets = []
        
        # Sort claims by confidence (highest first)
        sorted_claims = sorted(claims, key=lambda c: c.confidence, reverse=True)
        
        # Take top claims for summary (limit to 5 for I1)
        for claim in sorted_claims[:5]:
            summary_bullets.append(claim.text)
        
        return summary_bullets
    
    def _build_evidence_table(self, claims: List[Claim], 
                             evidence_spans: List[EvidenceSpan]) -> List[EvidenceTableEntry]:
        """Build evidence table linking claims to supporting quotes.
        
        Args:
            claims: Claims with citation information
            evidence_spans: Evidence spans with quotes and metadata
            
        Returns:
            List[EvidenceTableEntry]: Table entries linking claims to evidence
        """
        evidence_table = []
        
        for claim in claims:
            for citation in claim.citations:
                for span_id in citation.evidence_spans:
                    # Find the evidence span
                    evidence_span = self._resolve_evidence_span(span_id, evidence_spans)
                    if evidence_span:
                        # Extract passage info for section
                        section = evidence_span.passage_id.split('#')[1] if '#' in evidence_span.passage_id else "Unknown"
                        
                        entry = EvidenceTableEntry(
                            claim_id=claim.claim_id,
                            quote=evidence_span.quote,
                            doc_id=citation.doc_id,
                            section=section,
                            passage_id=evidence_span.passage_id
                        )
                        evidence_table.append(entry)
        
        return evidence_table
    
    def _generate_processing_notes(self, evidence_spans: List[EvidenceSpan], 
                                  entities: List[Entity]) -> List[str]:
        """Generate processing notes about data sources and limitations.
        
        Args:
            evidence_spans: Evidence spans used in report
            entities: Entities extracted during processing
            
        Returns:
            List[str]: Notes about processing limitations and data sources
        """
        notes = []
        
        # Check if only abstract sources were used
        has_full_text = any('FullText' in span.passage_id for span in evidence_spans)
        if not has_full_text:
            notes.append("Abstract-only sources used where full text unavailable.")
        
        # Note entity extraction status
        if not entities:
            notes.append("No biomedical entities extracted (entity extraction disabled in I1).")
        
        # Add general processing note
        notes.append("This report was generated using Bio Research Assistant PoC I1.")
        
        return notes
    
    async def generate_markdown_report(self, report: Report, manifest: RunManifest) -> str:
        """Generate markdown/HTML rendering with numeric footnotes.
        
        Args:
            report: JSON report to render
            manifest: Run manifest for metadata
            
        Returns:
            str: Markdown-formatted report with footnotes
        """
        # TODO: Implement markdown generation
        # - Convert inline citation tokens to numeric footnotes
        # - Format claims and evidence nicely
        # - Add run metadata and timestamps
        # - Return markdown string for rendering
        raise NotImplementedError("TODO: Implement markdown report generation")
    
    def _convert_citations_to_footnotes(self, text: str, evidence_table: List[EvidenceTableEntry]) -> str:
        """Convert inline citation tokens to numeric footnotes.
        
        Args:
            text: Text with inline citation tokens
            evidence_table: Evidence table for footnote lookup
            
        Returns:
            str: Text with numeric footnotes instead of citation tokens
        """
        # TODO: Implement citation to footnote conversion
        # - Find citation tokens in text: [[doc:...|span:...]]
        # - Replace with numbered footnotes: [1], [2], etc.
        # - Build footnote reference table
        # - Return converted text
        raise NotImplementedError("TODO: Implement citation to footnote conversion")
    
    def _format_evidence_as_footnotes(self, evidence_table: List[EvidenceTableEntry]) -> List[str]:
        """Format evidence table entries as numbered footnotes.
        
        Args:
            evidence_table: Evidence entries to format
            
        Returns:
            List[str]: Formatted footnote text
        """
        # TODO: Implement footnote formatting
        # - Format each evidence entry as: [N] Quote - Journal, Year
        # - Include document metadata (authors, journal, etc.)
        # - Return list of formatted footnote strings
        raise NotImplementedError("TODO: Implement footnote formatting")
    
    def _generate_run_metadata_section(self, manifest: RunManifest) -> str:
        """Generate metadata section with run information.
        
        Args:
            manifest: Run manifest with execution details
            
        Returns:
            str: Formatted metadata section for markdown report
        """
        # TODO: Implement metadata section generation
        # - Include run_id, timestamp, component versions
        # - Add performance metrics (latency, cache hits)
        # - Format as markdown section
        # - Return formatted metadata string
        raise NotImplementedError("TODO: Implement metadata section generation")
    
    def _resolve_evidence_span(self, span_id: str, evidence_spans: List[EvidenceSpan]) -> EvidenceSpan:
        """Find evidence span by ID.
        
        Args:
            span_id: Evidence span identifier to find
            evidence_spans: Available evidence spans
            
        Returns:
            EvidenceSpan: Found evidence span
            
        Raises:
            ValueError: If span_id not found
        """
        for span in evidence_spans:
            if span.span_id == span_id:
                return span
        return None  # Return None instead of raising error for robustness