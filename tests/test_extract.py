import uuid


async def test_extract_ready_document_returns_requested_fields(client, uploaded_ready_document):
    document_id = uploaded_ready_document["document_id"]
    r = await client.post(
        f"/documents/{document_id}/extract",
        json={"fields": ["secret_code", "author"]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["document_id"] == document_id
    assert body["data"] == {"secret_code": "MOCK_VALUE", "author": "MOCK_VALUE"}


async def test_extract_empty_fields_returns_400(client, uploaded_ready_document):
    document_id = uploaded_ready_document["document_id"]
    r = await client.post(f"/documents/{document_id}/extract", json={"fields": []})
    assert r.status_code == 400


async def test_extract_unknown_document_returns_404(client):
    r = await client.post(
        f"/documents/{uuid.uuid4()}/extract", json={"fields": ["a"]}
    )
    assert r.status_code == 404


async def test_extract_processing_document_returns_409(client, make_document):
    document_id = await make_document(status="processing")
    r = await client.post(
        f"/documents/{document_id}/extract", json={"fields": ["a"]}
    )
    assert r.status_code == 409


async def test_extract_failed_document_returns_422(client, make_document):
    document_id = await make_document(status="failed")
    r = await client.post(
        f"/documents/{document_id}/extract", json={"fields": ["a"]}
    )
    assert r.status_code == 422
