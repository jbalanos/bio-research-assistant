"""Provenance tracking service for Bio Research Assistant.

This module provides comprehensive provenance and metadata tracking throughout
the ingestion pipeline, enabling full lineage tracking from source documents
through processing stages to indexed content.

Key Features:
- Complete document lifecycle tracking
- AI model versioning and attribution  
- Processing step audit trails
- Quality metrics collection
- User activity logging
- Collection metadata management
"""

import time
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import logging
from collections import defaultdict

from bra.models import (
    ProcessingStage, ModelInfo, ProcessingStep, DocumentProvenance,
    PassageProvenance, EntityProvenance, CollectionProvenance,
    IngestionRun, ProvenanceQuery, ProvenanceReport,
    Passage, Entity, CollectionInfo
)

logger = logging.getLogger(__name__)


class ProvenanceTracker:
    """Core provenance tracking service for the Bio Research Assistant."""
    
    def __init__(self):
        """Initialize provenance tracking service."""
        # In-memory storage for demonstration (would use database in production)
        self.document_provenance: Dict[str, DocumentProvenance] = {}
        self.passage_provenance: Dict[str, PassageProvenance] = {}
        self.entity_provenance: Dict[str, EntityProvenance] = {}
        self.collection_provenance: Dict[str, CollectionProvenance] = {}
        self.ingestion_runs: Dict[str, IngestionRun] = {}
        self.processing_steps: Dict[str, ProcessingStep] = {}
        
        self.version = "7.0.0"
        logger.info("ProvenanceTracker initialized")
    
    def create_ingestion_run(self, 
                           user_id: str,
                           collection_id: str,
                           pipeline_config: Dict[str, Any],
                           source_config: Dict[str, Any]) -> str:
        """Create a new ingestion run for tracking."""
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        
        ingestion_run = IngestionRun(
            run_id=run_id,
            user_id=user_id,
            collection_id=collection_id,
            pipeline_configuration=pipeline_config,
            source_configuration=source_config,
            started_at=datetime.utcnow(),
            status="running"
        )
        
        self.ingestion_runs[run_id] = ingestion_run
        
        # Update collection provenance
        if collection_id in self.collection_provenance:
            self.collection_provenance[collection_id].ingestion_runs.append(run_id)
            self.collection_provenance[collection_id].last_modified = datetime.utcnow()
        
        logger.info(f"Created ingestion run {run_id} for collection {collection_id}")
        return run_id
    
    def start_processing_step(self,
                            run_id: str,
                            stage: ProcessingStage,
                            component_name: str,
                            component_version: str,
                            input_ids: List[str],
                            parameters: Dict[str, Any] = None,
                            models_used: List[ModelInfo] = None) -> str:
        """Start tracking a processing step."""
        step_id = f"step_{uuid.uuid4().hex[:8]}"
        
        processing_step = ProcessingStep(
            step_id=step_id,
            stage=stage,
            component_name=component_name,
            component_version=component_version,
            models_used=models_used or [],
            input_ids=input_ids,
            parameters=parameters or {},
            started_at=datetime.utcnow()
        )
        
        self.processing_steps[step_id] = processing_step
        
        # Add to ingestion run
        if run_id in self.ingestion_runs:
            self.ingestion_runs[run_id].processing_logs.append({
                "timestamp": datetime.utcnow().isoformat(),
                "stage": stage.value,
                "step_id": step_id,
                "component": component_name,
                "status": "started",
                "input_count": len(input_ids)
            })
        
        logger.debug(f"Started processing step {step_id} for stage {stage.value}")
        return step_id
    
    def complete_processing_step(self,
                               step_id: str,
                               output_ids: List[str],
                               metrics: Dict[str, Any] = None,
                               error_message: str = None) -> None:
        """Complete a processing step with results."""
        if step_id not in self.processing_steps:
            logger.warning(f"Processing step {step_id} not found")
            return
        
        step = self.processing_steps[step_id]
        step.completed_at = datetime.utcnow()
        step.duration_ms = (step.completed_at - step.started_at).total_seconds() * 1000
        step.output_ids = output_ids
        step.metrics = metrics or {}
        
        if error_message:
            step.status = "failed"
            step.error_message = error_message
        else:
            step.status = "completed"
        
        logger.debug(f"Completed processing step {step_id} with {len(output_ids)} outputs")
    
    def track_document_provenance(self,
                                document_id: str,
                                collection_id: str,
                                user_id: str,
                                run_id: str,
                                source_metadata: Dict[str, Any],
                                pipeline_config: str,
                                quality_scores: Dict[str, float] = None) -> None:
        """Track complete document provenance."""
        doc_provenance = DocumentProvenance(
            document_id=document_id,
            source_metadata=source_metadata,
            collection_id=collection_id,
            user_id=user_id,
            ingestion_run_id=run_id,
            processing_pipeline=pipeline_config,
            quality_scores=quality_scores or {},
            created_at=datetime.utcnow()
        )
        
        self.document_provenance[document_id] = doc_provenance
        
        # Update ingestion run statistics
        if run_id in self.ingestion_runs:
            self.ingestion_runs[run_id].documents_processed += 1
        
        logger.debug(f"Tracked provenance for document {document_id}")
    
    def track_passage_provenance(self,
                               passage: Passage,
                               extraction_method: str,
                               extraction_params: Dict[str, Any],
                               quality_score: float = None) -> None:
        """Track passage-level provenance."""
        passage_prov = PassageProvenance(
            passage_id=passage.passage_id,
            parent_document_id=passage.doc_id,
            extraction_method=extraction_method,
            extraction_parameters=extraction_params,
            quality_score=quality_score,
            created_at=datetime.utcnow()
        )
        
        self.passage_provenance[passage.passage_id] = passage_prov
        logger.debug(f"Tracked provenance for passage {passage.passage_id}")
    
    def track_entity_provenance(self,
                              entity: Entity,
                              extraction_run_id: str,
                              extraction_model: ModelInfo,
                              normalization_model: ModelInfo = None) -> None:
        """Track entity extraction provenance."""
        entity_prov = EntityProvenance(
            entity_id=entity.entity_id,
            extraction_run_id=extraction_run_id,
            source_passage_ids=entity.evidence_passages,
            extraction_model=extraction_model,
            normalization_model=normalization_model,
            extraction_confidence=entity.ner_conf,
            normalization_confidence=entity.norm_conf,
            created_at=datetime.utcnow()
        )
        
        self.entity_provenance[entity.entity_id] = entity_prov
        logger.debug(f"Tracked provenance for entity {entity.entity_id}")
    
    def track_collection_provenance(self,
                                  collection_info: CollectionInfo,
                                  owner_user_id: str,
                                  collection_name: str = None,
                                  description: str = None) -> None:
        """Track collection-level provenance."""
        collection_prov = CollectionProvenance(
            collection_id=collection_info.collection_id,
            collection_name=collection_name or collection_info.collection_id,
            owner_user_id=owner_user_id,
            visibility="public" if collection_info.is_public else "private",
            created_at=collection_info.created_at or datetime.utcnow(),
            description=description
        )
        
        self.collection_provenance[collection_info.collection_id] = collection_prov
        logger.info(f"Tracked provenance for collection {collection_info.collection_id}")
    
    def update_processing_statistics(self,
                                   run_id: str,
                                   stage: ProcessingStage,
                                   counts: Dict[str, int],
                                   errors: List[str] = None) -> None:
        """Update processing statistics for an ingestion run."""
        if run_id not in self.ingestion_runs:
            return
        
        run = self.ingestion_runs[run_id]
        
        # Update stage-specific counts
        if stage == ProcessingStage.PARSING:
            run.passages_created += counts.get("passages", 0)
        elif stage == ProcessingStage.ENTITY_EXTRACTION:
            run.entities_extracted += counts.get("entities", 0)
        elif stage == ProcessingStage.EMBEDDING_GENERATION:
            run.embeddings_generated += counts.get("embeddings", 0)
        elif stage == ProcessingStage.INDEXING:
            run.documents_indexed += counts.get("documents", 0)
        
        if errors:
            run.error_count += len(errors)
            for error in errors:
                run.processing_logs.append({
                    "timestamp": datetime.utcnow().isoformat(),
                    "level": "error",
                    "stage": stage.value,
                    "message": error
                })
    
    def complete_ingestion_run(self,
                             run_id: str,
                             final_statistics: Dict[str, Any] = None,
                             quality_report: Dict[str, Any] = None) -> None:
        """Complete an ingestion run with final statistics."""
        if run_id not in self.ingestion_runs:
            logger.warning(f"Ingestion run {run_id} not found")
            return
        
        run = self.ingestion_runs[run_id]
        run.completed_at = datetime.utcnow()
        run.duration_seconds = (run.completed_at - run.started_at).total_seconds()
        run.status = "completed"
        
        if final_statistics:
            run.resource_usage = final_statistics
        
        if quality_report:
            run.quality_report = quality_report
        
        # Update collection statistics
        collection_id = run.collection_id
        if collection_id in self.collection_provenance:
            collection_prov = self.collection_provenance[collection_id]
            collection_prov.document_count += run.documents_processed
            collection_prov.total_passages += run.passages_created
            collection_prov.total_entities += run.entities_extracted
            collection_prov.last_modified = datetime.utcnow()
        
        logger.info(f"Completed ingestion run {run_id}: {run.documents_processed} documents processed")
    
    def log_access_event(self,
                        document_id: str,
                        user_id: str,
                        access_type: str,
                        metadata: Dict[str, Any] = None) -> None:
        """Log a document access event."""
        if document_id not in self.document_provenance:
            return
        
        access_event = {
            "timestamp": datetime.utcnow().isoformat(),
            "user_id": user_id,
            "access_type": access_type,  # "search", "view", "download", etc.
            "metadata": metadata or {}
        }
        
        self.document_provenance[document_id].access_history.append(access_event)
        logger.debug(f"Logged {access_type} access for document {document_id} by user {user_id}")
    
    def query_provenance(self, query: ProvenanceQuery) -> ProvenanceReport:
        """Query provenance data with filtering and aggregation."""
        start_time = time.time()
        
        # Filter document provenance
        filtered_docs = []
        for doc_id, doc_prov in self.document_provenance.items():
            if self._matches_query(doc_prov, query):
                filtered_docs.append(doc_prov)
        
        # Filter passage provenance
        filtered_passages = []
        for passage_id, passage_prov in self.passage_provenance.items():
            if query.document_ids and passage_prov.parent_document_id not in query.document_ids:
                continue
            if self._matches_collection_filter(passage_prov.parent_document_id, query):
                filtered_passages.append(passage_prov)
        
        # Filter entity provenance
        filtered_entities = []
        for entity_id, entity_prov in self.entity_provenance.items():
            if self._matches_entity_query(entity_prov, query):
                filtered_entities.append(entity_prov)
        
        # Collect related collections and runs
        collection_ids = set()
        run_ids = set()
        
        for doc_prov in filtered_docs:
            collection_ids.add(doc_prov.collection_id)
            run_ids.add(doc_prov.ingestion_run_id)
        
        filtered_collections = [
            self.collection_provenance[cid] for cid in collection_ids
            if cid in self.collection_provenance
        ]
        
        filtered_runs = [
            self.ingestion_runs[rid] for rid in run_ids
            if rid in self.ingestion_runs
        ]
        
        # Generate processing timeline
        timeline = self._generate_processing_timeline(filtered_docs, query)
        
        # Generate model usage summary
        model_summary = self._generate_model_usage_summary(filtered_docs, filtered_entities)
        
        # Generate quality analysis
        quality_analysis = self._generate_quality_analysis(filtered_docs, filtered_passages, filtered_entities)
        
        query_time = time.time() - start_time
        
        report = ProvenanceReport(
            query=query,
            total_documents=len(filtered_docs),
            total_passages=len(filtered_passages),
            total_entities=len(filtered_entities),
            document_provenance=filtered_docs,
            passage_provenance=filtered_passages if query.include_steps else [],
            entity_provenance=filtered_entities,
            collection_summary=filtered_collections,
            ingestion_runs=filtered_runs,
            processing_timeline=timeline,
            model_usage_summary=model_summary,
            quality_analysis=quality_analysis,
            generated_at=datetime.utcnow()
        )
        
        logger.info(f"Generated provenance report in {query_time:.3f}s: {len(filtered_docs)} documents")
        return report
    
    def _matches_query(self, doc_prov: DocumentProvenance, query: ProvenanceQuery) -> bool:
        """Check if document provenance matches query filters."""
        if query.document_ids and doc_prov.document_id not in query.document_ids:
            return False
        
        if query.collection_ids and doc_prov.collection_id not in query.collection_ids:
            return False
        
        if query.user_ids and doc_prov.user_id not in query.user_ids:
            return False
        
        if query.ingestion_runs and doc_prov.ingestion_run_id not in query.ingestion_runs:
            return False
        
        if query.date_range:
            if "start" in query.date_range and doc_prov.created_at < query.date_range["start"]:
                return False
            if "end" in query.date_range and doc_prov.created_at > query.date_range["end"]:
                return False
        
        if query.quality_threshold:
            avg_quality = sum(doc_prov.quality_scores.values()) / len(doc_prov.quality_scores) if doc_prov.quality_scores else 0
            if avg_quality < query.quality_threshold:
                return False
        
        if query.tags:
            if not any(tag in doc_prov.tags for tag in query.tags):
                return False
        
        return True
    
    def _matches_collection_filter(self, document_id: str, query: ProvenanceQuery) -> bool:
        """Check if document matches collection filters."""
        if document_id not in self.document_provenance:
            return False
        
        doc_prov = self.document_provenance[document_id]
        return query.collection_ids is None or doc_prov.collection_id in query.collection_ids
    
    def _matches_entity_query(self, entity_prov: EntityProvenance, query: ProvenanceQuery) -> bool:
        """Check if entity provenance matches query filters."""
        if query.models_used:
            model_names = [model.model_name for model in [entity_prov.extraction_model]]
            if entity_prov.normalization_model:
                model_names.append(entity_prov.normalization_model.model_name)
            
            if not any(model in query.models_used for model in model_names):
                return False
        
        return True
    
    def _generate_processing_timeline(self, documents: List[DocumentProvenance], query: ProvenanceQuery) -> List[Dict[str, Any]]:
        """Generate chronological processing timeline."""
        events = []
        
        for doc_prov in documents:
            events.append({
                "timestamp": doc_prov.created_at.isoformat(),
                "type": "document_created",
                "document_id": doc_prov.document_id,
                "collection_id": doc_prov.collection_id,
                "run_id": doc_prov.ingestion_run_id
            })
        
        # Sort by timestamp
        events.sort(key=lambda x: x["timestamp"])
        return events[:100]  # Limit for performance
    
    def _generate_model_usage_summary(self, documents: List[DocumentProvenance], entities: List[EntityProvenance]) -> Dict[str, Any]:
        """Generate summary of AI models used."""
        model_counts = defaultdict(int)
        model_types = defaultdict(set)
        
        for entity_prov in entities:
            model_name = entity_prov.extraction_model.model_name
            model_counts[model_name] += 1
            model_types[entity_prov.extraction_model.model_type].add(model_name)
            
            if entity_prov.normalization_model:
                norm_model = entity_prov.normalization_model.model_name
                model_counts[norm_model] += 1
                model_types[entity_prov.normalization_model.model_type].add(norm_model)
        
        return {
            "total_models": len(model_counts),
            "model_usage_counts": dict(model_counts),
            "models_by_type": {k: list(v) for k, v in model_types.items()},
            "most_used_model": max(model_counts.items(), key=lambda x: x[1]) if model_counts else None
        }
    
    def _generate_quality_analysis(self, 
                                 documents: List[DocumentProvenance],
                                 passages: List[PassageProvenance], 
                                 entities: List[EntityProvenance]) -> Dict[str, Any]:
        """Generate quality analysis across provenance data."""
        doc_qualities = []
        for doc_prov in documents:
            if doc_prov.quality_scores:
                avg_quality = sum(doc_prov.quality_scores.values()) / len(doc_prov.quality_scores)
                doc_qualities.append(avg_quality)
        
        passage_qualities = [p.quality_score for p in passages if p.quality_score is not None]
        entity_confidences = [e.extraction_confidence for e in entities]
        
        analysis = {
            "document_quality": {
                "count": len(doc_qualities),
                "average": sum(doc_qualities) / len(doc_qualities) if doc_qualities else 0,
                "min": min(doc_qualities) if doc_qualities else 0,
                "max": max(doc_qualities) if doc_qualities else 0
            },
            "passage_quality": {
                "count": len(passage_qualities),
                "average": sum(passage_qualities) / len(passage_qualities) if passage_qualities else 0,
                "min": min(passage_qualities) if passage_qualities else 0,
                "max": max(passage_qualities) if passage_qualities else 0
            },
            "entity_confidence": {
                "count": len(entity_confidences),
                "average": sum(entity_confidences) / len(entity_confidences) if entity_confidences else 0,
                "min": min(entity_confidences) if entity_confidences else 0,
                "max": max(entity_confidences) if entity_confidences else 0
            }
        }
        
        return analysis
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get overall provenance tracking statistics."""
        return {
            "tracked_documents": len(self.document_provenance),
            "tracked_passages": len(self.passage_provenance),
            "tracked_entities": len(self.entity_provenance),
            "tracked_collections": len(self.collection_provenance),
            "ingestion_runs": len(self.ingestion_runs),
            "processing_steps": len(self.processing_steps),
            "active_runs": len([r for r in self.ingestion_runs.values() if r.status == "running"]),
            "version": self.version
        }