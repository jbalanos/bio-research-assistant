"""Configuration management for Bio Research Assistant.

This module provides centralized configuration using pydantic-settings.
"""

import os
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    """Database connection configuration."""
    
    url: str = Field(
        default="postgresql://bra:bra_password@localhost:5432/bra",
        description="PostgreSQL database URL"
    )
    echo: bool = Field(default=False, description="Enable SQL logging")
    
    class Config:
        env_prefix = "DATABASE_"


class OpenSearchSettings(BaseSettings):
    """OpenSearch connection configuration."""
    
    url: str = Field(
        default="http://localhost:9200", 
        description="OpenSearch cluster URL"
    )
    index_name: str = Field(
        default="papers_passages",
        description="Primary index for document passages"
    )
    
    class Config:
        env_prefix = "OPENSEARCH_"


class VLLMSettings(BaseSettings):
    """vLLM model server configuration."""
    
    url: str = Field(
        default="http://localhost:8001",
        description="vLLM OpenAI-compatible API URL"
    )
    model: str = Field(
        default="meta-llama/Llama-3.1-8B-Instruct",
        description="Model name for generation"
    )
    
    class Config:
        env_prefix = "VLLM_"


class AppSettings(BaseSettings):
    """Main application configuration."""
    
    # Component versions for reproducibility
    planner_version: str = "0.1.0"
    retriever_version: str = "0.1.0" 
    parser_version: str = "0.1.0"
    ranker_version: str = "0.1.0"
    extractor_version: str = "0.1.0"
    synthesizer_version: str = "0.1.0"
    critic_version: str = "0.1.0"
    
    # Retrieval settings
    default_top_n: int = 300
    default_top_k: int = 40
    default_per_paper_cap: int = 5
    
    # Storage paths
    data_dir: str = Field(default="./data", description="Local data storage directory")
    
    # External APIs
    pubmed_base_url: str = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    europepmc_base_url: str = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
    
    # Database config
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    opensearch: OpenSearchSettings = Field(default_factory=OpenSearchSettings)  
    vllm: VLLMSettings = Field(default_factory=VLLMSettings)

    class Config:
        env_file = ".env"
        env_nested_delimiter = "__"
        extra = "ignore"  # Ignore extra fields from .env


# Global configuration instance
settings = AppSettings()