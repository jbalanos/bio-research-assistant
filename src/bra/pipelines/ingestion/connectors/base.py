from __future__ import annotations
from typing import Protocol, TypedDict, Literal, List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime

class SyncRequest(TypedDict, total=False):
    since: str                 # ISO8601, inclusive lower bound (e.g. "2015-01-01")
    until: str                 # ISO8601, exclusive upper bound or None (= now)
    query: Dict[str, List[str]]  # {"must":[...], "should":[...]} or flat text later
    oa_only: bool
    article_types: List[str]
    cursor: Optional[Dict[str, Any]]
    run_id: str

class Asset(TypedDict, total=False):
    kind: Literal["xml","pdf","html"]
    storage_url: str
    original_url: str
    sha256: str
    mime: str

class HarvestedItem(TypedDict, total=False):
    external_id: str                    # native id: PMID
    identifiers: Dict[str, Optional[str]]  # {"pmid": "...", "doi": "..."}
    doc_type: Literal["article","preprint","trial","dataset","other"]
    title: Optional[str]
    abstract: Optional[str]
    authors: List[Dict[str, Optional[str]]]   # [{"given","family","orcid","affiliation"}]
    journal_or_source: Optional[str]
    publication_date: Optional[str]      # ISO date
    updated_at_source: Optional[str]     # ISO date/time if available
    keywords: List[str]
    license: Optional[str]
    oa_status: Literal["oa","closed","unknown"]
    assets: List[Asset]
    raw_payload: Dict[str, Any]          # the raw dict we got from source (kept small here)
    raw_hash: str
    source_name: str
    retrieved_at: str
    connector_version: str

class SyncResponse(TypedDict, total=False):
    items: List[HarvestedItem]
    next_cursor: Optional[Dict[str, Any]]
    stats: Dict[str, Any]
    warnings: List[str]

class Connector(Protocol):
    """Minimal contract all connectors implement."""
    name: str
    version: str

    def sync(self, req: SyncRequest) -> SyncResponse: ...
