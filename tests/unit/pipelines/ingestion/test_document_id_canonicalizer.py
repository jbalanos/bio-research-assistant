"""Unit tests for DocumentIdCanonicalizer pipeline component.

Tests the canonicalizer in isolation using mocked dependencies.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from typing import Dict, List, Set
import json
from pathlib import Path

from bra.pipelines.ingestion.canonicalizer import (
    DocumentIdCanonicalizer, 
    UnionFind,
    RawRecord,
    DocumentCanonicalizationError,
    InvalidDocumentError,
    IdentityResolutionError
)
from bra.models.ingestion import RawDocument, DeduplicationResult, SourceType
from bra.models import CorpusDoc, AccessLevel


# Shared fixtures
@pytest.fixture
def canonicalizer():
    """Standard canonicalizer instance for testing"""
    return DocumentIdCanonicalizer()


@pytest.fixture
def mock_union_find():
    """Mocked UnionFind for workflow testing"""
    mock_uf = Mock(spec=UnionFind)
    mock_uf.find.return_value = "root_id"
    mock_uf.get_clusters.return_value = {"root_id": {"pmid:123", "doi:10.1234/test"}}
    return mock_uf


@pytest.fixture
def canonicalizer_with_mock_union_find(mock_union_find):
    """Canonicalizer with injected mock UnionFind"""
    return DocumentIdCanonicalizer(union_find=mock_union_find)


@pytest.fixture
def sample_raw_documents():
    """Realistic test documents with various scenarios"""
    return [
        # Document with DOI and PMID
        RawDocument(
            source_type=SourceType.PUBMED,
            source_id="pmid:123",
            content="Abstract: BRCA1 mutations cause breast cancer.",
            metadata={
                "title": "BRCA1 and breast cancer",
                "doi": "10.1234/test",
                "pmid": "123",
                "journal": "Nature",
                "year": 2023,
                "oa": True,
                "license": "CC BY"
            }
        ),
        # Document with only PMCID
        RawDocument(
            source_type=SourceType.EUROPEPMC,
            source_id="pmc:456",
            content="Introduction: TP53 is a tumor suppressor.",
            metadata={
                "title": "TP53 tumor suppressor",
                "pmcid": "PMC456",
                "journal": "Cell",
                "year": 2023
            }
        ),
        # Document with title fingerprint only
        RawDocument(
            source_type=SourceType.PDF_UPLOAD,
            source_id="pdf:789",
            content="Methods: We studied cancer genes.",
            metadata={
                "title": "Cancer gene analysis",
                "journal": "Science",
                "year": 2023
            }
        )
    ]


@pytest.fixture
def real_pubmed_data():
    """Load golden dataset PubMed data for end-to-end canonicalizer testing"""
    data_path = Path(__file__).parent / "data" / "pubmed" / "golden_dataset.ndjson"
    
    if not data_path.exists():
        pytest.skip(f"Golden dataset not found: {data_path}")
    
    raw_documents = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            json_record = json.loads(line.strip())
            raw_doc = _convert_connector_json_to_raw_document(json_record)
            raw_documents.append(raw_doc)
    
    return raw_documents


def _convert_connector_json_to_raw_document(json_record: dict) -> RawDocument:
    """Convert connector JSON output to RawDocument format with minimal processing.
    
    This function does minimal transformation, leaving data validation and normalization
    to the canonicalizer itself. This tests the canonicalizer's robustness with real data.
    """
    # Extract identifiers
    identifiers = json_record.get("identifiers", {})
    pmid = identifiers.get("pmid")
    doi = identifiers.get("doi")
    
    # Determine source_id (prefer pmid format for PubMed records)
    source_id = f"pmid:{pmid}" if pmid else f"doi:{doi}" if doi else f"external:{json_record.get('external_id', 'unknown')}"
    
    # Build metadata directly from JSON with minimal transformation
    # Keep raw author format - canonicalizer will handle normalization
    metadata = {
        "title": json_record.get("title", ""),
        "journal": json_record.get("journal_or_source", ""),
        "year": int(json_record.get("raw_payload", {}).get("year", 2025)),  # Default to 2025 based on data
        "authors": json_record.get("authors", []),  # Keep raw format - canonicalizer will handle
        "doi": doi,
        "pmid": pmid,
        "pmcid": json_record.get("raw_payload", {}).get("pmcid"),  # May be None
    }
    
    # Clean up None values
    metadata = {k: v for k, v in metadata.items() if v is not None}
    
    # Pass through content as-is - canonicalizer will handle None values
    content = json_record.get("abstract", "")
    
    return RawDocument(
        source_type=SourceType.PUBMED,
        source_id=source_id,
        content=content or "",  # Ensure content is never None for RawDocument validation
        metadata=metadata
    )


class TestDocumentIdCanonicalizer:
    """Tests for DocumentIdCanonicalizer initialization and basic setup"""
    
    def test_should_initialize_with_default_union_find_when_none_provided(self):
        """Test that canonicalizer creates default UnionFind when none provided"""
        canonicalizer = DocumentIdCanonicalizer()
        
        assert canonicalizer.union_find is not None
        assert isinstance(canonicalizer.union_find, UnionFind)
        assert canonicalizer.version == "1.0.0"
    
    def test_should_use_injected_union_find_when_provided(self):
        """Test that canonicalizer uses injected UnionFind"""
        mock_uf = Mock(spec=UnionFind)
        canonicalizer = DocumentIdCanonicalizer(union_find=mock_uf)
        
        assert canonicalizer.union_find is mock_uf
        assert canonicalizer.version == "1.0.0"
    
    def test_should_have_correct_id_patterns_and_priorities(self):
        """Test that canonicalizer has correct regex patterns and priorities"""
        canonicalizer = DocumentIdCanonicalizer()
        
        # Check patterns exist
        assert canonicalizer.doi_pattern is not None
        assert canonicalizer.pmid_pattern is not None
        assert canonicalizer.pmcid_pattern is not None
        
        # Check priorities
        assert canonicalizer.id_priority['doi'] == 1  # highest priority
        assert canonicalizer.id_priority['pmcid'] == 2
        assert canonicalizer.id_priority['pmid'] == 3
        
        # Check source priorities
        assert canonicalizer.source_priority['europepmc'] == 1
        assert canonicalizer.source_priority['unpaywall'] == 2
        assert canonicalizer.source_priority['pubmed'] == 3


class TestNormalizeIds:
    """Tests for _normalize_ids private method"""
    
    def test_should_return_normalized_doi_when_doi_has_url_prefix(self, canonicalizer):
        """Test DOI normalization with URL prefix removal"""
        ids = {"doi": "https://doi.org/10.1234/test"}
        
        result = canonicalizer._normalize_ids(ids)
        
        assert "doi:10.1234/test" in result
    
    def test_should_return_normalized_doi_when_doi_has_dx_prefix(self, canonicalizer):
        """Test DOI normalization with dx.doi.org prefix"""
        ids = {"doi": "http://dx.doi.org/10.1234/test"}
        
        result = canonicalizer._normalize_ids(ids)
        
        assert "doi:10.1234/test" in result
    
    def test_should_return_normalized_pmid_when_pmid_is_digits(self, canonicalizer):
        """Test PMID normalization"""
        ids = {"pmid": "12345678"}
        
        result = canonicalizer._normalize_ids(ids)
        
        assert "pmid:12345678" in result
    
    def test_should_return_normalized_pmcid_when_pmcid_has_prefix(self, canonicalizer):
        """Test PMCID normalization with PMC prefix"""
        ids = {"pmcid": "PMC123456"}
        
        result = canonicalizer._normalize_ids(ids)
        
        assert "pmcid:PMC123456" in result
    
    def test_should_return_normalized_pmcid_when_pmcid_is_digits_only(self, canonicalizer):
        """Test PMCID normalization with digits only"""
        ids = {"pmcid": "123456"}
        
        result = canonicalizer._normalize_ids(ids)
        
        assert "pmcid:PMC123456" in result
    
    def test_should_return_empty_set_when_all_ids_empty(self, canonicalizer):
        """Test normalization with empty IDs"""
        ids = {"doi": "", "pmid": "", "pmcid": ""}
        
        result = canonicalizer._normalize_ids(ids)
        
        assert len(result) == 0
    
    def test_should_handle_multiple_ids_when_all_present(self, canonicalizer):
        """Test normalization with all ID types present"""
        ids = {
            "doi": "10.1234/test",
            "pmid": "12345",
            "pmcid": "PMC67890"
        }
        
        result = canonicalizer._normalize_ids(ids)
        
        assert "doi:10.1234/test" in result
        assert "pmid:12345" in result
        assert "pmcid:PMC67890" in result
        assert len(result) == 3


class TestIdPriorityKey:
    """Tests for _id_priority_key private method"""
    
    def test_should_return_lowest_priority_when_doi_provided(self, canonicalizer):
        """Test that DOI gets highest priority (lowest number)"""
        result = canonicalizer._id_priority_key("doi:10.1234/test")
        
        assert result == (1, "doi:10.1234/test")
    
    def test_should_return_medium_priority_when_pmcid_provided(self, canonicalizer):
        """Test that PMCID gets medium priority"""
        result = canonicalizer._id_priority_key("pmcid:PMC123")
        
        assert result == (2, "pmcid:PMC123")
    
    def test_should_return_highest_priority_when_pmid_provided(self, canonicalizer):
        """Test that PMID gets lowest priority (highest number)"""
        result = canonicalizer._id_priority_key("pmid:123")
        
        assert result == (3, "pmid:123")
    
    def test_should_return_default_priority_when_unknown_prefix(self, canonicalizer):
        """Test that unknown ID prefix gets default low priority"""
        result = canonicalizer._id_priority_key("unknown:123")
        
        assert result == (999, "unknown:123")


class TestPickCanonicalId:
    """Tests for _pick_canonical_id private method"""
    
    def test_should_pick_doi_when_multiple_bibliographic_ids(self, canonicalizer):
        """Test that DOI is selected when multiple IDs available"""
        id_set = {"pmid:123", "doi:10.1234/test", "pmcid:PMC456"}
        
        result = canonicalizer._pick_canonical_id(id_set)
        
        assert result == "doi:10.1234/test"
    
    def test_should_pick_pmcid_when_no_doi_available(self, canonicalizer):
        """Test that PMCID is selected when DOI not available"""
        id_set = {"pmid:123", "pmcid:PMC456"}
        
        result = canonicalizer._pick_canonical_id(id_set)
        
        assert result == "pmcid:PMC456"
    
    def test_should_pick_pmid_when_only_pmid_available(self, canonicalizer):
        """Test that PMID is selected when only PMID available"""
        id_set = {"pmid:123"}
        
        result = canonicalizer._pick_canonical_id(id_set)
        
        assert result == "pmid:123"


class TestCreateTitleFingerprint:
    """Tests for _create_title_fingerprint private method"""
    
    def test_should_generate_fingerprint_when_valid_title_year_journal(self, canonicalizer):
        """Test fingerprint generation with valid inputs"""
        title = "BRCA1 mutations in breast cancer"
        year = 2023
        journal = "Nature"
        
        result = canonicalizer._create_title_fingerprint(title, year, journal)
        
        expected = "title:brca1 mutations in breast cancer:2023:nature"
        assert result == expected
    
    def test_should_normalize_title_when_title_has_punctuation(self, canonicalizer):
        """Test title normalization removes punctuation"""
        title = "BRCA1: mutations & variants (2023)!"
        year = 2023
        journal = "Nature"
        
        result = canonicalizer._create_title_fingerprint(title, year, journal)
        
        expected = "title:brca1 mutations variants 2023:2023:nature"
        assert result == expected
    
    def test_should_handle_empty_fields_when_missing_metadata(self, canonicalizer):
        """Test fingerprint with empty fields"""
        title = ""
        year = 0
        journal = ""
        
        result = canonicalizer._create_title_fingerprint(title, year, journal)
        
        expected = "title::0:"
        assert result == expected


class TestDocumentConversion:
    """Tests for convert_raw_document_to_record public method"""
    
    def test_should_extract_pmid_when_source_id_has_pmid_prefix(self, canonicalizer):
        """Test PMID extraction from source_id"""
        raw_doc = RawDocument(
            source_type=SourceType.PUBMED,
            source_id="pmid:12345",
            content="Test content",
            metadata={"title": "Test"}
        )
        
        result = canonicalizer.convert_raw_document_to_record(raw_doc)
        
        expected = RawRecord(
            source="pubmed",
            ids={"pmid": "12345"},
            title="Test",
            journal="",
            year=0,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="Test content",
            metadata={"title": "Test"}
        )
        assert result == expected
    
    def test_should_extract_pmcid_when_source_id_has_pmc_prefix(self, canonicalizer):
        """Test PMCID extraction from source_id"""
        raw_doc = RawDocument(
            source_type=SourceType.EUROPEPMC,
            source_id="pmc:67890",
            content="Test content",
            metadata={"title": "Test"}
        )
        
        result = canonicalizer.convert_raw_document_to_record(raw_doc)
        
        expected = RawRecord(
            source="europepmc",
            ids={"pmcid": "67890"},
            title="Test",
            journal="",
            year=0,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="Test content",
            metadata={"title": "Test"}
        )
        assert result == expected
    
    def test_should_extract_doi_when_metadata_contains_doi(self, canonicalizer):
        """Test DOI extraction from metadata"""
        raw_doc = RawDocument(
            source_type=SourceType.PDF_UPLOAD,
            source_id="pdf:123",
            content="Test content",
            metadata={"doi": "10.1234/test", "title": "Test"}
        )
        
        result = canonicalizer.convert_raw_document_to_record(raw_doc)
        
        expected = RawRecord(
            source="pdf_upload",
            ids={"doi": "10.1234/test"},
            title="Test",
            journal="",
            year=0,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="Test content",
            metadata={"doi": "10.1234/test", "title": "Test"}
        )
        assert result == expected
    
    def test_should_extract_doi_from_content_when_content_contains_doi(self, canonicalizer):
        """Test DOI extraction from content using regex"""
        raw_doc = RawDocument(
            source_type=SourceType.PDF_UPLOAD,
            source_id="pdf:123",
            content="This paper DOI: 10.1234/test describes a study.",
            metadata={"title": "Test"}
        )
        
        result = canonicalizer.convert_raw_document_to_record(raw_doc)
        
        expected = RawRecord(
            source="pdf_upload",
            ids={"doi": "10.1234/test"},
            title="Test",
            journal="",
            year=0,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="This paper DOI: 10.1234/test describes a study.",
            metadata={"title": "Test"}
        )
        assert result == expected
    
    def test_should_merge_ids_from_multiple_sources(self, canonicalizer):
        """Test that IDs are collected from source_id, metadata, and content"""
        raw_doc = RawDocument(
            source_type=SourceType.PUBMED,
            source_id="pmid:12345",  # PMID from source
            content="DOI: 10.1234/test",  # DOI from content
            metadata={"pmcid": "PMC67890", "title": "Test"}  # PMCID from metadata
        )
        
        result = canonicalizer.convert_raw_document_to_record(raw_doc)
        
        expected = RawRecord(
            source="pubmed",
            ids={"pmid": "12345", "pmcid": "PMC67890", "doi": "10.1234/test"},
            title="Test",
            journal="",
            year=0,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="DOI: 10.1234/test",
            metadata={"pmcid": "PMC67890", "title": "Test"}
        )
        assert result == expected


class TestMetadataMerging:
    """Tests for _merge_metadata private method"""
    
    def test_should_prefer_europe_pmc_when_multiple_sources(self, canonicalizer):
        """Test source priority in metadata merging"""
        records = [
            RawRecord(
                source="pubmed",
                ids={"pmid": "123"},
                title="PubMed Title",
                journal="PubMed Journal",
                year=2023,
                oa=False,
                license=None,
                links={},
                collection_id="public",
                content="PubMed content"
            ),
            RawRecord(
                source="europepmc",
                ids={"pmid": "123"},
                title="EuropePMC Title",
                journal="EuropePMC Journal",
                year=2023,
                oa=True,
                license="CC BY",
                links={},
                collection_id="public",
                content="EuropePMC content"
            )
        ]
        
        result = canonicalizer._merge_metadata(records)
        
        expected = RawRecord(
            source="europepmc",  # Higher priority source selected
            ids={"pmid": "123"},  # IDs merged from all records
            title="EuropePMC Title",  # Primary source title used
            journal="EuropePMC Journal",
            year=2023,
            oa=True,  # OA status from europepmc
            license="CC BY",
            links={},
            collection_id="public",
            content="EuropePMC content",  # Longest content used
            metadata={"pmid": "123"}  # Merged metadata
        )
        assert result == expected
    
    def test_should_choose_longest_title_when_titles_vary(self, canonicalizer):
        """Test title selection logic"""
        records = [
            RawRecord(
                source="pubmed",
                ids={"pmid": "123"},
                title="Short",
                journal="Journal",
                year=2023,
                oa=False,
                license=None,
                links={},
                collection_id="public",
                content=""
            ),
            RawRecord(
                source="unpaywall",  # Lower priority
                ids={"pmid": "123"},
                title="Much longer title with more details",
                journal="Journal",
                year=2023,
                oa=False,
                license=None,
                links={},
                collection_id="public",
                content=""
            )
        ]
        
        result = canonicalizer._merge_metadata(records)
        
        expected = RawRecord(
            source="unpaywall",  # Higher priority source selected (unpaywall=2 > pubmed=3)
            ids={"pmid": "123"},
            title="Much longer title with more details",  # Longest title selected
            journal="Journal",
            year=2023,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="",
            metadata={"pmid": "123"}
        )
        assert result == expected
    
    def test_should_prefer_oa_with_license_when_oa_status_conflicts(self, canonicalizer):
        """Test OA status merging logic"""
        records = [
            RawRecord(
                source="pubmed",
                ids={"pmid": "123"},
                title="Title",
                journal="Journal",
                year=2023,
                oa=False,
                license=None,
                links={},
                collection_id="public",
                content=""
            ),
            RawRecord(
                source="unpaywall",
                ids={"pmid": "123"},
                title="Title",
                journal="Journal",
                year=2023,
                oa=True,
                license="CC BY-NC",
                links={},
                collection_id="public",
                content=""
            )
        ]
        
        result = canonicalizer._merge_metadata(records)
        
        expected = RawRecord(
            source="unpaywall",  # Higher priority source selected (unpaywall=2 > pubmed=3)
            ids={"pmid": "123"},
            title="Title",
            journal="Journal",
            year=2023,
            oa=True,  # OA status from record with license
            license="CC BY-NC",  # License from OA record
            links={},
            collection_id="public",
            content="",
            metadata={"pmid": "123"}
        )
        assert result == expected
    
    def test_should_merge_all_ids_from_records(self, canonicalizer):
        """Test that all IDs are collected during merging"""
        records = [
            RawRecord(
                source="pubmed",
                ids={"pmid": "123"},
                title="Title",
                journal="Journal",
                year=2023,
                oa=False,
                license=None,
                links={},
                collection_id="public",
                content=""
            ),
            RawRecord(
                source="europepmc",
                ids={"doi": "10.1234/test", "pmcid": "PMC456"},
                title="Title",
                journal="Journal",
                year=2023,
                oa=False,
                license=None,
                links={},
                collection_id="public",
                content=""
            )
        ]
        
        result = canonicalizer._merge_metadata(records)
        
        expected = RawRecord(
            source="europepmc",  # Higher priority source selected  
            ids={"pmid": "123", "doi": "10.1234/test", "pmcid": "PMC456"},  # All IDs merged
            title="Title",
            journal="Journal", 
            year=2023,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="",
            metadata={"pmid": "123", "doi": "10.1234/test", "pmcid": "PMC456"}
        )
        assert result == expected


class TestContentParsing:
    """Tests for _parse_content_sections private method"""
    
    def test_should_treat_all_content_as_abstract_when_any_content_provided(self, canonicalizer):
        """Test that canonicalizer treats all content as abstract (simplified approach)"""
        content = """Abstract: This is the abstract of the paper.
        
            Introduction: This is the introduction section.

            Methods: This describes the methodology.

            Results: These are the main findings.

            Discussion: This discusses the implications."""
        
        result = canonicalizer._parse_content_sections(content)
        
        expected = [
            {
                "name": "Abstract",
                "text": content.strip()
            }
        ]
        assert result == expected
    
    def test_should_return_abstract_only_when_unstructured_content(self, canonicalizer):
        """Test parsing of unstructured content"""
        content = "This is a simple abstract without section markers."
        
        result = canonicalizer._parse_content_sections(content)
        
        expected = [
            {
                "name": "Abstract",
                "text": "This is a simple abstract without section markers."
            }
        ]
        assert result == expected
    
    def test_should_return_empty_list_when_content_empty(self, canonicalizer):
        """Test parsing with empty content"""
        content = ""
        
        result = canonicalizer._parse_content_sections(content)
        
        expected = []
        assert result == expected
    
    def test_should_handle_multi_line_content_as_single_abstract(self, canonicalizer):
        """Test that multi-line content is preserved as single abstract section"""
        content = """This is the first line of content.

                This is the second paragraph with more details.

                And a final paragraph with conclusions."""
        
        result = canonicalizer._parse_content_sections(content)
        
        expected = [
            {
                "name": "Abstract",
                "text": content.strip()
            }
        ]
        assert result == expected


class TestBuildCorpusDoc:
    """Tests for _build_corpus_doc private method"""
    
    @pytest.mark.asyncio
    async def test_should_build_corpus_doc_with_pmid_only(self, canonicalizer):
        """Test CorpusDoc building with PMID only"""
        doc_id = "pmid:123"
        aliases = []
        merged_record = RawRecord(
            source="pubmed",
            ids={"pmid": "123"},
            title="Test Document",
            journal="Test Journal",
            year=2023,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="This is test content.",
            metadata={"pmid": "123", "authors": ["John Doe"]}
        )
        
        result = await canonicalizer._build_corpus_doc(doc_id, aliases, merged_record)
        
        expected = CorpusDoc(
            doc_id="pmid:123",
            aliases=[],
            source="pubmed",
            title="Test Document",
            journal="Test Journal",
            year=2023,
            authors=["John Doe"],
            oa=False,
            license=None,
            sections=[{"name": "Abstract", "text": "This is test content."}],
            quality_score=0.3,  # Base(0.2) + authors in metadata(0.1) = 0.3
            collection_id="public",
            access=AccessLevel.ABSTRACT_ONLY,
            pmid="123",
            pmcid=None,
            doi=None,
            lang="en"
        )
        # Handle floating-point precision for quality_score
        assert result.doc_id == expected.doc_id
        assert result.aliases == expected.aliases
        assert result.source == expected.source
        assert result.title == expected.title
        assert result.journal == expected.journal
        assert result.year == expected.year
        assert result.authors == expected.authors
        assert result.oa == expected.oa
        assert result.license == expected.license
        assert result.sections == expected.sections
        assert abs(result.quality_score - expected.quality_score) < 1e-10
        assert result.collection_id == expected.collection_id
        assert result.access == expected.access
        assert result.pmid == expected.pmid
        assert result.pmcid == expected.pmcid
        assert result.doi == expected.doi
        assert result.lang == expected.lang
    
    @pytest.mark.asyncio
    async def test_should_build_corpus_doc_with_all_ids_and_aliases(self, canonicalizer):
        """Test CorpusDoc building with DOI, PMID, PMCID and aliases"""
        doc_id = "doi:10.1234/test"
        aliases = ["pmid:123", "pmcid:PMC456"]
        merged_record = RawRecord(
            source="europepmc",
            ids={"doi": "10.1234/test", "pmid": "123", "pmcid": "PMC456"},
            title="Complete Test Document",
            journal="Nature",
            year=2023,
            oa=True,
            license="CC BY",
            links={},
            collection_id="premium",
            content="Multi-line content\n\nWith paragraphs.",
            metadata={
                "doi": "10.1234/test", 
                "pmid": "123", 
                "pmcid": "PMC456",
                "authors": ["Jane Smith", "Bob Johnson"],
                "language": "es"
            }
        )
        
        result = await canonicalizer._build_corpus_doc(doc_id, aliases, merged_record)
        
        expected = CorpusDoc(
            doc_id="doi:10.1234/test",
            aliases=["pmid:123", "pmcid:PMC456"],
            source="europepmc",
            title="Complete Test Document",
            journal="Nature",
            year=2023,
            authors=["Jane Smith", "Bob Johnson"],
            oa=True,
            license="CC BY",
            sections=[{"name": "Abstract", "text": "Multi-line content\n\nWith paragraphs."}],
            quality_score=0.3,  # Base(0.2) + authors in metadata(0.1) = 0.3
            collection_id="premium",
            access=AccessLevel.ABSTRACT_ONLY,  # Single section = abstract only
            pmid="123",
            pmcid="PMC456", 
            doi="10.1234/test",
            lang="es"
        )
        # Handle floating-point precision for quality_score
        assert result.doc_id == expected.doc_id
        assert result.aliases == expected.aliases
        assert result.source == expected.source
        assert result.title == expected.title
        assert result.journal == expected.journal
        assert result.year == expected.year
        assert result.authors == expected.authors
        assert result.oa == expected.oa
        assert result.license == expected.license
        assert result.sections == expected.sections
        assert abs(result.quality_score - expected.quality_score) < 1e-10
        assert result.collection_id == expected.collection_id
        assert result.access == expected.access
        assert result.pmid == expected.pmid
        assert result.pmcid == expected.pmcid
        assert result.doi == expected.doi
        assert result.lang == expected.lang
    
    @pytest.mark.asyncio
    async def test_should_handle_empty_content_and_minimal_metadata(self, canonicalizer):
        """Test CorpusDoc building with minimal data"""
        doc_id = "title:minimal document:2023:unknown"
        aliases = []
        merged_record = RawRecord(
            source="pdf_upload",
            ids={},
            title="",
            journal="",
            year=0,
            oa=False,
            license=None,
            links={},
            collection_id="public",
            content="",
            metadata={}
        )
        
        result = await canonicalizer._build_corpus_doc(doc_id, aliases, merged_record)
        
        expected = CorpusDoc(
            doc_id="title:minimal document:2023:unknown",
            aliases=[],
            source="pdf_upload",
            title="",
            journal="",
            year=0,
            authors=[],
            oa=False,
            license=None,
            sections=[],  # Empty content = empty sections
            quality_score=0.2,  # Base score only (no metadata fields match)
            collection_id="public",
            access=AccessLevel.ABSTRACT_ONLY,  # Default access level
            pmid=None,
            pmcid=None,
            doi=None,
            lang="en"
        )
        # Handle floating-point precision for quality_score
        assert result.doc_id == expected.doc_id
        assert result.aliases == expected.aliases
        assert result.source == expected.source
        assert result.title == expected.title
        assert result.journal == expected.journal
        assert result.year == expected.year
        assert result.authors == expected.authors
        assert result.oa == expected.oa
        assert result.license == expected.license
        assert result.sections == expected.sections
        assert abs(result.quality_score - expected.quality_score) < 1e-10
        assert result.collection_id == expected.collection_id
        assert result.access == expected.access
        assert result.pmid == expected.pmid
        assert result.pmcid == expected.pmcid
        assert result.doi == expected.doi
        assert result.lang == expected.lang


class TestCalculateQualityScore:
    """Tests for _calculate_quality_score private method"""
    
    def test_should_return_base_score_only_when_minimal_metadata(self, canonicalizer):
        """Test quality score calculation with minimal data"""
        sections = [{"name": "Abstract", "text": "Short content"}]
        metadata = {}
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        expected = 0.2  # Base score only
        assert result == expected
    
    def test_should_add_metadata_points_when_fields_present(self, canonicalizer):
        """Test quality score with various metadata fields"""
        sections = [{"name": "Abstract", "text": "Short content"}]
        metadata = {
            "title": "Test Title",
            "authors": ["Author 1", "Author 2"],
            "journal": "Test Journal",
            "year": 2023
        }
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        expected = 0.2 + 0.2 + 0.1 + 0.1 + 0.1  # Base + title + authors + journal + year = 0.7
        assert result == expected
    
    def test_should_add_structured_content_bonus_when_multiple_sections(self, canonicalizer):
        """Test quality score with structured content"""
        sections = [
            {"name": "Abstract", "text": "Abstract content"},
            {"name": "Introduction", "text": "Intro content"}
        ]
        metadata = {"authors": ["Author"]}
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        expected = 0.2 + 0.1 + 0.2  # Base + authors + structured content = 0.5
        assert result == expected
    
    def test_should_add_substantial_content_bonus_when_long_text(self, canonicalizer):
        """Test quality score with substantial content (>200 chars)"""
        long_text = "A" * 250  # 250 characters
        sections = [{"name": "Abstract", "text": long_text}]
        metadata = {"title": "Test"}
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        expected = 0.2 + 0.2 + 0.1  # Base + title + substantial content = 0.1
        assert result == expected
    
    def test_should_cap_at_max_score_of_1_0(self, canonicalizer):
        """Test quality score caps at 1.0"""
        long_text = "A" * 250
        sections = [
            {"name": "Abstract", "text": long_text},
            {"name": "Introduction", "text": "Another section"},
            {"name": "Methods", "text": "Yet another section"}
        ]
        metadata = {
            "title": "Complete Title",
            "authors": ["Author 1", "Author 2"],
            "journal": "Top Journal",
            "year": 2023
        }
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        # Base(0.2) + title(0.2) + authors(0.1) + journal(0.1) + year(0.1) + structured(0.2) + substantial(0.1) = 1.0
        expected = 1.0
        assert abs(result - expected) < 1e-10  # Handle floating-point precision
    
    def test_should_handle_empty_sections_list(self, canonicalizer):
        """Test quality score with empty sections"""
        sections = []
        metadata = {"authors": ["Author"]}
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        expected = 0.2 + 0.1  # Base + authors = 0.3
        assert result == expected
    
    def test_should_ignore_non_metadata_fields(self, canonicalizer):
        """Test that only specific metadata fields contribute to score"""
        sections = [{"name": "Abstract", "text": "Content"}]
        metadata = {
            "title": "Test Title",
            "authors": ["Author"],
            "random_field": "Should be ignored",
            "another_field": 42
        }
        
        result = canonicalizer._calculate_quality_score(sections, metadata)
        
        expected = 0.2 + 0.2 + 0.1  # Base + title + authors = 0.5
        assert result == expected


class TestCanonicalizeWorkflow:
    """Tests for canonicalize main public method"""
    
    @pytest.mark.asyncio
    async def test_should_return_empty_results_when_empty_input_list(self, canonicalizer):
        """Test canonicalization with empty input"""
        raw_documents = []
        
        docs, result = await canonicalizer.canonicalize(raw_documents)
        
        expected_docs = []
        expected_result = DeduplicationResult(
            input_count=0,
            canonical_count=0,
            duplicates_removed=0,
            merge_operations=[],
            id_mappings={}
        )
        
        assert docs == expected_docs
        assert result == expected_result
    
    @pytest.mark.asyncio
    async def test_should_throw_error_when_null_input(self, canonicalizer):
        """Test canonicalization with None input"""
        with pytest.raises(InvalidDocumentError, match="raw_documents cannot be None"):
            await canonicalizer.canonicalize(None)
    
    @pytest.mark.asyncio
    async def test_should_create_single_document_when_one_valid_document(self, canonicalizer):
        """Test canonicalization with single document"""
        raw_documents = [
            RawDocument(
                source_type=SourceType.PUBMED,
                source_id="pmid:123",
                content="Abstract: Test content",
                metadata={
                    "title": "Test Document",
                    "journal": "Test Journal",
                    "year": 2023,
                    "pmid": "123"
                }
            )
        ]
        
        docs, result = await canonicalizer.canonicalize(raw_documents)
        
        expected_docs = [
            CorpusDoc(
                doc_id="pmid:123",
                aliases=[],
                source="pubmed",
                title="Test Document",
                journal="Test Journal", 
                year=2023,
                authors=[],
                oa=False,
                license=None,
                sections=[{"name": "Abstract", "text": "Abstract: Test content"}],
                quality_score=0.6,  # Will need to verify this calculation
                collection_id="public",
                access=AccessLevel.ABSTRACT_ONLY,
                pmid="123",
                pmcid=None,
                doi=None,
                lang="en"
            )
        ]
        
        expected_result = DeduplicationResult(
            input_count=1,
            canonical_count=1,
            duplicates_removed=0,
            merge_operations=[],
            id_mappings={"pmid:123": "pmid:123"}
        )
        
        assert docs == expected_docs
        assert result == expected_result
    
    @pytest.mark.asyncio
    async def test_should_merge_duplicates_when_shared_pmid(self, canonicalizer_with_mock_union_find):
        """Test document merging with mocked UnionFind"""
        # Configure mock to simulate clustering
        mock_uf = canonicalizer_with_mock_union_find.union_find
        mock_uf.get_clusters.return_value = {
            "pmid:123": {"pmid:123", "pmcid:PMC456"}  # Single cluster with merged IDs
        }
        
        raw_documents = [
            RawDocument(
                source_type=SourceType.PUBMED,
                source_id="pmid:123",
                content="Abstract: PubMed content",
                metadata={"title": "PubMed Title", "pmid": "123"}
            ),
            RawDocument(
                source_type=SourceType.EUROPEPMC,
                source_id="pmc:456",
                content="Abstract: EuropePMC content",
                metadata={"title": "EuropePMC Title", "pmid": "123", "pmcid": "PMC456"}
            )
        ]
        
        docs, result = await canonicalizer_with_mock_union_find.canonicalize(raw_documents)
        
        expected_docs = [
            CorpusDoc(
                doc_id="pmcid:PMC456",  # Highest priority ID selected (doi > pmcid > pmid)
                aliases=["pmid:123"],  # Other IDs become aliases
                source="europepmc",  # Highest priority source (europepmc > pubmed)
                title="EuropePMC Title",  # From highest priority source
                journal="",
                year=0,
                authors=[],
                oa=False,
                license=None,
                sections=[{"name": "Abstract", "text": "Abstract: EuropePMC content"}],
                quality_score=0.4,  # Will need to verify this calculation
                collection_id="public",
                access=AccessLevel.ABSTRACT_ONLY,
                pmid="123",
                pmcid="PMC456",
                doi=None,
                lang="en"
            )
        ]
        
        expected_result = DeduplicationResult(
            input_count=2,
            canonical_count=1,
            duplicates_removed=1,
            merge_operations=[{
                "canonical_id": "pmcid:PMC456",
                "source_docs": ["pubmed:123", "europepmc:PMC456"],  # Format: source:first_id_value
                "merge_strategy": "union_find_priority"
            }],
            id_mappings={
                "pmid:123": "pmcid:PMC456",
                "pmc:456": "pmcid:PMC456"
            }
        )
        
        assert docs == expected_docs
        assert result == expected_result
        
        # Verify mock was called
        assert mock_uf.union.called


class TestGoldenCanonicalizer:
    """Golden dataset tests using real PubMed data for end-to-end validation"""
    
    @pytest.mark.asyncio
    async def test_should_canonicalize_real_pubmed_dataset(self, canonicalizer, real_pubmed_data):
        """Test canonicalization with 20 real PubMed records from lung cancer research"""
        # Execute canonicalization
        docs, result = await canonicalizer.canonicalize(real_pubmed_data)
        
        # High-level assertions - all records should be unique (no duplicates)
        assert len(real_pubmed_data) == 20, "Should have 20 input records"
        assert len(docs) == 20, "Should produce 20 canonical documents (no duplicates expected)"
        assert result.input_count == 20
        assert result.canonical_count == 20
        assert result.duplicates_removed == 0
        assert len(result.merge_operations) == 0, "No merge operations expected for unique dataset"
        
        # ID validation - ensure proper normalization and priority
        pmid_count = sum(1 for doc in docs if doc.pmid)
        doi_count = sum(1 for doc in docs if doc.doi)
        
        assert pmid_count == 20, "All records should have PMIDs"
        assert doi_count > 0, "Some records should have DOIs based on real data"
        print(f"Records with DOI: {doi_count}/20, Records with PMID: {pmid_count}/20")
        
        # Verify ID priority selection (DOI > PMCID > PMID)
        doi_canonical_count = sum(1 for doc in docs if doc.doc_id.startswith('doi:'))
        pmid_canonical_count = sum(1 for doc in docs if doc.doc_id.startswith('pmid:'))
        
        print(f"DOI as canonical: {doi_canonical_count}, PMID as canonical: {pmid_canonical_count}")
        assert doi_canonical_count + pmid_canonical_count == 20, "All should have either DOI or PMID as canonical"
        
        # Quality score distribution validation
        quality_scores = [doc.quality_score for doc in docs]
        assert all(0.2 <= score <= 1.0 for score in quality_scores), "Quality scores should be in valid range"
        assert len(set(quality_scores)) > 1, "Quality scores should vary based on metadata completeness"
        
        min_score = min(quality_scores)
        max_score = max(quality_scores)
        avg_score = sum(quality_scores) / len(quality_scores)
        print(f"Quality scores - Min: {min_score:.2f}, Max: {max_score:.2f}, Avg: {avg_score:.2f}")
        
        # Content validation - records with content should have sections
        # Note: Some real records may have null abstracts
        docs_with_content = sum(1 for doc in docs if doc.sections and len(doc.sections) > 0)
        docs_with_empty_content = sum(1 for doc in docs if not doc.sections or len(doc.sections) == 0)
        print(f"Documents with content sections: {docs_with_content}/20, Empty content: {docs_with_empty_content}/20")
        
        # Metadata preservation validation
        for i, doc in enumerate(docs):
            assert doc.title, f"Document {i} should have title"
            assert doc.journal, f"Document {i} should have journal"
            assert doc.year >= 2024, f"Document {i} should have valid year (real data is 2025)"
            assert doc.source == "pubmed", f"Document {i} should have correct source"
            assert doc.collection_id == "public", f"Document {i} should have default collection_id"
        
        # ID mappings validation
        assert len(result.id_mappings) == 20, "Should have ID mapping for each input document"
        
        # Verify all input source_ids are mapped
        input_source_ids = {doc.source_id for doc in real_pubmed_data}
        mapped_source_ids = set(result.id_mappings.keys())
        assert input_source_ids == mapped_source_ids, "All input source_ids should be in mappings"
        
        # Verify all canonical IDs exist in the output documents
        canonical_ids = {doc.doc_id for doc in docs}
        mapped_canonical_ids = set(result.id_mappings.values())
        assert mapped_canonical_ids.issubset(canonical_ids), "All mapped canonical IDs should exist in output"
        
        print(f"✅ Golden dataset test passed: {len(docs)} documents canonicalized successfully")
    
    @pytest.mark.asyncio 
    async def test_should_handle_real_data_edge_cases(self, canonicalizer, real_pubmed_data):
        """Test specific edge cases present in real data"""
        docs, result = await canonicalizer.canonicalize(real_pubmed_data)
        
        # Test records with both DOI and PMID - DOI should be canonical
        both_doi_pmid = [doc for doc in docs if doc.doi and doc.pmid and doc.doc_id.startswith('doi:')]
        print(f"Records with both DOI+PMID where DOI is canonical: {len(both_doi_pmid)}")
        
        # Test records with only PMID - PMID should be canonical  
        only_pmid = [doc for doc in docs if doc.pmid and not doc.doi and doc.doc_id.startswith('pmid:')]
        print(f"Records with only PMID as canonical: {len(only_pmid)}")
        
        # Verify no title fingerprints needed (all should have standard IDs)
        title_fingerprints = [doc for doc in docs if doc.doc_id.startswith('title:')]
        assert len(title_fingerprints) == 0, "No title fingerprints expected with real PubMed data"
        
        # Test author handling (real data has null authors)
        docs_with_authors = [doc for doc in docs if doc.authors]
        print(f"Documents with author data: {len(docs_with_authors)}/20")
        # Note: Real data may have null authors, which is expected
        
    def test_should_load_real_data_successfully(self, real_pubmed_data):
        """Validate that real data loading works correctly"""
        assert len(real_pubmed_data) == 20, "Should load exactly 20 records"
        
        # Validate data structure
        docs_with_content = 0
        for i, doc in enumerate(real_pubmed_data):
            assert isinstance(doc, RawDocument), f"Record {i} should be RawDocument instance"
            assert doc.source_type == SourceType.PUBMED, f"Record {i} should be PUBMED source"
            assert doc.source_id, f"Record {i} should have source_id"
            assert doc.content is not None, f"Record {i} should have content (even if empty string)"
            assert doc.metadata.get("title"), f"Record {i} should have title in metadata"
            
            if doc.content.strip():
                docs_with_content += 1
        
        print(f"Records with non-empty content: {docs_with_content}/20")
            
        print(f"✅ Real data validation passed: {len(real_pubmed_data)} records loaded correctly")