import io

from docx import Document as DocxDocument
import pytest

from app.core.exceptions import ValidationError
from app.services.cv_parser import extract_cv_text, extract_text_from_docx


def _make_docx(text: str) -> bytes:
    doc = DocxDocument()
    for line in text.split("\n"):
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_extract_docx():
    data = _make_docx(
        "Jane Doe\nSoftware Engineer\n"
        + "Experience building APIs with Python and FastAPI for five years.\n" * 5
    )
    text = extract_text_from_docx(data)
    assert "Jane Doe" in text
    assert "FastAPI" in text


def test_unsupported_extension():
    with pytest.raises(ValidationError):
        extract_cv_text(b"hello", "cv.txt")


def test_too_short():
    data = _make_docx("short")
    with pytest.raises(ValidationError):
        extract_cv_text(data, "cv.docx")
