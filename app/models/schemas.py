from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    chunk_count: int
    created_at: datetime

class DocumentUploadResponse(BaseModel):
    document_id: str
    status: str
    message: str

class QueryRequest(BaseModel):
    question: str
    document_id: Optional[str] = None  # None = search across all docs

class SourceChunk(BaseModel):
    page: Optional[int] = None
    content: str

class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]

class SummaryResponse(BaseModel):
    document_id: str
    summary: str

class ExtractionRequest(BaseModel):
    fields: list[str]

class ExtractionResponse(BaseModel):
    document_id: str
    data: dict