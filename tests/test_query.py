import uuid


async def test_query_known_document_returns_expected_canned_answer(client, uploaded_ready_document):
    r = await client.post(
        "/query",
        json={
            "question": "What is the secret code?",
            "document_id": uploaded_ready_document["document_id"],
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert "SECRET-CODE-ALPHA-42" in body["answer"]
    assert len(body["sources"]) > 0


async def test_query_without_document_id_searches_all_documents(client, uploaded_ready_document):
    r = await client.post("/query", json={"question": "What is the secret code?"})
    assert r.status_code == 200
    assert "SECRET-CODE-ALPHA-42" in r.json()["answer"]


async def test_query_unknown_document_returns_404(client):
    r = await client.post(
        "/query", json={"question": "anything", "document_id": str(uuid.uuid4())}
    )
    assert r.status_code == 404


async def test_query_processing_document_returns_409(client, make_document):
    document_id = await make_document(status="processing")
    r = await client.post(
        "/query", json={"question": "anything", "document_id": document_id}
    )
    assert r.status_code == 409


async def test_query_failed_document_returns_422(client, make_document):
    document_id = await make_document(status="failed")
    r = await client.post(
        "/query", json={"question": "anything", "document_id": document_id}
    )
    assert r.status_code == 422
