import uuid


async def test_summarize_ready_document_returns_summary(client, uploaded_ready_document):
    document_id = uploaded_ready_document["document_id"]
    r = await client.post(f"/documents/{document_id}/summarize")
    assert r.status_code == 200
    body = r.json()
    assert body["document_id"] == document_id
    assert "SECRET-CODE-ALPHA-42" in body["summary"]


async def test_summarize_unknown_document_returns_404(client):
    r = await client.post(f"/documents/{uuid.uuid4()}/summarize")
    assert r.status_code == 404


async def test_summarize_processing_document_returns_409(client, make_document):
    document_id = await make_document(status="processing")
    r = await client.post(f"/documents/{document_id}/summarize")
    assert r.status_code == 409


async def test_summarize_failed_document_returns_422(client, make_document):
    document_id = await make_document(status="failed")
    r = await client.post(f"/documents/{document_id}/summarize")
    assert r.status_code == 422
