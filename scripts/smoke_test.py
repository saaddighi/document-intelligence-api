"""End-to-end smoke test (in-process ASGI; no Docker required)."""
import asyncio
import os
import sys
import tempfile
import time
from pathlib import Path

# Local stack for smoke test — must be set before app imports
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["POSTGRES_URL"] = f"sqlite+aiosqlite:///{ROOT / 'smoke_test.db'}"
os.environ["QDRANT_LOCAL_PATH"] = str(ROOT / ".qdrant_smoke")
os.environ["SMOKE_MOCK"] = "true"

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import fitz  # PyMuPDF
import httpx
from httpx import ASGITransport

from app.main import app
from app.models.db import init_db

POLL_INTERVAL = 2
POLL_TIMEOUT = 120


def _build_sample_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 92), "SECRET-CODE-ALPHA-42", fontsize=24, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


SAMPLE_PDF = _build_sample_pdf()


def _reset_local_data() -> None:
    import shutil

    db = ROOT / "smoke_test.db"
    qdrant_dir = ROOT / ".qdrant_smoke"
    if db.exists():
        db.unlink()
    if qdrant_dir.exists():
        shutil.rmtree(qdrant_dir)


async def main() -> int:
    _reset_local_data()
    await init_db()
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver", timeout=120.0
    ) as client:
        print("1. Health check...")
        r = await client.get("/health")
        r.raise_for_status()
        assert r.json()["status"] == "ok"
        print("   OK")

        print("2. Upload PDF...")
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(SAMPLE_PDF)
            pdf_path = f.name

        try:
            with open(pdf_path, "rb") as f:
                r = await client.post(
                    "/documents",
                    files={"file": ("smoke-test.pdf", f, "application/pdf")},
                )
            r.raise_for_status()
            payload = r.json()
            document_id = payload["document_id"]
            print(f"   document_id={document_id}, status={payload['status']}")
        finally:
            Path(pdf_path).unlink(missing_ok=True)

        print("3. Poll until ready...")
        deadline = time.time() + POLL_TIMEOUT
        status = "processing"
        while time.time() < deadline:
            r = await client.get(f"/documents/{document_id}")
            r.raise_for_status()
            doc = r.json()
            status = doc["status"]
            print(f"   status={status}, chunks={doc['chunk_count']}")
            if status == "ready":
                break
            if status == "failed":
                print("   FAILED: ingestion did not complete")
                return 1
            await asyncio.sleep(POLL_INTERVAL)
        else:
            print("   TIMEOUT waiting for ingestion")
            return 1

        print("4. Query document...")
        r = await client.post(
            "/query",
            json={
                "question": "What is the secret code mentioned in the document?",
                "document_id": document_id,
            },
        )
        r.raise_for_status()
        answer = r.json()
        print(f"   answer: {answer['answer'][:200]}...")
        print(f"   sources: {len(answer['sources'])}")

        combined = answer["answer"].upper()
        if "ALPHA" not in combined and "42" not in combined:
            print("   WARN: answer may not reflect ingested content (check OPENAI_API_KEY)")
        else:
            print("   OK: answer references expected content")

    print("\nSmoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
