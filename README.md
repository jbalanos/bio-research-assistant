# Bio Research Assistant — PoC I1

Deterministic, grounded biomedical question-answering system that generates reports with 100% citation coverage.

## 🚀 Quick Start

### Prerequisites
- Docker and Docker Compose
- Python 3.11+
- Make (optional, for convenience commands)

### Setup & Run
```bash
# 1. Clone and enter the project
cd bio-research-assistant

# 2. Build and start services
make build
make up

# 3. Run database migrations
make migrate

# 4. Test the API
make health

# 5. Submit a biomedical question
curl -X POST http://localhost:8000/api/v1/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the role of BRCA1 in breast cancer?"}'

# 6. Check run status (use run_id from step 5)
curl http://localhost:8000/api/v1/runs/{run_id}/status

# 7. Get results when completed
curl http://localhost:8000/api/v1/runs/{run_id}
```

### Demo Mode (Without Docker)
```bash
# Install dependencies locally
make install

# Run the walking skeleton demo
make demo
```

## 🏗️ Architecture

The system implements a 7-stage deterministic pipeline:

1. **Planner** - Query normalization and planning
2. **Retriever** - PubMed search + document fetching  
3. **Parser** - Text extraction and passage creation
4. **Ranker** - BM25 scoring and passage ranking
5. **Extractor** - Evidence span extraction
6. **Synthesizer** - Grounded claim generation with citation tokens
7. **Critic** - Citation validation and confidence scoring
8. **Reporter** - JSON/Markdown report generation

## 📊 Key Features

- ✅ **100% Grounded Claims**: Every claim sentence contains verified citation tokens
- ✅ **Deterministic Output**: Same query → same JSON report (with version control)
- ✅ **Evidence Tracking**: Character-offset precision for all quotes
- ✅ **Sample Data**: Includes hardcoded biomedical literature (BRCA1, p53 topics)
- ✅ **RESTful API**: FastAPI with OpenAPI documentation
- ✅ **Observability**: Complete execution manifests with stage metrics

## 🔧 Development

```bash
make fmt     # Format code with ruff
make lint    # Type checking and linting
make test    # Run tests
make logs    # View API logs
make db-shell # Connect to database
```

## 📋 API Endpoints

- `GET /health/` - Health check
- `POST /api/v1/ask` - Submit biomedical question
- `GET /api/v1/runs/{run_id}/status` - Check processing status  
- `GET /api/v1/runs/{run_id}` - Get complete results

## 📄 License

MIT License - See LICENSE file for details.
