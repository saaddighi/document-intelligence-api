"""Shared fixtures. Env vars must be set before any `app.*` import, since
app.config.Settings() and app.models.db's engine are built at import time."""
import asyncio
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path

import pytest
import pytest_asyncio

_TEST_ROOT = Path(tempfile.mkdtemp(prefix="doc_intel_pytest_"))
os.environ["POSTGRES_URL"] = f"sqlite+aiosqlite:///{_TEST_ROOT / 'test.db'}"
os.environ["QDRANT_LOCAL_PATH"] = str(_TEST_ROOT / "qdrant_data")
os.environ["SMOKE_MOCK"] = "true"
os.environ["RATE_LIMIT_ENABLED"] = "false"

import fitz  # PyMuPDF
from httpx import ASGITransport, AsyncClient

import app.core.vectorstore as vectorstore_module
from app.config import settings
from app.main import app
from app.models.db import AsyncSessionLocal, Document, engine, init_db


def _build_sample_pdf() -> bytes:
    """A real, spec-compliant one-page PDF with a text layer. Built with PyMuPDF
    rather than hand-rolled bytes: an earlier hand-rolled version had a stream
    /Length that didn't match its actual content, which intermittently triggered
    a MemoryError deep in pypdf's stream-recovery fallback."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 92), "SECRET-CODE-ALPHA-42", fontsize=24, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def _build_blank_pdf() -> bytes:
    """A real one-page PDF with no text content, to exercise the OCR fallback path."""
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    data = doc.tobytes()
    doc.close()
    return data


SAMPLE_PDF_BYTES = _build_sample_pdf()
CORRUPT_PDF_BYTES = b"this-is-not-a-pdf-file-just-plain-garbage-bytes"
BLANK_PDF_BYTES = _build_blank_pdf()

POLL_INTERVAL = 0.25
POLL_TIMEOUT = 15.0


@pytest.fixture(scope="session", autouse=True)
def _session_backing_services():
    asyncio.run(init_db())
    yield
    if vectorstore_module._client is not None:
        try:
            vectorstore_module._client.close()
        except Exception:
            pass
    asyncio.run(engine.dispose())
    shutil.rmtree(_TEST_ROOT, ignore_errors=True)


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", timeout=30.0
    ) as ac:
        yield ac


@pytest.fixture(scope="session")
def sample_pdf_bytes() -> bytes:
    return SAMPLE_PDF_BYTES


@pytest.fixture(scope="session")
def corrupt_pdf_bytes() -> bytes:
    return CORRUPT_PDF_BYTES


@pytest.fixture(scope="session")
def blank_pdf_bytes() -> bytes:
    return BLANK_PDF_BYTES


async def poll_until_terminal(client, document_id, timeout=POLL_TIMEOUT, interval=POLL_INTERVAL):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = await client.get(f"/documents/{document_id}")
        doc = r.json()
        if doc["status"] in ("ready", "failed"):
            return doc
        await asyncio.sleep(interval)
    pytest.fail(f"Timed out waiting for document {document_id} to leave 'processing'")


@pytest_asyncio.fixture
async def uploaded_ready_document(client, sample_pdf_bytes):
    files = {"file": ("sample.pdf", sample_pdf_bytes, "application/pdf")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 202
    document_id = r.json()["document_id"]
    doc = await poll_until_terminal(client, document_id)
    assert doc["status"] == "ready", f"ingestion did not succeed: {doc}"
    return doc


@pytest_asyncio.fixture
async def make_document():
    async def _make(status="ready", chunk_count=0, filename="doc.pdf"):
        doc_id = str(uuid.uuid4())
        async with AsyncSessionLocal() as session:
            session.add(Document(id=doc_id, filename=filename, status=status, chunk_count=chunk_count))
            await session.commit()
        return doc_id

    return _make
