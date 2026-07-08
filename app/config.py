from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Used for embeddings (OpenAI doesn't require the same provider as the chat LLM)
    openai_api_key: str = ""
    # Used for chat completion (Groq)
    groq_api_key: str = ""
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_local_path: str | None = None
    qdrant_collection: str = "documents"
    postgres_url: str
    chunk_size: int = 1000
    chunk_overlap: int = 200
    embedding_provider: str = "openai"  # "openai" or "local"
    embedding_model: str = "text-embedding-3-small"
    local_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    llm_model: str = "llama-3.1-8b-instant"
    max_retrieval_k: int = 6
    smoke_mock: bool = False
    ocr_enabled: bool = True
    ocr_min_text_length: int = 20
    ocr_dpi: int = 200
    tesseract_cmd: str | None = None
    rate_limit_enabled: bool = True
    rate_limit: str = "20/minute"

    model_config = {"env_file": ".env"}

settings = Settings()