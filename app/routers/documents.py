import logging
import os
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, UploadFile
from sqlalchemy import select

from app.core.extraction import extract_fields
from app.core.ingestion import ingest_document
from app.core.rate_limit import dynamic_rate_limit, limiter
from app.core.summarization import summarize_document
from app.models.db import AsyncSessionLocal, Document
from app.models.schemas import (
    DocumentResponse,
    DocumentUploadResponse,
    ExtractionRequest,
    ExtractionResponse,
    SummaryResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


def _to_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        document_id=doc.id,
        filename=doc.filename,
        status=doc.status,
        chunk_count=doc.chunk_count,
        created_at=doc.created_at,
    )


async def _get_document_or_404(document_id: str) -> Document:
    async with AsyncSessionLocal() as session:
        doc = await session.get(Document, document_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found")
        return doc


async def get_ready_document(document_id: str) -> Document:
    doc = await _get_document_or_404(document_id)
    if doc.status == "processing":
        raise HTTPException(status_code=409, detail="Document is still processing")
    if doc.status == "failed":
        raise HTTPException(status_code=422, detail="Document ingestion failed")
    return doc


async def _ingest_and_cleanup(file_path: str, document_id: str, filename: str) -> None:
    try:
        await ingest_document(file_path, document_id, filename)
    except Exception:
        logger.exception("Background ingestion failed for %s", document_id)
    finally:
        Path(file_path).unlink(missing_ok=True)


@router.post("", response_model=DocumentUploadResponse, status_code=202)
@limiter.limit(dynamic_rate_limit)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile,
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    document_id = str(uuid.uuid4())
    suffix = Path(file.filename).suffix or ".pdf"

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        if content:
            tmp.write(content)
        tmp_path = tmp.name

    if not content:
        os.unlink(tmp_path)
        raise HTTPException(status_code=400, detail="Empty file")

    async with AsyncSessionLocal() as session:
        session.add(Document(id=document_id, filename=file.filename, status="processing", chunk_count=0))
        await session.commit()

    background_tasks.add_task(
        _ingest_and_cleanup, tmp_path, document_id, file.filename
    )

    return DocumentUploadResponse(
        document_id=document_id,
        status="processing",
        message="Document accepted for ingestion",
    )


@router.get("", response_model=list[DocumentResponse])
async def list_documents():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Document).order_by(Document.created_at.desc())
        )
        docs = result.scalars().all()
        return [_to_response(doc) for doc in docs]


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: str):
    doc = await _get_document_or_404(document_id)
    return _to_response(doc)


@router.post("/{document_id}/summarize", response_model=SummaryResponse)
@limiter.limit(dynamic_rate_limit)
async def summarize(request: Request, document_id: str):
    await get_ready_document(document_id)
    summary = await summarize_document(document_id)
    return SummaryResponse(document_id=document_id, summary=summary)


@router.post("/{document_id}/extract", response_model=ExtractionResponse)
@limiter.limit(dynamic_rate_limit)
async def extract(request: Request, document_id: str, body: ExtractionRequest):
    if not body.fields:
        raise HTTPException(status_code=400, detail="At least one field is required")
    await get_ready_document(document_id)
    data = await extract_fields(document_id, body.fields)
    return ExtractionResponse(document_id=document_id, data=data)
