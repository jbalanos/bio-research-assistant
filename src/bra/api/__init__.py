"""API module for Bio Research Assistant.

This module provides the FastAPI application and routing for the biomedical question-answering system.
"""

from .main import app, create_app

__all__ = ["app", "create_app"]