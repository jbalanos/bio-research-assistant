"""Database connection and session management for Bio Research Assistant.

This module provides SQLAlchemy database connectivity and session management.
"""

from typing import AsyncGenerator
import asyncio
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from bra.config import settings


class Base(DeclarativeBase):
    """Base class for SQLAlchemy models."""
    pass


class DatabaseManager:
    """Manages database connections and sessions."""
    
    def __init__(self, database_url: str = None):
        """Initialize database manager with connection URL.
        
        Args:
            database_url: PostgreSQL connection URL (defaults to config)
        """
        self.database_url = database_url or settings.database.url
        self.engine = None
        self.session_factory = None
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize database engine and session factory.
        
        Raises:
            Exception: If database connection fails
        """
        if self._initialized:
            return
            
        # Create async SQLAlchemy engine
        self.engine = create_async_engine(
            self.database_url,
            echo=settings.database.echo,
            future=True,
        )
        
        # Configure session factory
        self.session_factory = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        
        # Test database connectivity
        await self.health_check()
        
        self._initialized = True
    
    async def close(self) -> None:
        """Close database connections and cleanup resources."""
        if self.engine:
            await self.engine.dispose()
            self.engine = None
            self.session_factory = None
            self._initialized = False
    
    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get a database session with automatic cleanup.
        
        Yields:
            AsyncSession: Database session for queries
            
        Raises:
            RuntimeError: If database not initialized
        """
        if not self._initialized or not self.session_factory:
            raise RuntimeError("Database not initialized. Call initialize() first.")
        
        async with self.session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
    
    async def health_check(self) -> bool:
        """Check database connectivity and health.
        
        Returns:
            bool: True if database is healthy and accessible
        """
        if not self.engine:
            return False
            
        try:
            async with self.engine.begin() as conn:
                result = await conn.execute(text("SELECT 1"))
                return result.scalar() == 1
        except Exception:
            return False


# Global database manager instance
db_manager = DatabaseManager()