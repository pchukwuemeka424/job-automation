"""AI usage tracking model."""

from datetime import datetime, timezone, timedelta
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel, ASCENDING


class AIUsage(Document):
    user_id: Indexed(str)
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    task_type: str
    prompt_version: str = "v1"
    success: bool = True
    error: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "ai_usage"
        indexes = [
            IndexModel([("user_id", 1), ("timestamp", -1)]),
            IndexModel([("user_id", 1), ("task_type", 1)]),
            # TTL: retain usage records for 90 days
            IndexModel(
                [("timestamp", ASCENDING)],
                expireAfterSeconds=90 * 24 * 3600,
            ),
        ]


class GmailIntegration(Document):
    """Stored separately for OAuth tokens — encrypted at rest."""

    user_id: Indexed(str, unique=True)
    encrypted_access_token: str = ""
    encrypted_refresh_token: str = ""
    token_expiry: Optional[datetime] = None
    email_address: str = ""
    scopes: list[str] = Field(default_factory=list)
    connected: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "gmail_integrations"
        indexes = [
            IndexModel([("user_id", 1)], unique=True),
        ]


class TelegramIntegration(Document):
    """Per-user Telegram notification destination."""

    user_id: Indexed(str, unique=True)
    chat_id: str = ""
    username: str = ""
    bot_token_encrypted: str = ""
    bot_username: str = ""
    connected: bool = False
    last_update_id: int = 0
    last_notified_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "telegram_integrations"
        indexes = [
            IndexModel([("user_id", 1)], unique=True),
        ]
