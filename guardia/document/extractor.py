import io
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def extract_text(path: str | Path) -> tuple[str, bool]:
    """
    Extract text from a PDF file.

    Returns:
        (text, used_ocr): the extracted text and whether OCR was used.
    """
    import fitz  # pymupdf

    path = Path(path)
    doc = fitz.open(str(path))

    try:
        # Attempt digital text extraction first
        pages_text = [str(page.get_text()) for page in doc]
        combined = "\n".join(pages_text).strip()

        if len(combined) > 100:
            return combined, False

        # Fallback to OCR for scanned / image-only PDFs
        logger.info(
            f"Digital extraction yielded {len(combined)} chars — falling back to OCR"
        )
        ocr_text = _ocr_pdf(doc)
        return ocr_text, True

    finally:
        doc.close()


def _ocr_pdf(doc) -> str:
    """Run pytesseract OCR on every page of an open fitz.Document."""
    from PIL import Image
    import pytesseract

    pages: list[str] = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        pix = page.get_pixmap(dpi=300)
        img_bytes = pix.tobytes("png")
        image = Image.open(io.BytesIO(img_bytes))
        pages.append(pytesseract.image_to_string(image))

    return "\n".join(pages).strip()
