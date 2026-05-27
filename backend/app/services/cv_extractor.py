from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from app.providers.base import PageImage
from app.utils.docx import extract_docx_text
from app.utils.pdf import extract_pdf_text, pdf_bytes_to_page_images
from app.utils.storage import MIME_BY_EXT, extension_of

logger = logging.getLogger(__name__)

MIN_PDF_TEXT_CHARS = 200


@dataclass
class ExtractedCv:
    text: str
    page_images: list[PageImage] = field(default_factory=list)
    source_mime: str | None = None


def _image_mime(ext: str) -> str:
    return MIME_BY_EXT.get(ext, "image/png")


def extract_cv_content(file_path: Path, ocr_provider=None) -> ExtractedCv:
    data = file_path.read_bytes()
    ext = extension_of(file_path.name)

    if ext == ".txt":
        text = data.decode("utf-8", errors="replace").strip()
        return ExtractedCv(text=text)

    if ext == ".docx":
        text = extract_docx_text(data)
        return ExtractedCv(text=text)

    if ext == ".pdf":
        text = extract_pdf_text(data)
        pages = pdf_bytes_to_page_images(data)
        page_images = [
            PageImage(image_bytes=p.image_bytes, mime_type=p.mime_type) for p in pages
        ]
        if len(text) < MIN_PDF_TEXT_CHARS and ocr_provider:
            ocr_parts: list[str] = []
            for img in page_images:
                ocr_parts.append(
                    ocr_provider.extract_text_from_image(
                        image_bytes=img.image_bytes,
                        mime_type=img.mime_type,
                    )
                )
            text = "\n\n".join(ocr_parts)
        return ExtractedCv(text=text, page_images=page_images)

    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        mime = _image_mime(ext)
        page_images = [PageImage(image_bytes=data, mime_type=mime)]
        text = ""
        if ocr_provider:
            text = ocr_provider.extract_text_from_image(image_bytes=data, mime_type=mime)
        return ExtractedCv(text=text, page_images=page_images, source_mime=mime)

    raise ValueError(f"Unsupported file type: {ext}")
