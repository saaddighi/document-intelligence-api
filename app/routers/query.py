from fastapi import APIRouter, Request

from app.core.rag import answer_question
from app.core.rate_limit import dynamic_rate_limit, limiter
from app.models.schemas import QueryRequest, QueryResponse
from app.routers.documents import get_ready_document

router = APIRouter(tags=["query"])


@router.post("/query", response_model=QueryResponse)
@limiter.limit(dynamic_rate_limit)
async def query_documents(request: Request, body: QueryRequest):
    if body.document_id:
        await get_ready_document(body.document_id)

    return await answer_question(body.question, body.document_id)
