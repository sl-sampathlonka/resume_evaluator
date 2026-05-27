from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PdfPageImage:
    page_number: int
    mime_type: str
    image_bytes: bytes


def pdf_bytes_to_page_images(pdf_bytes: bytes, dpi: int = 200) -> list[PdfPageImage]:
    import fitz

    logger.info("Rasterizing PDF: size=%d bytes dpi=%d", len(pdf_bytes), dpi)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)
    out: list[PdfPageImage] = []
    try:
        for i in range(doc.page_count):
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            png = pix.tobytes("png")
            out.append(PdfPageImage(page_number=i + 1, mime_type="image/png", image_bytes=png))
    finally:
        doc.close()
    return out


def extract_pdf_text(pdf_bytes: bytes) -> str:
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        parts = [page.get_text("text") for page in doc]
    finally:
        doc.close()
    return "\n\n".join(p.strip() for p in parts if p.strip())


def iter_pdf_pages(pdf_bytes: bytes, dpi: int = 200) -> Iterator[PdfPageImage]:
    return iter(pdf_bytes_to_page_images(pdf_bytes, dpi=dpi))
