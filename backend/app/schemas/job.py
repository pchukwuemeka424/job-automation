"""Job and match schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import JobProvider, MatchRecommendation
from app.models.job import EligibilityAssessment, MatchBreakdown


class JobResponse(BaseModel):
    id: str
    provider: JobProvider
    employer_name: str
    external_job_id: str
    title: str
    description: str
    location: str
    locations: list[str]
    salary_min: Optional[int]
    salary_max: Optional[int]
    salary_currency: str
    salary_raw: str
    employment_type: str
    remote_type: str
    application_url: str
    departments: list[str]
    is_expired: bool
    sponsorship: str = "unknown"
    posted_at: Optional[datetime]
    discovered_at: datetime


class JobMatchResponse(BaseModel):
    id: str
    user_id: str
    job_id: str
    job: Optional[JobResponse] = None
    match_score: float
    breakdown: MatchBreakdown
    eligibility: EligibilityAssessment
    missing_requirements: list[str]
    strengths: list[str]
    explanation: str
    recommendation: MatchRecommendation
    user_rejected: bool
    created_at: datetime


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    page: int
    page_size: int


class MatchListResponse(BaseModel):
    items: list[JobMatchResponse]
    total: int
    page: int
    page_size: int
    rematching: bool = False
