"""Document canonicalization for Bio Research Assistant ingestion pipeline.

This module implements the identity resolution and deduplication step that follows
the PRD specification in doc_ai/PRDs/ingestion.pipeline/canonicalization.md.
"""

import re
from typing import List, Dict, Set, Optional, Tuple, Any
from collections import defaultdict
from dataclasses import dataclass

from bra.models.ingestion import RawDocument, DeduplicationResult
from bra.models import CorpusDoc, AccessLevel
# Database persistence layer skipped for now - will be added later


class DocumentCanonicalizationError(Exception):
    """Base exception for canonicalization errors"""


class InvalidDocumentError(DocumentCanonicalizationError):
    """Document fails validation"""


class IdentityResolutionError(DocumentCanonicalizationError):
    """Cannot resolve document identity"""


@dataclass
class RawRecord:
    """Raw record structure as specified in PRD."""
    source: str
    ids: Dict[str, str]
    title: str
    journal: str
    year: int
    oa: bool
    license: Optional[str]
    links: Dict[str, str]
    collection_id: str
    content: str = ""
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class UnionFind:
    """Union-Find (Disjoint Set) data structure for ID clustering."""
    
    def __init__(self):
        self.parent = {}
        self.rank = {}
    
    def find(self, x: str) -> str:
        """Find root of element x with path compression."""
        if x not in self.parent:
            self.parent[x] = x
            self.rank[x] = 0
            return x
        
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])
        return self.parent[x]
    
    def union(self, x: str, y: str) -> None:
        """Union two elements by rank."""
        root_x = self.find(x)
        root_y = self.find(y)
        
        if root_x == root_y:
            return
        
        # Union by rank
        if self.rank[root_x] < self.rank[root_y]:
            self.parent[root_x] = root_y
        elif self.rank[root_x] > self.rank[root_y]:
            self.parent[root_y] = root_x
        else:
            self.parent[root_y] = root_x
            self.rank[root_x] += 1
    
    def get_clusters(self) -> Dict[str, Set[str]]:
        """Get all clusters as root -> set of elements."""
        clusters = defaultdict(set)
        for element in self.parent:
            root = self.find(element)
            clusters[root].add(element)
        return dict(clusters)


class DocumentIdCanonicalizer:
    """Canonicalizes documents based on identity resolution following PRD spec."""
    
    def __init__(self, union_find: Optional[UnionFind] = None):
        """Initialize canonicalizer with ID patterns and priorities.
        
        Args:
            union_find: UnionFind instance for ID clustering. If None, creates a new instance.
        """
        self.union_find = union_find or UnionFind()
        self.version = "1.0.0"
        
        # ID normalization patterns
        self.doi_pattern = re.compile(r'10\.\d{4,}/[^\s]+')
        self.pmid_pattern = re.compile(r'(\d+)')
        self.pmcid_pattern = re.compile(r'PMC(\d+)')
        
        # ID priority for canonical selection (lower number = higher priority)
        # Priority rationale: doi > pmcid > pmid
        self.id_priority = {
            'doi': 1,    # Highest priority (publishers, persistent, globally unique)
            'pmcid': 2,  # Medium priority (structured content, full-text access)  
            'pmid': 3    # Lowest priority (abstract-only typically, less structured)
        }
        
        # Source quality priority for metadata merging
        self.source_priority = {
            'europepmc': 1,  # JATS/XML/full-text provider
            'europe_pmc': 1,
            'unpaywall': 2,  # Publisher/OA clarity
            'pubmed': 3      # Baseline
        }
    
    def _normalize_ids(self, ids: Dict[str, str]) -> Set[str]:
        """Normalize IDs according to PRD specification.
        
        Args:
            ids: Dictionary of raw IDs
            
        Returns:
            Set of normalized ID strings with prefixes
        """
        normalized = set()
        
        # DOI: lowercase, strip URL prefixes, add doi: prefix
        if 'doi' in ids and ids['doi']:
            doi = ids['doi'].lower().strip()
            # Remove common URL prefixes
            doi = re.sub(r'^https?://(dx\.)?doi\.org/', '', doi)
            normalized.add(f"doi:{doi}")
        
        # PMCID: ensure pmcid:PMC<digits> format
        if 'pmcid' in ids and ids['pmcid']:
            pmcid = ids['pmcid'].strip()
            if pmcid.startswith('PMC'):
                normalized.add(f"pmcid:{pmcid}")
            elif pmcid.isdigit():
                normalized.add(f"pmcid:PMC{pmcid}")
        
        # PMID: ensure pmid:<digits> format
        if 'pmid' in ids and ids['pmid']:
            pmid = str(ids['pmid']).strip()
            if pmid.isdigit():
                normalized.add(f"pmid:{pmid}")
        
        return normalized
    
    def _id_priority_key(self, id_str: str) -> Tuple[int, str]:
        """Get sorting key for ID priority (lower number = higher priority)."""
        prefix = id_str.split(':', 1)[0]
        return (self.id_priority.get(prefix, 999), id_str)
    
    def _pick_canonical_id(self, id_set: Set[str]) -> str:
        """Pick highest-priority ID as canonical doc_id."""
        return min(id_set, key=self._id_priority_key)
    
    def convert_raw_document_to_record(self, raw_doc: RawDocument) -> RawRecord:
        """Convert RawDocument to RawRecord for processing."""
        # Extract IDs from various sources
        ids = {}
        
        # From source_id
        if raw_doc.source_id.startswith('pmid:'):
            ids['pmid'] = raw_doc.source_id.replace('pmid:', '')
        elif raw_doc.source_id.startswith('pmc:'):
            ids['pmcid'] = raw_doc.source_id.replace('pmc:', '')
        elif raw_doc.source_id.startswith('doi:'):
            ids['doi'] = raw_doc.source_id.replace('doi:', '')
        
        # From metadata
        for key in ['pmid', 'pmcid', 'doi']:
            if key in raw_doc.metadata and raw_doc.metadata[key]:
                ids[key] = str(raw_doc.metadata[key])
        
        # Extract from content using regex if needed
        content_str = str(raw_doc.content)
        if not ids.get('doi'):
            doi_match = self.doi_pattern.search(content_str)
            if doi_match:
                ids['doi'] = doi_match.group()
        
        return RawRecord(
            source=raw_doc.source_type.value,
            ids=ids,
            title=raw_doc.metadata.get('title', ''),
            journal=raw_doc.metadata.get('journal', ''),
            year=raw_doc.metadata.get('year', 0),
            oa=raw_doc.metadata.get('oa', False),
            license=raw_doc.metadata.get('license'),
            links=raw_doc.metadata.get('links', {}),
            collection_id=raw_doc.metadata.get('collection_id', 'public'),
            content=str(raw_doc.content) if raw_doc.content else "",
            metadata=raw_doc.metadata
        )
    
    def _merge_metadata(self, records: List[RawRecord]) -> RawRecord:
        """Merge metadata from multiple records using deterministic policy.
        
        Priority: Europe PMC > Publisher/Unpaywall > PubMed
        """
        # Sort by source priority
        sorted_records = sorted(records, 
                               key=lambda r: self.source_priority.get(r.source, 999))
        primary = sorted_records[0]
        
        # Start with primary record
        merged = RawRecord(
            source=primary.source,
            ids=primary.ids.copy(),
            title=primary.title,
            journal=primary.journal,
            year=primary.year,
            oa=primary.oa,
            license=primary.license,
            links=primary.links.copy(),
            collection_id=primary.collection_id,
            content=primary.content,
            metadata=primary.metadata.copy()
        )
        
        # Merge IDs from all records
        for record in records:
            merged.ids.update(record.ids)
        
        # Sync metadata with merged IDs to maintain consistency
        for id_type, id_value in merged.ids.items():
            merged.metadata[id_type] = id_value
        
        # Field-wise selection
        for record in records:
            # Title: choose longest non-empty (unless JATS title exists)
            if (len(record.title.strip()) > len(merged.title.strip()) and
                'article-title' not in merged.metadata):
                merged.title = record.title
            
            # Journal/year: prefer agreement, then most frequent, then source priority
            if record.journal and not merged.journal:
                merged.journal = record.journal
            if record.year and not merged.year:
                merged.year = record.year
            
            # OA/license: if any source claims OA with valid license, use it
            if record.oa and record.license:
                merged.oa = True
                if not merged.license:
                    merged.license = record.license
            
            # Use longest content
            if len(record.content) > len(merged.content):
                merged.content = record.content
        
        return merged
    
    def _create_title_fingerprint(self, title: str, year: int, journal: str) -> str:
        """Create fingerprint for documents without standard IDs."""
        # Normalize title: lowercase, remove punctuation, collapse whitespace
        normalized_title = re.sub(r'[^\w\s]', ' ', title.lower())
        normalized_title = re.sub(r'\s+', ' ', normalized_title).strip()
        
        return f"title:{normalized_title}:{year}:{journal.lower()}"
    
    async def canonicalize(self, raw_documents: List[RawDocument]) -> Tuple[List[CorpusDoc], DeduplicationResult]:
        """Main canonicalization function following PRD pseudocode.
        
        Args:
            raw_documents: List of raw documents from connectors
            
        Returns:
            Tuple of (canonical CorpusDoc list, deduplication stats)
            
        Raises:
            InvalidDocumentError: If raw_documents is None
        """
        # Input validation
        if raw_documents is None:
            raise InvalidDocumentError("raw_documents cannot be None")
        
        if not raw_documents:  # empty list
            return [], DeduplicationResult(
                input_count=0,
                canonical_count=0,
                duplicates_removed=0,
                merge_operations=[],
                id_mappings={}
            )
        # Convert to RawRecord format
        records = [self.convert_raw_document_to_record(doc) for doc in raw_documents]
        
        # Use injected Union-Find for ID clustering
        uf = self.union_find
        id_to_record_idxs = defaultdict(list)
        no_id_records = []
        
        # Process each record
        for i, record in enumerate(records):
            ids = self._normalize_ids(record.ids)
            
            if not ids:
                # Handle records without standard IDs
                fingerprint = self._create_title_fingerprint(
                    record.title, record.year, record.journal
                )
                ids = {fingerprint}
                no_id_records.append(i)
            
            # Map each ID to record indices
            for _id in ids:
                id_to_record_idxs[_id].append(i)
            
            # Register all IDs in UnionFind and union them into one cluster
            ids_list = sorted(ids, key=self._id_priority_key)
            for _id in ids_list:
                uf.find(_id)  # Ensure ID is registered in UnionFind
            for j in range(len(ids_list) - 1):
                uf.union(ids_list[j], ids_list[j + 1])
        
        # Group IDs by cluster root
        clusters = uf.get_clusters()
        
        # Process each cluster to create CorpusDoc
        canonical_docs = []
        merge_operations = []
        conflicts = []
        
        for root, id_set in clusters.items():
            # Gather all records touching this cluster
            record_indices = set()
            for _id in id_set:
                record_indices.update(id_to_record_idxs[_id])
            
            cluster_records = [records[i] for i in record_indices]
            
            # Pick canonical ID and aliases
            standard_ids = {_id for _id in id_set if not _id.startswith('title:')}
            if standard_ids:
                doc_id = self._pick_canonical_id(standard_ids)
                aliases = sorted(list(standard_ids - {doc_id}))
            else:
                # Use title fingerprint as fallback
                doc_id = next(_id for _id in id_set if _id.startswith('title:'))
                aliases = []
            
            # Merge metadata
            merged_record = self._merge_metadata(cluster_records)
            
            # Create CorpusDoc
            corpus_doc = await self._build_corpus_doc(doc_id, aliases, merged_record)
            canonical_docs.append(corpus_doc)
            
            # Track merge operations
            if len(cluster_records) > 1:
                merge_operations.append({
                    "canonical_id": doc_id,
                    "source_docs": [f"{r.source}:{list(r.ids.values())[0] if r.ids else 'no-id'}" 
                                   for r in cluster_records],
                    "merge_strategy": "union_find_priority"
                })
        
        # Create ID mappings for deduplication result
        id_mappings = {}
        for i, raw_doc in enumerate(raw_documents):
            # Find which canonical document this raw document belongs to
            raw_record = records[i]
            raw_ids = self._normalize_ids(raw_record.ids)
            
            # Find the canonical doc that contains any of these IDs
            for canonical_doc in canonical_docs:
                canonical_ids = {canonical_doc.doc_id} | set(canonical_doc.aliases)
                if raw_ids.intersection(canonical_ids):
                    id_mappings[raw_doc.source_id] = canonical_doc.doc_id
                    break
        
        # Create deduplication result
        result = DeduplicationResult(
            input_count=len(raw_documents),
            canonical_count=len(canonical_docs),
            duplicates_removed=len(raw_documents) - len(canonical_docs),
            merge_operations=merge_operations,
            id_mappings=id_mappings
        )
        
        return canonical_docs, result
    
    async def _build_corpus_doc(self, doc_id: str, aliases: List[str], 
                              merged_record: RawRecord) -> CorpusDoc:
        """Build CorpusDoc from merged record data."""
        # Parse content into sections (basic implementation)
        sections = self._parse_content_sections(merged_record.content)
        
        # Determine access level
        access_level = AccessLevel.FULL_TEXT if len(sections) > 1 else AccessLevel.ABSTRACT_ONLY
        
        # Extract individual IDs for CorpusDoc fields
        pmid = None
        pmcid = None
        doi = None
        
        all_ids = [doc_id] + aliases
        for _id in all_ids:
            if _id.startswith('pmid:'):
                pmid = _id.replace('pmid:', '')
            elif _id.startswith('pmcid:'):
                pmcid = _id.replace('pmcid:', '')
            elif _id.startswith('doi:'):
                doi = _id.replace('doi:', '')
        
        return CorpusDoc(
            doc_id=doc_id,
            aliases=aliases,
            source=merged_record.source,
            title=merged_record.title,
            journal=merged_record.journal,
            year=merged_record.year,
            authors=self._normalize_authors(merged_record.metadata.get('authors', [])),
            oa=merged_record.oa,
            license=merged_record.license,
            sections=sections,
            quality_score=self._calculate_quality_score(sections, merged_record.metadata),
            collection_id=merged_record.collection_id,
            access=access_level,
            pmid=pmid,
            pmcid=pmcid,
            doi=doi,
            lang=merged_record.metadata.get('language', 'en')
        )
    
    def _normalize_authors(self, authors_data) -> List[str]:
        """Convert various author formats to standardized list of strings.
        
        Handles:
        - Author objects with family/given names: {'family': 'Smith', 'given': 'John'}
        - String authors: 'John Smith'
        - None/empty values
        - Mixed formats
        """
        if not authors_data:
            return []
        
        authors = []
        for author in authors_data:
            if isinstance(author, dict):
                # Handle author objects from connectors like PubMed
                family = author.get("family") or ""
                given = author.get("given") or ""
                if family or given:
                    # Format: "Given Family" (if both present)
                    author_name = f"{given} {family}".strip()
                    if author_name:
                        authors.append(author_name)
            elif isinstance(author, str) and author.strip():
                # Handle string authors
                authors.append(author.strip())
            # Skip None, empty, or invalid entries
        
        return authors
    
    def _parse_content_sections(self, content: str) -> List[Dict[str, str]]:
        """Parse content into sections (simplified implementation).
        
        For canonicalization purposes, we treat all content as abstract.
        Detailed section parsing belongs in dedicated document parsing components.
        """
        if not content.strip():
            return []
        
        # Simple approach: treat all content as abstract
        return [{
            "name": "Abstract",
            "text": content.strip()
        }]
    
    def _calculate_quality_score(self, sections: List[Dict[str, str]], metadata: Dict) -> float:
        """Calculate document quality score based on completeness."""
        score = 0.0
        
        # Base score for having content
        score += 0.2
        
        # Points for metadata completeness
        if metadata.get('title'):
            score += 0.2
        if metadata.get('authors'):
            score += 0.1
        if metadata.get('journal'):
            score += 0.1
        if metadata.get('year'):
            score += 0.1
        
        # Points for content richness
        if len(sections) > 1:
            score += 0.2  # Structured content
        if any(len(s["text"]) > 200 for s in sections):
            score += 0.1  # Substantial content
        
        return min(1.0, score)