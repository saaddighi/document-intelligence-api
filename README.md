# Document Intelligence API

A FastAPI backend for uploading PDFs and asking natural-language questions about
them — a retrieval-augmented generation (RAG) pipeline with LLM-powered
summarization and structured data extraction on top, plus OCR fallback for
scanned/image-only PDFs.

**Stack:** FastAPI · async SQLAlchemy + Alembic · Qdrant (vector search) ·
LangChain · Groq (LLM) · OpenAI or local `sentence-transformers` (embeddings) ·
Tesseract (OCR)

Built to cover the full pipeline plus the parts demo projects usually skip: a
real test suite (25 tests, hermetic, ~95% coverage), Alembic migrations
instead of implicit schema creation, and per-IP rate limiting.

## Setup

1. Copy `.env.example` to `.env` and set a valid `GROQ_API_KEY` (starts with `gsk_...`).
   - If you keep the default OpenAI embeddings, also set `OPENAI_API_KEY` (starts with `sk-...`).
     Or set `EMBEDDING_PROVIDER=local` to use a local `sentence-transformers` model instead (no API key/cost).
2. Start everything (Postgres, Qdrant, and the API itself — builds the API image on first run, applies migrations automatically):

```bash
docker compose up -d --build
```

The API is then live at `http://localhost:8000`, with interactive docs (Swagger UI) at `http://localhost:8000/docs`.

### Running the API locally instead of in Docker

Useful for active development (auto-reload). Still needs Postgres + Qdrant, so
start just those via Docker first:

```bash
docker compose up -d postgres qdrant
python -m pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload
```

## Example usage

```bash
# Upload a PDF (returns immediately with a document_id; ingestion runs in the background)
curl -F "file=@invoice.pdf" http://localhost:8000/documents
# {"document_id": "...", "status": "processing", "message": "Document accepted for ingestion"}

# Poll until ingestion finishes
curl http://localhost:8000/documents/<document_id>
# {"document_id": "...", "filename": "invoice.pdf", "status": "ready", "chunk_count": 3, ...}

# Ask a question about it
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the total amount?", "document_id": "<document_id>"}'

# Summarize it
curl -X POST http://localhost:8000/documents/<document_id>/summarize

# Extract specific fields as structured data
curl -X POST http://localhost:8000/documents/<document_id>/extract \
  -H "Content-Type: application/json" \
  -d '{"fields": ["invoice_number", "total_amount", "vendor"]}'
```

## Database migrations

Schema changes are managed with [Alembic](https://alembic.sqlalchemy.org/), not
`create_all` — the app no longer creates/updates tables on startup, so migrations
must be applied explicitly.

- New environment / fresh database: `alembic upgrade head`
- Already have a `documents` table from before migrations existed (e.g. an older
  checkout): `alembic stamp head` marks it as current without re-running DDL.
- After changing a model in `app/models/db.py`: `alembic revision --autogenerate -m "..."`
  to generate a migration, review the generated file, then `alembic upgrade head`.

Migrations read the DB URL from `.env` (`POSTGRES_URL`) via `app/config.py` —
no separate Alembic-specific connection config needed. Tests and
`scripts/smoke_test.py` are unaffected: they use ephemeral SQLite databases set
up via `create_all` for speed, independent of Alembic. The Docker `api` service
runs `alembic upgrade head` automatically on container start (see `Dockerfile`'s
`CMD`) — the manual step above is only needed when running the API outside Docker.

## OCR (scanned PDFs)

Pages with little or no extractable text (scans, image-only PDFs) automatically fall
back to OCR via [Tesseract](https://github.com/tesseract-ocr/tesseract). The Docker
image installs it automatically. Running outside Docker needs it installed separately
(it's not pip-installable):

- Windows: install from the [UB-Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki), then either add it to `PATH` or set `TESSERACT_CMD` in `.env` to the full path of `tesseract.exe`.
- Linux: `apt install tesseract-ocr`. macOS: `brew install tesseract`.

Relevant settings (`.env`): `OCR_ENABLED` (default `true`), `OCR_MIN_TEXT_LENGTH`
(default `20`, chars below which a page is treated as scanned), `OCR_DPI` (default
`200`, render resolution), `TESSERACT_CMD` (override if not on `PATH`).

## Rate limiting

`POST /documents`, `/query`, `/documents/{id}/summarize`, and `/documents/{id}/extract`
are rate-limited per client IP (via [slowapi](https://github.com/laurentS/slowapi)),
since these trigger real embedding/LLM calls. Configurable via `.env`:
`RATE_LIMIT_ENABLED` (default `true`) and `RATE_LIMIT` (default `20/minute`, any
[limits](https://limits.readthedocs.io/en/stable/quickstart.html#rate-limit-string-notation)-style string). Exceeding it returns `429`. No authentication is implemented — this API is intended for trusted/internal deployments.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/documents` | Upload PDF (202, background ingest) |
| GET | `/documents` | List documents |
| GET | `/documents/{id}` | Document status |
| POST | `/documents/{id}/summarize` | Summarize a ready document |
| POST | `/documents/{id}/extract` | Extract requested fields (`fields: string[]`) as structured data |
| POST | `/query` | Ask a question (`document_id` optional) |

## Running tests

Install dependencies (includes pytest, pytest-asyncio, pytest-cov), then run:

```bash
python -m pip install -r requirements.txt
pytest
```

The suite is fully hermetic: it overrides `POSTGRES_URL` (SQLite in a temp dir),
`QDRANT_LOCAL_PATH` (embedded Qdrant in a temp dir), and `SMOKE_MOCK=true`
(fake embeddings/LLM) before importing the app, so it needs no `.env`, no
Docker, and no real API keys. For coverage, run
`pytest --cov=app --cov-report=term-missing`.

## Smoke test

Runs in-process with local SQLite + file Qdrant (no Docker required):

```bash
python scripts/smoke_test.py
```

Uses `SMOKE_MOCK=true` for fake embeddings/LLM. For a real OpenAI run, use Docker + a valid key and call the API normally.
