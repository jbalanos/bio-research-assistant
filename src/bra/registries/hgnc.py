"""HGNC gene registry for entity normalization.

This module provides HGNC (HUGO Gene Nomenclature Committee) registry
implementation for gene entity normalization.
"""

from typing import Optional
from bra.models import EntityType
from .base import BaseRegistry, RegistryMatch


class HGNCRegistry(BaseRegistry):
    """HGNC gene registry implementation with hardcoded sample data."""
    
    def __init__(self):
        """Initialize HGNC registry with minimal sample gene data."""
        # Hardcoded sample data for iteration 1 walking skeleton
        self._gene_data = {
            "BRCA1": {
                "hgnc_id": "hgnc:1100",
                "symbol": "BRCA1", 
                "name": "BRCA1 DNA repair associated",
                "aliases": ["RNF53", "BRCAI"],
                "confidence": 1.0
            },
            "TP53": {
                "hgnc_id": "hgnc:11998",
                "symbol": "TP53",
                "name": "tumor protein p53", 
                "aliases": ["P53", "TRP53"],
                "confidence": 1.0
            },
            "EGFR": {
                "hgnc_id": "hgnc:3236",
                "symbol": "EGFR",
                "name": "epidermal growth factor receptor",
                "aliases": ["ERBB", "ERBB1"],
                "confidence": 1.0
            },
            "MYC": {
                "hgnc_id": "hgnc:7553",
                "symbol": "MYC",
                "name": "MYC proto-oncogene",
                "aliases": ["C-MYC", "MYCC"],
                "confidence": 1.0
            },
            "PIK3CA": {
                "hgnc_id": "hgnc:8975",
                "symbol": "PIK3CA",
                "name": "phosphatidylinositol-4,5-bisphosphate 3-kinase catalytic subunit alpha",
                "aliases": ["PI3K", "P110ALPHA"],
                "confidence": 1.0
            }
        }
    
    async def lookup_entity(self, surface_form: str, entity_type: EntityType) -> Optional[RegistryMatch]:
        """Look up gene entity in HGNC registry.
        
        Args:
            surface_form: Gene mention text (e.g., "BRCA1", "TP53")
            entity_type: Must be EntityType.GENE
            
        Returns:
            RegistryMatch with HGNC ID if found, None otherwise
            
        Note:
            Iteration 1 uses hardcoded data for 3-5 common genes.
        """
        # Only handle gene entities
        if entity_type != EntityType.GENE:
            return None
        
        # Normalize input for lookup (case insensitive)
        surface_upper = surface_form.upper()
        
        # Direct symbol match
        if surface_upper in self._gene_data:
            gene = self._gene_data[surface_upper]
            return RegistryMatch(
                entity_id=gene["hgnc_id"],
                normalized_name=gene["name"],
                confidence=gene["confidence"],
                is_ambiguous=False,
                metadata={
                    "symbol": gene["symbol"],
                    "description": gene["name"],
                    "aliases": gene["aliases"]
                }
            )
        
        # Alias match
        for symbol, gene in self._gene_data.items():
            if surface_upper in [alias.upper() for alias in gene["aliases"]]:
                return RegistryMatch(
                    entity_id=gene["hgnc_id"],
                    normalized_name=gene["name"],
                    confidence=0.9,  # Slightly lower confidence for alias match
                    is_ambiguous=False,
                    metadata={
                        "symbol": gene["symbol"],
                        "description": gene["name"],
                        "aliases": gene["aliases"],
                        "matched_via": "alias"
                    }
                )
        
        # No match found
        return None
    
    @property
    def registry_name(self) -> str:
        """Get HGNC registry name."""
        return "HGNC"