import uuid

from tests.conftest import poll_until_terminal


async def test_upload_valid_pdf_returns_202_then_becomes_ready(client, sample_pdf_bytes):
    files = {"file": ("sample.pdf", sample_pdf_bytes, "application/pdf")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "processing"
    assert body["document_id"]
    doc = await poll_until_terminal(client, body["document_id"])
    assert doc["status"] == "ready"
    assert doc["chunk_count"] > 0


async def test_upload_non_pdf_extension_returns_400(client):
    files = {"file": ("notes.txt", b"hello world", "text/plain")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 400


async def test_upload_empty_pdf_returns_400(client):
    files = {"file": ("empty.pdf", b"", "application/pdf")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 400


async def test_upload_corrupt_pdf_content_marks_document_failed(client, corrupt_pdf_bytes):
    files = {"file": ("corrupt.pdf", corrupt_pdf_bytes, "application/pdf")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 202
    document_id = r.json()["document_id"]
    doc = await poll_until_terminal(client, document_id)
    assert doc["status"] == "failed"
    assert doc["chunk_count"] == 0


async def test_get_unknown_document_returns_404(client):
    r = await client.get(f"/documents/{uuid.uuid4()}")
    assert r.status_code == 404


async def test_get_document_returns_expected_fields(client, uploaded_ready_document):
    r = await client.get(f"/documents/{uploaded_ready_document['document_id']}")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["filename"] == "sample.pdf"


async def test_list_documents_includes_uploaded_document(client, uploaded_ready_document):
    r = await client.get("/documents")
    assert r.status_code == 200
    ids = [d["document_id"] for d in r.json()]
    assert uploaded_ready_document["document_id"] in ids
