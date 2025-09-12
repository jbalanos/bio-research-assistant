"""Query processing endpoints for Bio Research Assistant API.

This module handles biomedical question submission and result retrieval.
"""

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from bra.models import (
    QueryRequest,
    QueryResponse,
    RunStatusResponse, 
    RunResultResponse,
)
from bra.orchestrator import PipelineOrchestrator, create_run_id, ArtifactStorage
from bra.persistence import db_manager, QueryRepository, RunRepository, ArtifactRepository

router = APIRouter()

# Global service instances
orchestrator = PipelineOrchestrator()
artifact_storage = ArtifactStorage()

async def get_db_session() -> AsyncSession:
    """Dependency to get database session."""
    async with db_manager.get_session() as session:
        yield session

@router.post("/ask", response_model=QueryResponse)
async def submit_query(
    request: QueryRequest, 
    db: AsyncSession = Depends(get_db_session)
) -> QueryResponse:
    """Submit a biomedical question for processing.
    
    Args:
        request: Query request containing the biomedical question
        db: Database session dependency
        
    Returns:
        QueryResponse: Response with run_id for tracking
        
    Raises:
        HTTPException: If query validation fails or processing cannot be initiated
    """
    try:
        # Create repositories
        query_repo = QueryRepository(db)
        run_repo = RunRepository(db)
        
        # Store query in database
        query_record = await query_repo.create_query(request)
        
        # Generate run ID and create run record
        run_id = create_run_id()
        run_record = await run_repo.create_run(run_id, query_record.id)
        
        # Commit the transaction
        await db.commit()
        
        # Start pipeline processing asynchronously (fire and forget for now)
        # In production, this would use a task queue like Celery
        import asyncio
        asyncio.create_task(_process_query_async(run_id, request.question))
        
        return QueryResponse(
            run_id=run_id,
            status="submitted",
            message="Query submitted for processing"
        )
        
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit query: {str(e)}"
        )


@router.get("/runs/{run_id}/status", response_model=RunStatusResponse)
async def get_run_status(
    run_id: str, 
    db: AsyncSession = Depends(get_db_session)
) -> RunStatusResponse:
    """Get the current status of a query processing run.
    
    Args:
        run_id: Unique identifier for the query run
        db: Database session dependency
        
    Returns:
        RunStatusResponse: Current processing status and progress
        
    Raises:
        HTTPException: If run_id is not found
    """
    run_repo = RunRepository(db)
    run_record = await run_repo.get_run(run_id)
    
    if not run_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Run not found: {run_id}"
        )
    
    return RunStatusResponse(
        run_id=run_id,
        status=run_record.status,
        progress=run_record.progress,
        error=run_record.error_message
    )


@router.get("/runs/{run_id}", response_model=RunResultResponse)
async def get_run_result(
    run_id: str, 
    db: AsyncSession = Depends(get_db_session)
) -> RunResultResponse:
    """Retrieve the complete results for a finished query run.
    
    Args:
        run_id: Unique identifier for the query run
        db: Database session dependency
        
    Returns:
        RunResultResponse: Complete report and manifest if successful
        
    Raises:
        HTTPException: If run_id is not found or run is not completed
    """
    run_repo = RunRepository(db)
    artifact_repo = ArtifactRepository(db)
    
    # Get run record
    run_record = await run_repo.get_run(run_id)
    if not run_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Run not found: {run_id}"
        )
    
    # Get report artifact if run is completed
    report_data = None
    if run_record.status == "completed":
        report_data = await artifact_repo.get_report(run_id)
    
    return RunResultResponse(
        run_id=run_id,
        status=run_record.status,
        report=report_data,
        manifest=run_record.manifest,
        error=run_record.error_message
    )


async def _process_query_async(run_id: str, question: str) -> None:
    """Process a query asynchronously using the pipeline orchestrator.
    
    Args:
        run_id: Run identifier for tracking
        question: Biomedical question to process
    """
    try:
        # Get fresh database session for async processing
        async with db_manager.get_session() as db:
            run_repo = RunRepository(db)
            artifact_repo = ArtifactRepository(db)
            
            # Update status to running
            await run_repo.update_run_status(run_id, "running", "Starting pipeline")
            await db.commit()
            
            # Run the pipeline
            final_state = await orchestrator.run_pipeline(question)
            
            # Store results if successful
            if final_state.report and final_state.manifest:
                # Store report artifact
                await artifact_repo.store_artifact(
                    run_id, "report", final_state.report.dict()
                )
                
                # Store manifest in run record
                await run_repo.store_manifest(run_id, final_state.manifest)
                
                # Update status to completed
                await run_repo.update_run_status(run_id, "completed")
                await db.commit()
            else:
                # Pipeline completed but no results
                error_msg = final_state.error or "Pipeline completed without generating results"
                await run_repo.update_run_status(run_id, "failed", error_message=error_msg)
                await db.commit()
                
    except Exception as e:
        # Handle pipeline errors
        async with db_manager.get_session() as db:
            run_repo = RunRepository(db)
            await run_repo.update_run_status(
                run_id, "failed", error_message=str(e)
            )
            await db.commit()