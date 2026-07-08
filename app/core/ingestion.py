from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.core.ocr import ocr_pdf_page
from app.core.vectorstore import get_vectorstore, ensure_collection
from app.models.db import AsyncSessionLocal, Document
from app.config import settings
import logging

logger = logging.getLogger(__name__)

async def ingest_document(file_path: str, document_id: str, filename: str):
    async with AsyncSessionLocal() as session:
        # 1. Fetch the DB record (created synchronously by the upload endpoint
        # before scheduling this background task, so it always already exists)
        doc = await session.get(Document, document_id)

        try:
            # 2. Load PDF
            loader = PyPDFLoader(file_path)
            pages = loader.load()

            # 2b. OCR fallback for pages with little/no extractable text (scans)
            if settings.ocr_enabled:
                for page in pages:
                    if len(page.page_content.strip()) < settings.ocr_min_text_length:
                        page_number = page.metadata.get("page", 0)
                        page.page_content = ocr_pdf_page(file_path, page_number)

            # 3. Chunk
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                separators=["\n\n", "\n", ". ", " ", ""]
            )
            chunks = splitter.split_documents(pages)

            # 4. Inject document_id into each chunk's metadata
            for chunk in chunks:
                chunk.metadata["document_id"] = document_id
                chunk.metadata["filename"] = filename

            # 5. Embed and store in Qdrant
            ensure_collection()
            vs = get_vectorstore()
            vs.add_documents(chunks)

            # 6. Update DB record to ready
            doc.status = "ready"
            doc.chunk_count = len(chunks)
            await session.commit()

            logger.info(f"Ingested {len(chunks)} chunks for document {document_id}")

        except Exception as e:
            doc.status = "failed"
            await session.commit()
            logger.error(f"Ingestion failed for {document_id}: {e}")
            raise