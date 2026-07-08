from langchain_core.language_models.fake import FakeListLLM
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import settings
from app.core.vectorstore import get_document_chunks

SYSTEM_PROMPT = """You write concise, accurate summaries of documents using only the
provided content. Do not invent details that are not present in the content."""

USER_PROMPT = """Document content:
{content}

Write a concise summary of this document."""


async def summarize_document(document_id: str) -> str:
    chunks = get_document_chunks(document_id)
    if not chunks:
        return "No content available to summarize."

    content = "\n\n".join(chunk["content"] for chunk in chunks)
    prompt = ChatPromptTemplate.from_messages(
        [("system", SYSTEM_PROMPT), ("user", USER_PROMPT)]
    )
    if settings.smoke_mock:
        llm = FakeListLLM(
            responses=["This document discusses SECRET-CODE-ALPHA-42."]
        )
    else:
        llm = ChatGroq(
            model=settings.llm_model,
            api_key=settings.groq_api_key,
            temperature=0,
        )

    chain = prompt | llm
    result = await chain.ainvoke({"content": content})
    return result.content if hasattr(result, "content") else str(result)
