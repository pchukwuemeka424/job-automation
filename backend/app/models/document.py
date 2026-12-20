"""Generated and uploaded document model."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel

from app.models.enums import DocumentType


class Document(Document):
    user_id: Indexed(str)
    job_id: Optional[str] = None
    application_id: Optional[str] = None
    document_type: DocumentType
    filename: str
    content_type: str = "application/pdf"
    r2_storage_key: str
    version: int = 1
    file_size_bytes: int = 0
    checksum: str = ""
    generation_notes: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "documents"
        indexes = [
            IndexModel([("user_id", 1), ("document_type", 1)]),
            IndexModel([("user_id", 1), ("job_id", 1), ("document_type", 1), ("version", -1)]),
            IndexModel([("r2_storage_key", 1)], unique=True),
        ]
