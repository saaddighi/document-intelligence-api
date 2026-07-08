import io

import fitz  # PyMuPDF
import pytesseract
from PIL import Image

from app.config import settings

if settings.tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd


def ocr_pdf_page(file_path: str, page_number: int) -> str:
    """Render one page of a PDF to an image and OCR it. Used as a fallback for
    pages where the PDF's text layer is missing or near-empty (e.g. scans)."""
    with fitz.open(file_path) as pdf:
        page = pdf[page_number]
        pixmap = page.get_pixmap(dpi=settings.ocr_dpi)
        image = Image.open(io.BytesIO(pixmap.tobytes("png")))
        return pytesseract.image_to_string(image)
