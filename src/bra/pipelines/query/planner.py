"""Query planning stage for Bio Research Assistant pipeline.

This module handles the normalization and expansion of user queries into structured QueryPlan objects.
"""

from typing import List, Dict, Any

from bra.models import QueryPlan
from bra.config import settings


class PlannerV0:
    """Query planner v0: Minimal query processing with basic normalization."""
    
    def __init__(self):
        """Initialize the planner with configuration."""
        self.version = settings.planner_version
    
    async def plan_query(self, original_query: str, options: Dict[str, Any] = None) -> QueryPlan:
        """Process a user query into a structured QueryPlan.
        
        Args:
            original_query: Raw biomedical question from user
            options: Optional query configuration parameters
            
        Returns:
            QueryPlan: Structured plan with normalized query and metadata
            
        Raises:
            ValueError: If query is invalid or too short
        """
        # Validate query
        if len(original_query.strip()) < 10:
            raise ValueError("Query too short. Please provide a more detailed biomedical question.")
        
        # Normalize query
        normalized = self._normalize_query(original_query)
        
        # Extract basic synonyms (minimal for I1)
        subqueries = self._extract_synonyms(normalized)
        
        # Create QueryPlan with I1 defaults
        return QueryPlan(
            original_query=original_query,
            subqueries=subqueries,
            mesh_terms=[],  # Empty in I1
            mode="overview",
            filters={"preprints": "include"},
            context_layers={"mode": "boost", "collections": []}
        )
    
    def _normalize_query(self, query: str) -> str:
        """Normalize query text for consistent processing.
        
        Args:
            query: Raw query string
            
        Returns:
            str: Normalized query text
        """
        # Simple normalization for I1
        normalized = query.lower().strip()
        # Remove extra whitespace
        normalized = ' '.join(normalized.split())
        return normalized
    
    def _extract_synonyms(self, query: str) -> List[str]:
        """Extract basic synonyms and variations from query.
        
        Args:
            query: Normalized query string
            
        Returns:
            List[str]: List of up to 2 query variations for I1
        """
        # Very basic synonym generation for I1
        subqueries = []
        
        # Simple substitutions for common biomedical terms
        if "cancer" in query:
            subqueries.append(query.replace("cancer", "tumor"))
        if "gene" in query:
            subqueries.append(query.replace("gene", "protein"))
        
        # Limit to 2 subqueries as per PRD
        return subqueries[:2]