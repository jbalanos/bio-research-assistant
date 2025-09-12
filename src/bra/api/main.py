"""FastAPI application for Bio Research Assistant.

This module provides the main FastAPI application with health check and query endpoints.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from bra.persistence import db_manager
from bra.api.routes import health, queries


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup/shutdown tasks."""
    # Startup
    await db_manager.initialize()
    yield
    # Shutdown
    await db_manager.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.
    
    Returns:
        FastAPI: Configured application instance
    """
    app = FastAPI(
        title="Bio Research Assistant API",
        description="PoC I1: Grounded biomedical question-answering system",
        version="0.1.0",
        lifespan=lifespan,
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://localhost:8501"],  # React/Streamlit
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Include routers
    app.include_router(health.router, prefix="/health", tags=["health"])
    app.include_router(queries.router, prefix="/api/v1", tags=["queries"])
    
    return app

# Application instance
app = create_app()