# Test Data for Canonicalizer

This directory contains golden dataset files for testing the DocumentIdCanonicalizer.

## Files

- `pubmed/golden_dataset.ndjson` - 20 real PubMed records for lung cancer research
- `pubmed/golden_dataset_manifest.json` - Connector run metadata

## Usage

The golden dataset is used by `TestGoldenCanonicalizer` to validate end-to-end canonicalization with real-world data variations including:

- Records with both DOI and PMID
- Records with only PMID  
- Null/empty abstracts
- Author objects with null family/given names
- Various metadata completeness levels

## Data Source

Original data from PubMed connector run on 2025-09-11 for query:
`(cancer) AND (lung cancer) AND (small cell lung cancer) AND (osimertinib OR resistance OR refractory OR drug resistance)`

Stats: 20 records fetched from 200 total results, publication date filter: 2024-01-01+