"""Health check endpoints for Bio Research Assistant API.

This module provides health monitoring endpoints for the application and its dependencies.
"""

from fastapi import APIRouter

from bra.models import HealthResponse
from bra.persistence import db_manager

router = APIRouter()


@router.get("/", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Check the health status of the application.
    
    Returns:
        HealthResponse: Health status including component availability
    """
    components = {}
    
    # Check database connectivity
    try:
        db_healthy = await db_manager.health_check()
        components["database"] = "healthy" if db_healthy else "unhealthy"
    except Exception as e:
        components["database"] = f"error: {str(e)}"
    
    # TODO: Add OpenSearch health check
    components["opensearch"] = "not_implemented"
    
    # TODO: Add PubMed API health check
    components["pubmed"] = "not_implemented"
    
    # Determine overall status
    overall_status = "healthy" if all(
        status == "healthy" for status in components.values() 
        if status not in ["not_implemented"]
    ) else "degraded"
    
    return HealthResponse(
        status=overall_status,
        version="0.1.0",
        components=components
    )


@router.get("/ready", response_model=HealthResponse)  
async def readiness_check() -> HealthResponse:
    """Check if the application is ready to serve requests.
    
    Returns:
        HealthResponse: Readiness status with detailed component checks
    """
    # For now, use same logic as health check
    # TODO: Add readiness-specific checks:
    # - Database migrations applied
    # - Required models loaded
    # - All services initialized
    return await health_check()