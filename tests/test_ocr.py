import app.core.ingestion as ingestion_module
from tests.conftest import poll_until_terminal


async def test_ocr_fallback_used_for_textless_page(client, blank_pdf_bytes, monkeypatch):
    calls = []

    def fake_ocr(file_path, page_number):
        calls.append(page_number)
        return "OCR-EXTRACTED-TEXT-BETA-7"

    monkeypatch.setattr(ingestion_module, "ocr_pdf_page", fake_ocr)

    files = {"file": ("blank.pdf", blank_pdf_bytes, "application/pdf")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 202
    document_id = r.json()["document_id"]
    doc = await poll_until_terminal(client, document_id)
    assert doc["status"] == "ready"
    assert doc["chunk_count"] > 0
    assert calls == [0]

    r = await client.post(
        "/query", json={"question": "anything", "document_id": document_id}
    )
    assert r.status_code == 200
    sources = r.json()["sources"]
    assert any("OCR-EXTRACTED-TEXT-BETA-7" in s["content"] for s in sources)


async def test_ocr_not_used_when_text_layer_present(client, sample_pdf_bytes, monkeypatch):
    calls = []

    def spy_ocr(file_path, page_number):
        calls.append(page_number)
        return "should-not-be-used"

    monkeypatch.setattr(ingestion_module, "ocr_pdf_page", spy_ocr)

    files = {"file": ("sample.pdf", sample_pdf_bytes, "application/pdf")}
    r = await client.post("/documents", files=files)
    assert r.status_code == 202
    document_id = r.json()["document_id"]
    doc = await poll_until_terminal(client, document_id)
    assert doc["status"] == "ready"
    assert calls == []
