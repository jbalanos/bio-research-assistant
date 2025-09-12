"""Repository classes for database operations in Bio Research Assistant.

This module provides data access layer abstractions for queries, runs, and artifacts.
"""

from typing import Optional, List
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bra.models import QueryRequest, RunManifest, Report
from .models import Query, Run, Artifact


class QueryRepository:
    """Repository for managing biomedical question queries."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository with database session.
        
        Args:
            session: Database session for operations
        """
        self.session = session
    
    async def create_query(self, request: QueryRequest) -> Query:
        """Create a new query record.
        
        Args:
            request: Query request with question and options
            
        Returns:
            Query: Created query database record
            
        Raises:
            Exception: If query creation fails
        """
        query = Query(
            question=request.question,
            options=request.options or {}
        )
        self.session.add(query)
        await self.session.flush()  # Get ID without committing
        return query
    
    async def get_query(self, query_id: int) -> Optional[Query]:
        """Retrieve query by ID.
        
        Args:
            query_id: Query database ID
            
        Returns:
            Optional[Query]: Query record if found, None otherwise
        """
        result = await self.session.execute(
            select(Query).where(Query.id == query_id)
        )
        return result.scalar_one_or_none()


class RunRepository:
    """Repository for managing pipeline execution runs."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository with database session.
        
        Args:
            session: Database session for operations
        """
        self.session = session
    
    async def create_run(self, run_id: str, query_id: int) -> Run:
        """Create a new pipeline run record.
        
        Args:
            run_id: Unique run identifier
            query_id: Associated query database ID
            
        Returns:
            Run: Created run database record
            
        Raises:
            Exception: If run creation fails
        """
        run = Run(
            run_id=run_id,
            query_id=query_id,
            status="pending"
        )
        self.session.add(run)
        await self.session.flush()
        return run
    
    async def get_run(self, run_id: str) -> Optional[Run]:
        """Retrieve run by run_id.
        
        Args:
            run_id: Unique run identifier
            
        Returns:
            Optional[Run]: Run record if found, None otherwise
        """
        result = await self.session.execute(
            select(Run).where(Run.run_id == run_id)
        )
        return result.scalar_one_or_none()
    
    async def update_run_status(self, run_id: str, status: str, 
                               progress: Optional[str] = None,
                               error_message: Optional[str] = None) -> None:
        """Update run status and progress.
        
        Args:
            run_id: Run identifier to update
            status: New status (pending/running/completed/failed)
            progress: Optional progress description
            error_message: Optional error message if failed
            
        Raises:
            Exception: If update fails
        """
        values = {"status": status}
        if progress:
            values["progress"] = progress
        if error_message:
            values["error_message"] = error_message
        if status in ["completed", "failed"]:
            values["completed_at"] = datetime.utcnow()
        
        await self.session.execute(
            update(Run).where(Run.run_id == run_id).values(values)
        )
    
    async def store_manifest(self, run_id: str, manifest: RunManifest) -> None:
        """Store run manifest in database.
        
        Args:
            run_id: Run identifier
            manifest: Run manifest to store
            
        Raises:
            Exception: If manifest storage fails
        """
        await self.session.execute(
            update(Run).where(Run.run_id == run_id).values(
                manifest=manifest.dict()
            )
        )


class ArtifactRepository:
    """Repository for managing pipeline artifacts (reports, debug data)."""
    
    def __init__(self, session: AsyncSession):
        """Initialize repository with database session.
        
        Args:
            session: Database session for operations
        """
        self.session = session
    
    async def store_artifact(self, run_id: str, artifact_type: str, 
                           content: dict, file_path: Optional[str] = None) -> Artifact:
        """Store a pipeline artifact.
        
        Args:
            run_id: Associated run identifier
            artifact_type: Type of artifact (report/manifest/debug)
            content: Artifact content as dictionary
            file_path: Optional file system path
            
        Returns:
            Artifact: Created artifact record
            
        Raises:
            Exception: If artifact storage fails
        """
        artifact = Artifact(
            run_id=run_id,
            artifact_type=artifact_type,
            content=content,
            file_path=file_path
        )
        self.session.add(artifact)
        await self.session.flush()
        return artifact
    
    async def get_artifacts(self, run_id: str, artifact_type: Optional[str] = None) -> List[Artifact]:
        """Retrieve artifacts for a run.
        
        Args:
            run_id: Run identifier
            artifact_type: Optional filter by artifact type
            
        Returns:
            List[Artifact]: List of matching artifacts
        """
        query = select(Artifact).where(Artifact.run_id == run_id)
        if artifact_type:
            query = query.where(Artifact.artifact_type == artifact_type)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def get_report(self, run_id: str) -> Optional[dict]:
        """Retrieve report artifact for a run.
        
        Args:
            run_id: Run identifier
            
        Returns:
            Optional[dict]: Report content if found, None otherwise
        """
        result = await self.session.execute(
            select(Artifact.content).where(
                Artifact.run_id == run_id,
                Artifact.artifact_type == "report"
            )
        )
        return result.scalar_one_or_none()