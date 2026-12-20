"""CV text extraction from PDF and DOCX (deterministic, no LLM)."""

from __future__ import annotations

import io
import logging
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.exceptions import ValidationError

logger = logging.getLogger(__name__)


def extract_text_from_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        parts.append(text)
    return "\n".join(parts).strip()


def extract_text_from_docx(data: bytes) -> str:
    doc = DocxDocument(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    # Also extract table cells
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text.strip())
    return "\n".join(parts).strip()


def extract_cv_text(data: bytes, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        text = extract_text_from_pdf(data)
    elif ext == ".docx":
        text = extract_text_from_docx(data)
    else:
        raise ValidationError(f"Unsupported file type: {ext}. Use PDF or DOCX.")

    if not text or len(text.strip()) < 50:
        raise ValidationError(
            "Could not extract sufficient text from the CV. "
            "Ensure the file is not scanned/image-only."
        )
    return text
