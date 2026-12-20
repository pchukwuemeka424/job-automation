"""User account model."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import EmailStr, Field
from pymongo import IndexModel

from app.models.enums import AccountStatus


class User(Document):
    email: Indexed(EmailStr, unique=True)
    password_hash: str
    full_name: str = ""
    is_active: bool = True
    status: AccountStatus = AccountStatus.ACTIVE
    role: str = "user"
    refresh_token_jti: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_login_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None

    class Settings:
        name = "users"
        indexes = [
            IndexModel([("email", 1)], unique=True),
            IndexModel([("status", 1)]),
        ]
