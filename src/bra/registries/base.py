"""Base registry interface for entity normalization.

This module defines the abstract interface for entity registry implementations.
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from dataclasses import dataclass

from bra.models import EntityType


@dataclass
class RegistryMatch:
    """Result of registry entity lookup."""
    
    entity_id: str
    normalized_name: str
    confidence: float
    is_ambiguous: bool
    metadata: Dict[str, Any]


class BaseRegistry(ABC):
    """Abstract base class for entity registries."""
    
    def __init__(self):
        """Initialize registry with sample data."""
        raise NotImplementedError("TODO: Initialize registry data")
    
    @abstractmethod
    async def lookup_entity(self, surface_form: str, entity_type: EntityType) -> Optional[RegistryMatch]:
        """Look up entity in registry by surface form.
        
        Args:
            surface_form: Entity mention text
            entity_type: Type of entity to look up
            
        Returns:
            RegistryMatch if found, None otherwise
        """
        raise NotImplementedError("TODO: Implement entity lookup")
    
    @property
    @abstractmethod
    def registry_name(self) -> str:
        """Get registry name identifier."""
        raise NotImplementedError("TODO: Return registry name")