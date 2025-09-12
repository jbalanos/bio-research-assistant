from __future__ import annotations
import hashlib, json, time
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import requests
from metapub import PubMedFetcher

from .base import Connector, SyncRequest, SyncResponse, HarvestedItem

ENTREZ_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ENTREZ_DB = "pubmed"

def _sha256_json(obj: Dict[str, Any]) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def _build_entrez_term(req: SyncRequest) -> str:
    must = req.get("query", {}).get("must", [])
    should = req.get("query", {}).get("should", [])
    parts: List[str] = []

    # Map “must” to ANDs
    for m in must:
        parts.append(f"({m})")

    # Map “should” to OR (optional)
    if should:
        parts.append("(" + " OR ".join(should) + ")")

    # Date window by publication date
    since = req.get("since")
    until = req.get("until")
    # PubMed date fields: [dp] (publication date), [edat] (Entrez date), [crdt] (create date)
    # Use publication date [dp] for reliable date filtering
    if since and until:
        parts.append(f'("{since}"[dp] : "{until}"[dp])')
    elif since:
        parts.append(f'("{since}"[dp] : "3000/01/01"[dp])')
    elif until:
        parts.append(f'("1000/01/01"[dp] : "{until}"[dp])')

    # Article types (optional)
    for t in req.get("article_types", []) or []:
        parts.append(f'"{t}"[Publication Type]')

    # OA flag ignored here (PubMed doesn’t filter OA reliably)

    if not parts:
        # Safety: never run blind
        raise ValueError("Refusing blind PubMed search: please provide query and/or date bounds.")
    return " AND ".join(parts)

def _esearch_pmids(term: str, retstart: int, retmax: int = 200, api_key: Optional[str] = None) -> Dict[str, Any]:
    params = {
        "db": ENTREZ_DB,
        "term": term,
        "retmode": "json",
        "retstart": str(retstart),
        "retmax": str(retmax),
        "sort": "pub_date"  # publication date (newest first)
    }
    if api_key:
        params["api_key"] = api_key
    r = requests.get(ENTREZ_ESEARCH, params=params, timeout=60)
    r.raise_for_status()
    return r.json()

class PubMedConnector(Connector):
    name = "pubmed"
    version = "1.0.0-metapub-abstracts"

    def __init__(self, api_key: Optional[str] = None, rate_limit_per_sec: float = 5.0):
        self.fetch = PubMedFetcher()
        self.api_key = api_key
        self.min_interval = 1.0 / max(rate_limit_per_sec, 1e-6)

    def sync(self, req: SyncRequest) -> SyncResponse:
        """
        Cursor format we use for PubMed:
        {
          "type": "pubmed",
          "term": "<exact esearch term used>",
          "retstart": 0,
          "last_lr_date": "YYYY-MM-DD"  # optional informational
        }
        """
        term = _build_entrez_term(req)
        print(f"DEBUG: Built Entrez term: '{term}'")
        
        cursor = (req.get("cursor") or {"type": "pubmed", "term": term, "retstart": 0})
        if cursor.get("term") != term:
            # If policy/query changed, we restart from beginning by design.
            cursor = {"type": "pubmed", "term": term, "retstart": 0}

        retstart = int(cursor.get("retstart", 0))
        retmax = 200  # conservative

        items: List[HarvestedItem] = []
        warnings: List[str] = []
        stats = {"pages": 0, "ids": 0, "fetched": 0}

        # 1) Discover a page of PMIDs
        data = _esearch_pmids(term, retstart=retstart, retmax=retmax, api_key=self.api_key)
        print(f"DEBUG: PubMed API response: {json.dumps(data, indent=2)}")
        
        stats["pages"] += 1
        idlist = data.get("esearchresult", {}).get("idlist", [])
        count = int(data.get("esearchresult", {}).get("count", "0"))
        stats["ids"] += len(idlist)
        
        print(f"DEBUG: Found {count} total results, {len(idlist)} in this page")

        # 2) Fetch article metadata + abstract per PMID via metapub
        for i, pmid in enumerate(idlist[:20]):
            print(f"DEBUG: Fetching {i+1}/{len(idlist)} - PMID: {pmid}")
            t0 = time.time()
            try:
                art = self.fetch.article_by_pmid(pmid)
                print(f"DEBUG: Successfully fetched PMID {pmid}: {art.title[:50] if art.title else 'No title'}...")
                raw = {
                    "pmid": art.pmid,
                    "pmcid": getattr(art, "pmcid", None),
                    "doi": getattr(art, "doi", None),
                    "title": getattr(art, "title", None),
                    "abstract": getattr(art, "abstract", None),
                    "authors": [
                        {"given": getattr(a, "firstname", None), "family": getattr(a, "lastname", None)}
                        for a in (art.authors or [])
                    ],
                    "journal": getattr(art, "journal", None),
                    "year": getattr(art, "year", None),
                    "month": getattr(art, "month", None),
                    "day": getattr(art, "day", None),
                }
                raw_hash = _sha256_json(raw)

                pubdate = None
                if getattr(art, "year", None):
                    y = int(art.year)
                    m = int(getattr(art, "month", 1) or 1)
                    d = int(getattr(art, "day", 1) or 1)
                    pubdate = f"{y:04d}-{m:02d}-{d:02d}"

                item: HarvestedItem = {
                    "external_id": str(art.pmid),
                    "identifiers": {"pmid": str(art.pmid), "doi": getattr(art, "doi", None)},
                    "doc_type": "article",
                    "title": getattr(art, "title", None),
                    "abstract": getattr(art, "abstract", None),
                    "authors": raw["authors"],
                    "journal_or_source": getattr(art, "journal", None),
                    "publication_date": pubdate,
                    "updated_at_source": None,   # PubMed abstract fetch via metapub doesn't expose LR here
                    "keywords": getattr(art, "mesh_terms", None) or [],
                    "license": None,
                    "oa_status": "unknown",
                    "assets": [],                # by scope: no XML/PDF
                    "raw_payload": raw,
                    "raw_hash": raw_hash,
                    "source_name": "pubmed",
                    "retrieved_at": _now_iso(),
                    "connector_version": self.version,
                }
                items.append(item)
                stats["fetched"] += 1
            except Exception as e:
                print(f"DEBUG: Failed to fetch PMID {pmid}: {type(e).__name__}: {e}")
                warnings.append(f"pmid {pmid}: {type(e).__name__}: {e}")

            # naive rate-limit protection
            dt = time.time() - t0
            if dt < self.min_interval:
                time.sleep(self.min_interval - dt)

        # 3) Compute next cursor
        new_retstart = retstart + len(idlist)
        if new_retstart >= count or len(idlist) == 0:
            next_cursor = None  # page exhausted
        else:
            next_cursor = {"type": "pubmed", "term": term, "retstart": new_retstart}

        return {
            "items": items,
            "next_cursor": next_cursor,
            "stats": stats,
            "warnings": warnings
        }
