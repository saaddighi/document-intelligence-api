import logging

from langchain_core.embeddings import FakeEmbeddings
from langchain_qdrant import QdrantVectorStore
from langchain_openai import OpenAIEmbeddings
from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.models import Distance, VectorParams
from app.config import settings

logger = logging.getLogger(__name__)

_client: QdrantClient = None
_vectorstore: QdrantVectorStore = None
_embeddings = None
_collection_verified = False

def get_qdrant_client() -> QdrantClient:
    global _client
    if _client is None:
        if settings.qdrant_local_path:
            _client = QdrantClient(path=settings.qdrant_local_path)
        else:
            _client = QdrantClient(
                host=settings.qdrant_host,
                port=settings.qdrant_port,
            )
    return _client

def ensure_collection():
    global _collection_verified
    if _collection_verified:
        return

    client = get_qdrant_client()
    vector_size = len(_get_embeddings().embed_query("dimension probe"))
    collections = [c.name for c in client.get_collections().collections]

    if settings.qdrant_collection in collections:
        existing_size = client.get_collection(settings.qdrant_collection).config.params.vectors.size
        if existing_size != vector_size:
            logger.warning(
                "Recreating Qdrant collection %r: existing vector size %d does not match "
                "the active embedding model's size %d",
                settings.qdrant_collection, existing_size, vector_size,
            )
            client.delete_collection(settings.qdrant_collection)
            collections.remove(settings.qdrant_collection)

    if settings.qdrant_collection not in collections:
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )
    _collection_verified = True

def _get_embeddings():
    global _embeddings
    if _embeddings is None:
        if settings.smoke_mock:
            _embeddings = FakeEmbeddings(size=1536)
        elif settings.embedding_provider == "local":
            from langchain_huggingface import HuggingFaceEmbeddings
            _embeddings = HuggingFaceEmbeddings(model_name=settings.local_embedding_model)
        else:
            _embeddings = OpenAIEmbeddings(
                model=settings.embedding_model,
                api_key=settings.openai_api_key,
            )
    return _embeddings


def get_vectorstore() -> QdrantVectorStore:
    global _vectorstore
    if _vectorstore is None:
        ensure_collection()
        _vectorstore = QdrantVectorStore(
            client=get_qdrant_client(),
            collection_name=settings.qdrant_collection,
            embedding=_get_embeddings(),
        )
    return _vectorstore


def document_filter(document_id: str) -> models.Filter:
    return models.Filter(
        must=[
            models.FieldCondition(
                key="metadata.document_id",
                match=models.MatchValue(value=document_id),
            )
        ]
    )


def get_document_chunks(document_id: str) -> list[dict]:
    """Fetch every chunk belonging to a document, ordered by page, for whole-document
    operations (summarization, extraction) where similarity search isn't appropriate."""
    ensure_collection()
    client = get_qdrant_client()
    points, _ = client.scroll(
        collection_name=settings.qdrant_collection,
        scroll_filter=document_filter(document_id),
        limit=10000,
        with_payload=True,
        with_vectors=False,
    )
    chunks = []
    for point in points:
        payload = point.payload or {}
        metadata = payload.get("metadata") or {}
        chunks.append({"content": payload.get("page_content", ""), "page": metadata.get("page")})
    chunks.sort(key=lambda c: c["page"] if c["page"] is not None else -1)
    return chunks