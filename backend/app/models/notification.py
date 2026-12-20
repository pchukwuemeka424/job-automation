"""User notification model."""

from datetime import datetime, timezone

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel


class Notification(Document):
    user_id: Indexed(str)
    notification_type: str
    title: str
    message: str
    link: str = ""
    read: bool = False
    metadata: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "notifications"
        indexes = [
            IndexModel([("user_id", 1), ("created_at", -1)]),
            IndexModel([("user_id", 1), ("read", 1)]),
        ]
