import json

from langchain_core.language_models.fake import FakeListLLM
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import settings
from app.core.vectorstore import get_document_chunks

SYSTEM_PROMPT = """You extract structured data from documents using only the provided
content. Respond with a single JSON object whose keys are exactly the requested fields.
If a field's value is not present in the content, use null for that field.
Respond with JSON only, no other text."""

USER_PROMPT = """Document content:
{content}

Fields to extract: {fields}

JSON:"""


async def extract_fields(document_id: str, fields: list[str]) -> dict:
    chunks = get_document_chunks(document_id)
    if not chunks:
        return {field: None for field in fields}

    content = "\n\n".join(chunk["content"] for chunk in chunks)
    prompt = ChatPromptTemplate.from_messages(
        [("system", SYSTEM_PROMPT), ("user", USER_PROMPT)]
    )
    if settings.smoke_mock:
        llm = FakeListLLM(
            responses=[json.dumps({field: "MOCK_VALUE" for field in fields})]
        )
    else:
        llm = ChatGroq(
            model=settings.llm_model,
            api_key=settings.groq_api_key,
            temperature=0,
        )

    chain = prompt | llm
    result = await chain.ainvoke({"content": content, "fields": ", ".join(fields)})
    answer = result.content if hasattr(result, "content") else str(result)

    try:
        data = json.loads(answer)
        if not isinstance(data, dict):
            raise ValueError("LLM response was not a JSON object")
    except (json.JSONDecodeError, ValueError):
        data = {"raw_response": answer}
    return data
