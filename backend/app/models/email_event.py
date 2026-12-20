"""Email event model for response monitoring."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel

from app.models.enums import EmailClassification


class EmailEvent(Document):
    user_id: Indexed(str)
    application_id: Optional[str] = None
    gmail_message_id: Indexed(str)
    thread_id: str = ""
    subject: str = ""
    sender: str = ""
    received_at: Optional[datetime] = None
    snippet: str = ""
    classification: EmailClassification = EmailClassification.OTHER
    processing_status: str = "pending"  # pending | processed | ignored | failed
    matched_confidence: float = 0.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "email_events"
        indexes = [
            IndexModel([("user_id", 1), ("gmail_message_id", 1)], unique=True),
            IndexModel([("user_id", 1), ("application_id", 1)]),
            IndexModel([("user_id", 1), ("classification", 1)]),
        ]
