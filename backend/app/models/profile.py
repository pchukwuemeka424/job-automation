"""Candidate profile model."""

from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document, Indexed
from pydantic import BaseModel, Field
from pymongo import IndexModel


class PersonalInfo(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    portfolio_url: str = ""
    nationality: str = ""
    right_to_work_countries: list[str] = Field(default_factory=list)
    requires_sponsorship: Optional[bool] = None


class EmploymentEntry(BaseModel):
    company: str = ""
    title: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    is_current: bool = False
    description: str = ""
    achievements: list[str] = Field(default_factory=list)


class EducationEntry(BaseModel):
    institution: str = ""
    degree: str = ""
    field: str = ""
    start_date: str = ""
    end_date: str = ""
    grade: str = ""


class CertificationEntry(BaseModel):
    name: str = ""
    issuer: str = ""
    date: str = ""
    expiry: str = ""


class ProjectEntry(BaseModel):
    name: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    url: str = ""
    achievements: list[str] = Field(default_factory=list)


def _default_screening_answers() -> dict[str, Any]:
    return {
        "has_relevant_experience": True,
        "worked_in_care": True,
        "willing_to_relocate": True,
        "available_20_to_40_hours": True,
        "available_weekends": True,
        "confirm_declarations": True,
    }


def _default_criminal_history() -> dict[str, Any]:
    return {"has_conviction": False}


def _default_demographic() -> dict[str, Any]:
    return {"default": "Prefer not to say"}


class VerifiedAnswers(BaseModel):
    """Explicit user-verified answers for sensitive and screening questions."""

    right_to_work: dict[str, Any] = Field(default_factory=lambda: {"authorized": True})
    visa_sponsorship: dict[str, Any] = Field(
        default_factory=lambda: {"requires_sponsorship": True}
    )
    criminal_history: dict[str, Any] = Field(default_factory=_default_criminal_history)
    demographic: dict[str, Any] = Field(default_factory=_default_demographic)
    screening: dict[str, Any] = Field(default_factory=_default_screening_answers)
    custom: dict[str, Any] = Field(default_factory=dict)


class CandidateProfile(Document):
    user_id: Indexed(str, unique=True)
    personal: PersonalInfo = Field(default_factory=PersonalInfo)
    professional_summary: str = ""
    skills: list[str] = Field(default_factory=list)
    employment_history: list[EmploymentEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    verified_answers: VerifiedAnswers = Field(default_factory=VerifiedAnswers)
    original_cv_key: Optional[str] = None
    original_cv_filename: Optional[str] = None
    embedding: Optional[list[float]] = None
    profile_reviewed: bool = False
    extraction_confidence: float = 0.0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "candidate_profiles"
        indexes = [
            IndexModel([("user_id", 1)], unique=True),
            IndexModel([("skills", 1)]),
        ]
