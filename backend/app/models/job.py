"""Job and job match models."""

from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document, Indexed
from pydantic import BaseModel, Field
from pymongo import IndexModel

from app.models.enums import JobProvider, MatchRecommendation


class Job(Document):
    provider: JobProvider
    employer_name: str
    employer_board_id: str = ""
    board_identifier: str = ""
    external_job_id: str
    title: str
    description: str = ""
    description_html: str = ""
    location: str = ""
    locations: list[str] = Field(default_factory=list)
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    salary_currency: str = ""
    salary_raw: str = ""
    employment_type: str = ""
    remote_type: str = ""  # remote | hybrid | onsite | unknown
    application_url: str = ""
    departments: list[str] = Field(default_factory=list)
    categories: dict[str, Any] = Field(default_factory=dict)
    application_fields: list[dict[str, Any]] = Field(default_factory=list)
    content_hash: Indexed(str)
    posted_at: Optional[datetime] = None
    updated_at_external: Optional[datetime] = None
    is_expired: bool = False
    sponsorship: str = "unknown"  # offered | not_offered | unknown, read from the advert text
    discovered_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    embedding: Optional[list[float]] = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    class Settings:
        name = "jobs"
        indexes = [
            IndexModel(
                [("provider", 1), ("board_identifier", 1), ("external_job_id", 1)],
                unique=True,
            ),
            IndexModel([("content_hash", 1)]),
            IndexModel([("is_expired", 1), ("discovered_at", -1)]),
            IndexModel([("sponsorship", 1), ("is_expired", 1)]),
            IndexModel([("title", "text"), ("description", "text"), ("employer_name", "text")]),
            IndexModel([("employer_name", 1)]),
        ]


class EligibilityAssessment(BaseModel):
    meets_mandatory: bool = True
    warnings: list[str] = Field(default_factory=list)
    blocking_issues: list[str] = Field(default_factory=list)
    right_to_work_checked: bool = False
    sponsorship_checked: bool = False


class MatchBreakdown(BaseModel):
    skills_alignment: float = 0.0
    qualification_alignment: float = 0.0
    experience_alignment: float = 0.0
    location_alignment: float = 0.0
    salary_alignment: float = 0.0
    industry_relevance: float = 0.0
    overall_score: float = 0.0


class JobMatch(Document):
    user_id: Indexed(str)
    job_id: Indexed(str)
    match_score: float = 0.0
    breakdown: MatchBreakdown = Field(default_factory=MatchBreakdown)
    eligibility: EligibilityAssessment = Field(default_factory=EligibilityAssessment)
    missing_requirements: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    explanation: str = ""
    recommendation: MatchRecommendation = MatchRecommendation.REVIEW
    user_rejected: bool = False
    profile_version: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "job_matches"
        indexes = [
            IndexModel([("user_id", 1), ("job_id", 1)], unique=True),
            IndexModel([("user_id", 1), ("match_score", -1)]),
            IndexModel([("user_id", 1), ("recommendation", 1)]),
        ]
