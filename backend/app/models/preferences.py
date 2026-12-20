"""Job preferences model."""

from datetime import datetime, timezone

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel

from app.models.enums import RemotePreference


class JobPreferences(Document):
    user_id: Indexed(str, unique=True)
    job_titles: list[str] = Field(default_factory=list)
    preferred_countries: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    excluded_locations: list[str] = Field(default_factory=list)
    min_salary: int | None = None
    max_salary: int | None = None
    salary_currency: str = "GBP"
    employment_types: list[str] = Field(default_factory=lambda: ["full-time"])
    remote_preferences: list[RemotePreference] = Field(
        default_factory=lambda: [RemotePreference.ANY]
    )
    willing_to_relocate: bool = False
    requires_sponsorship: bool | None = None
    accept_sponsorship_roles: bool = False
    min_match_score: float = 0.6
    excluded_companies: list[str] = Field(default_factory=list)
    keywords_include: list[str] = Field(default_factory=list)
    keywords_exclude: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "job_preferences"
        indexes = [
            IndexModel([("user_id", 1)], unique=True),
        ]
