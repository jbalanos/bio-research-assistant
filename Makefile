.PHONY: up down build api shell fmt lint test migrate demo install

install:
	pip install -e ".[dev]"

build:
	docker-compose build

up:
	docker-compose up -d

down:
	docker-compose down -v

api:
	uvicorn bra.api.main:app --reload --app-dir src

fmt:
	ruff check --fix .
	ruff format .

lint:
	ruff check .
	mypy src

test:
	pytest -q

migrate:
	alembic upgrade head

demo:
	python scripts/demo_walkthrough.py

demo-ingestion:
	python scripts/demo_ingestion.py

logs:
	docker-compose logs -f api

db-shell:
	docker-compose exec postgres psql -U bra -d bra

health:
	curl -s http://localhost:8000/health/ | python -m json.tool

test-cli:
	bra ingest connect --source pubmed --query "test query" --max 5
