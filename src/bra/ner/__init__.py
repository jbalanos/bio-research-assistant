"""Named Entity Recognition module for Bio Research Assistant.

This module provides BioBERT-based entity recognition capabilities
for biomedical text processing.
"""

from .ner_engine import (
    BioBERTNEREngine, 
    NERSpan, 
    NERResult, 
    TextWindow, 
    TokenizedWindow, 
    WindowNERResult,
    NERError,
    NERErrorCode
)

__all__ = [
    "BioBERTNEREngine", 
    "NERSpan", 
    "NERResult", 
    "TextWindow", 
    "TokenizedWindow", 
    "WindowNERResult",
    "NERError",
    "NERErrorCode"
]