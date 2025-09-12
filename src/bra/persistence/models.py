"""SQLAlchemy models for Bio Research Assistant database.

This module defines the database schema for queries, runs, and artifacts storage.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Text, DateTime, JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Query(Base):
    """Database model for biomedical questions submitted by users."""
    
    __tablename__ = "queries"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[dict] = mapped_column(JSON, default={})
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    runs: Mapped[list["Run"]] = relationship("Run", back_populates="query")


class Run(Base):
    """Database model for pipeline execution runs."""
    
    __tablename__ = "runs"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    query_id: Mapped[int] = mapped_column(Integer, ForeignKey("queries.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    progress: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    manifest: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    
    # Relationships
    query: Mapped[Query] = relationship("Query", back_populates="runs")
    artifacts: Mapped[list["Artifact"]] = relationship("Artifact", back_populates="run")


class Artifact(Base):
    """Database model for storing pipeline outputs and debug data."""
    
    __tablename__ = "artifacts"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("runs.run_id"), nullable=False, index=True)
    artifact_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    content: Mapped[dict] = mapped_column(JSON, nullable=False)
    file_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    run: Mapped[Run] = relationship("Run", back_populates="artifacts")


# Ingestion Pipeline Tables

class UserCollection(Base):
    """Database model for user-defined private document collections."""
    
    __tablename__ = "user_collections"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    collection_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    
    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    document_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Access control
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    shared_with: Mapped[list] = mapped_column(JSON, default=[])
    
    # Processing status
    last_indexed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    indexing_status: Mapped[str] = mapped_column(String(20), default="pending")
    
    # Relationships
    ingestion_runs: Mapped[list["IngestionRun"]] = relationship("IngestionRun", back_populates="collection")


class IngestionRun(Base):
    """Database model for ingestion pipeline batch runs."""
    
    __tablename__ = "ingestion_runs"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    collection_id: Mapped[str] = mapped_column(String(64), ForeignKey("user_collections.collection_id"), nullable=False)
    
    # Configuration
    source_config: Mapped[dict] = mapped_column(JSON, nullable=False)
    processing_settings: Mapped[dict] = mapped_column(JSON, default={})
    
    # Status tracking
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Metrics
    documents_fetched: Mapped[int] = mapped_column(Integer, default=0)
    documents_parsed: Mapped[int] = mapped_column(Integer, default=0)
    passages_created: Mapped[int] = mapped_column(Integer, default=0)
    entities_extracted: Mapped[int] = mapped_column(Integer, default=0)
    documents_indexed: Mapped[int] = mapped_column(Integer, default=0)
    
    # Error tracking
    errors: Mapped[list] = mapped_column(JSON, default=[])
    warnings: Mapped[list] = mapped_column(JSON, default=[])
    
    # Processing manifest
    manifest: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    
    # Relationships
    collection: Mapped[UserCollection] = relationship("UserCollection", back_populates="ingestion_runs")
    raw_documents: Mapped[list["RawDocumentRecord"]] = relationship("RawDocumentRecord", back_populates="ingestion_run")


class RawDocumentRecord(Base):
    """Database model for tracking raw documents during ingestion."""
    
    __tablename__ = "raw_documents"
    
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ingestion_run_id: Mapped[int] = mapped_column(Integer, ForeignKey("ingestion_runs.id"), nullable=False)
    
    # Document metadata
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), default="text/plain")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Processing status
    processing_status: Mapped[str] = mapped_column(String(20), default="pending")
    canonical_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Content and metadata stored as JSON for flexibility
    metadata: Mapped[dict] = mapped_column(JSON, default={})
    parse_errors: Mapped[list] = mapped_column(JSON, default=[])
    
    # Relationships
    ingestion_run: Mapped[IngestionRun] = relationship("IngestionRun", back_populates="raw_documents")