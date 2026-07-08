from langchain_core.language_models.fake import FakeListLLM
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from app.core.vectorstore import document_filter, get_vectorstore
from app.config import settings
from app.models.schemas import QueryResponse, SourceChunk

SYSTEM_PROMPT = """You answer questions using only the provided context.
If the context does not contain enough information, say you don't know.
Cite facts from the context; do not invent details."""

USER_PROMPT = """Context:
{context}

Question: {question}

Answer:"""


async def answer_question(question: str, document_id: str | None = None) -> QueryResponse:
    vs = get_vectorstore()
    search_kwargs: dict = {"k": settings.max_retrieval_k}
    if document_id:
        search_kwargs["filter"] = document_filter(document_id)

    docs = vs.similarity_search(question, **search_kwargs)
    if not docs:
        return QueryResponse(
            answer="No relevant content found in the document store.",
            sources=[],
        )

    context_blocks = []
    sources: list[SourceChunk] = []
    for i, doc in enumerate(docs, start=1):
        page = doc.metadata.get("page")
        if page is not None:
            page = int(page) + 1  # PyPDFLoader uses 0-based pages
        sources.append(SourceChunk(page=page, content=doc.page_content))
        label = f"[{i}]" + (f" (page {page})" if page else "")
        context_blocks.append(f"{label}\n{doc.page_content}")

    context = "\n\n".join(context_blocks)
    prompt = ChatPromptTemplate.from_messages(
        [("system", SYSTEM_PROMPT), ("user", USER_PROMPT)]
    )
    if settings.smoke_mock:
        llm = FakeListLLM(
            responses=["The secret code mentioned in the document is SECRET-CODE-ALPHA-42."]
        )
    else:
        llm = ChatGroq(
            model=settings.llm_model,
            api_key=settings.groq_api_key,
            temperature=0,
        )
    chain = prompt | llm
    result = await chain.ainvoke({"context": context, "question": question})
    answer = result.content if hasattr(result, "content") else str(result)

    return QueryResponse(answer=answer, sources=sources)
