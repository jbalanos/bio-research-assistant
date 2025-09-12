"""Entity registry normalization module for Bio Research Assistant.

This module provides registry-based entity normalization capabilities
for canonical ID lookup and mapping.
"""

from .base import BaseRegistry, RegistryMatch
from .hgnc import HGNCRegistry

__all__ = ["BaseRegistry", "RegistryMatch", "HGNCRegistry"]