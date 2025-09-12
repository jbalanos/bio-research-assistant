"""API request and response models for the Bio Research Assistant.

This module defines the Pydantic models used for FastAPI endpoints.
"""

from typing import Optional
from pydantic import BaseModel, Field

from .core import Report, RunManifest


class QueryRequest(BaseModel):
    """Request model for biomedical question submission."""
    
    question: str = Field(..., description="Biomedical question to research", min_length=10)
    options: Optional[dict] = Field(None, description="Optional query configuration")


class QueryResponse(BaseModel):
    """Response model for query submission."""
    
    run_id: str = Field(..., description="Unique identifier for tracking the query")
    status: str = Field(default="submitted", description="Initial status")
    message: str = Field(default="Query submitted for processing")


class RunStatusResponse(BaseModel):
    """Response model for run status checking."""
    
    run_id: str = Field(..., description="Run identifier")
    status: str = Field(..., description="pending|running|completed|failed")
    progress: Optional[str] = Field(None, description="Current processing stage")
    error: Optional[str] = Field(None, description="Error message if failed")


class RunResultResponse(BaseModel):
    """Response model for completed run results."""
    
    run_id: str = Field(..., description="Run identifier") 
    status: str = Field(..., description="Run status")
    report: Optional[Report] = Field(None, description="Research report if completed")
    manifest: Optional[RunManifest] = Field(None, description="Execution manifest")
    error: Optional[str] = Field(None, description="Error details if failed")


class HealthResponse(BaseModel):
    """Health check response model."""
    
    status: str = Field(default="healthy")
    version: str = Field(default="0.1.0")
    components: dict = Field(default_factory=dict, description="Component health status")