"""LangGraph workflow orchestration for Bio Research Assistant pipeline.

This module defines the DAG workflow that coordinates the 7-stage biomedical question-answering pipeline.
"""

import uuid
from datetime import datetime
from typing import Dict, Any, List
from langgraph.graph import StateGraph, END
from pydantic import BaseModel

from bra.models import QueryPlan, CorpusDoc, Passage, EvidenceSpan, Entity, Claim, Report, RunManifest
from bra.config import settings
from bra.pipelines.query import (
    PlannerV0, RetrieverV0, ParserV0, RankerV0, 
    ExtractorV0, SynthesizerV0, CriticV0, ReporterV0
)


class PipelineState(BaseModel):
    """State object passed between pipeline stages."""
    
    # Input and tracking
    run_id: str
    original_query: str
    started_at: datetime
    
    # Stage outputs
    query_plan: QueryPlan = None
    corpus_docs: List[CorpusDoc] = []
    passages: List[Passage] = []
    ranked_passages: List[Passage] = []
    evidence_spans: List[EvidenceSpan] = []
    entities: List[Entity] = []
    claims: List[Claim] = []
    report: Report = None
    manifest: RunManifest = None
    
    # Progress tracking
    current_stage: str = "initialized"
    error: str = None
    
    class Config:
        arbitrary_types_allowed = True


def create_run_id() -> str:
    """Generate a deterministic run ID for reproducibility.
    
    Returns:
        str: Unique run identifier
    """
    # TODO: Implement deterministic ID generation based on query + timestamp
    return f"run_{uuid.uuid4().hex[:16]}"


async def planner_node(state: PipelineState) -> PipelineState:
    """Planning stage: Process user query into structured QueryPlan.
    
    Args:
        state: Current pipeline state with original_query
        
    Returns:
        PipelineState: Updated state with query_plan populated
    """
    state.current_stage = "planning"
    
    # Initialize planner and process query
    planner = PlannerV0()
    state.query_plan = await planner.plan_query(state.original_query)
    
    return state


async def retriever_node(state: PipelineState) -> PipelineState:
    """Retrieval stage: Search and fetch biomedical documents.
    
    Args:
        state: Pipeline state with query_plan
        
    Returns:
        PipelineState: Updated state with corpus_docs populated
    """
    state.current_stage = "retrieving"
    
    # Initialize retriever and fetch documents
    retriever = RetrieverV0()
    search_results, state.corpus_docs = await retriever.retrieve_documents(state.query_plan)
    
    return state


async def parser_node(state: PipelineState) -> PipelineState:
    """Parsing stage: Extract and structure text passages.
    
    Args:
        state: Pipeline state with corpus_docs
        
    Returns:
        PipelineState: Updated state with passages populated
    """
    state.current_stage = "parsing"
    
    # Initialize parser and process documents
    parser = ParserV0()
    state.passages = await parser.parse_documents(state.corpus_docs)
    
    return state


async def ranker_node(state: PipelineState) -> PipelineState:
    """Ranking stage: Score and prioritize passages.
    
    Args:
        state: Pipeline state with passages
        
    Returns:
        PipelineState: Updated state with ranked_passages populated
    """
    state.current_stage = "ranking"
    
    # Initialize ranker and rank passages
    ranker = RankerV0()
    state.ranked_passages = await ranker.rank_passages(state.passages, state.query_plan)
    
    return state


async def extractor_node(state: PipelineState) -> PipelineState:
    """Extraction stage: Extract evidence spans and entities.
    
    Args:
        state: Pipeline state with ranked_passages
        
    Returns:
        PipelineState: Updated state with evidence_spans and entities populated
    """
    state.current_stage = "extracting"
    
    # Initialize extractor and extract evidence
    extractor = ExtractorV0()
    state.evidence_spans, state.entities = await extractor.extract_evidence(state.ranked_passages)
    
    return state


async def synthesizer_node(state: PipelineState) -> PipelineState:
    """Synthesis stage: Generate grounded claims with citations.
    
    Args:
        state: Pipeline state with evidence_spans and entities
        
    Returns:
        PipelineState: Updated state with claims populated
    """
    state.current_stage = "synthesizing"
    
    # Initialize synthesizer and generate claims
    synthesizer = SynthesizerV0()
    state.claims = await synthesizer.synthesize_claims(
        state.query_plan, state.entities, state.evidence_spans
    )
    
    return state


async def critic_node(state: PipelineState) -> PipelineState:
    """Critic stage: Validate claims and evidence grounding.
    
    Args:
        state: Pipeline state with claims
        
    Returns:
        PipelineState: Updated state with validated claims
    """
    state.current_stage = "critiquing"
    
    # Initialize critic and validate claims
    critic = CriticV0()
    state.claims = await critic.validate_claims(
        state.claims, state.evidence_spans, state.ranked_passages
    )
    
    return state


async def reporter_node(state: PipelineState) -> PipelineState:
    """Reporting stage: Generate final report and manifest.
    
    Args:
        state: Pipeline state with validated claims
        
    Returns:
        PipelineState: Updated state with report and manifest populated
    """
    state.current_stage = "reporting"
    
    # Generate run manifest
    state.manifest = RunManifest(
        run_id=state.run_id,
        planner_version=settings.planner_version,
        retriever_version=settings.retriever_version,
        parser_version=settings.parser_version,
        ranker_version=settings.ranker_version,
        extractor_version=settings.extractor_version,
        synthesizer_version=settings.synthesizer_version,
        critic_version=settings.critic_version,
        doc_ids=[doc.doc_id for doc in state.corpus_docs]
    )
    
    # Initialize reporter and generate final report
    reporter = ReporterV0()
    state.report = await reporter.generate_report(
        state.query_plan, state.claims, state.evidence_spans, 
        state.entities, state.manifest
    )
    
    return state


def create_pipeline_workflow() -> StateGraph:
    """Create the LangGraph workflow for the biomedical QA pipeline.
    
    Returns:
        StateGraph: Configured workflow with all pipeline stages
    """
    workflow = StateGraph(PipelineState)
    
    # Add all pipeline stages as nodes
    workflow.add_node("planner", planner_node)
    workflow.add_node("retriever", retriever_node) 
    workflow.add_node("parser", parser_node)
    workflow.add_node("ranker", ranker_node)
    workflow.add_node("extractor", extractor_node)
    workflow.add_node("synthesizer", synthesizer_node)
    workflow.add_node("critic", critic_node)
    workflow.add_node("reporter", reporter_node)
    
    # Define the linear pipeline flow
    workflow.set_entry_point("planner")
    workflow.add_edge("planner", "retriever")
    workflow.add_edge("retriever", "parser") 
    workflow.add_edge("parser", "ranker")
    workflow.add_edge("ranker", "extractor")
    workflow.add_edge("extractor", "synthesizer")
    workflow.add_edge("synthesizer", "critic")
    workflow.add_edge("critic", "reporter")
    workflow.add_edge("reporter", END)
    
    return workflow.compile()


class PipelineOrchestrator:
    """Main orchestrator for running the biomedical QA pipeline."""
    
    def __init__(self):
        """Initialize the orchestrator with compiled workflow."""
        self.workflow = create_pipeline_workflow()
    
    async def run_pipeline(self, query: str) -> PipelineState:
        """Execute the complete pipeline for a biomedical question.
        
        Args:
            query: Biomedical question to research
            
        Returns:
            PipelineState: Final state with report and manifest
            
        Raises:
            Exception: If pipeline execution fails at any stage
        """
        # Initialize pipeline state
        initial_state = PipelineState(
            run_id=create_run_id(),
            original_query=query,
            started_at=datetime.utcnow(),
        )
        
        # TODO: Add error handling and progress tracking
        # TODO: Implement caching layer
        # TODO: Add stage-by-stage metrics collection
        
        try:
            # Execute the workflow
            final_state = await self.workflow.ainvoke(initial_state)
            return final_state
        except Exception as e:
            # TODO: Proper error handling and cleanup
            initial_state.error = str(e)
            initial_state.current_stage = "failed"
            raise