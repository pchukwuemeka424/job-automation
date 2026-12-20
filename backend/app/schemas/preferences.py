"""Job preferences schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import RemotePreference


class PreferencesUpdateRequest(BaseModel):
    job_titles: Optional[list[str]] = None
    preferred_countries: Optional[list[str]] = None
    preferred_locations: Optional[list[str]] = None
    excluded_locations: Optional[list[str]] = None
    min_salary: Optional[int] = None
    max_salary: Optional[int] = None
    salary_currency: Optional[str] = None
    employment_types: Optional[list[str]] = None
    remote_preferences: Optional[list[RemotePreference]] = None
    willing_to_relocate: Optional[bool] = None
    requires_sponsorship: Optional[bool] = None
    accept_sponsorship_roles: Optional[bool] = None
    min_match_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    excluded_companies: Optional[list[str]] = None
    keywords_include: Optional[list[str]] = None
    keywords_exclude: Optional[list[str]] = None


class PreferencesResponse(BaseModel):
    id: str
    user_id: str
    job_titles: list[str]
    preferred_countries: list[str]
    preferred_locations: list[str]
    excluded_locations: list[str]
    min_salary: Optional[int]
    max_salary: Optional[int]
    salary_currency: str
    employment_types: list[str]
    remote_preferences: list[RemotePreference]
    willing_to_relocate: bool
    requires_sponsorship: Optional[bool]
    accept_sponsorship_roles: bool
    min_match_score: float
    excluded_companies: list[str]
    keywords_include: list[str]
    keywords_exclude: list[str]
    created_at: datetime
    updated_at: datetime
