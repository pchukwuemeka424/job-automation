"""Profile schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.models.profile import (
    CertificationEntry,
    EducationEntry,
    EmploymentEntry,
    PersonalInfo,
    ProjectEntry,
    VerifiedAnswers,
)


class ProfileResponse(BaseModel):
    id: str
    user_id: str
    personal: PersonalInfo
    professional_summary: str
    skills: list[str]
    employment_history: list[EmploymentEntry]
    education: list[EducationEntry]
    certifications: list[CertificationEntry]
    projects: list[ProjectEntry]
    languages: list[str]
    verified_answers: VerifiedAnswers
    original_cv_filename: Optional[str] = None
    profile_reviewed: bool
    extraction_confidence: float
    created_at: datetime
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    personal: Optional[PersonalInfo] = None
    professional_summary: Optional[str] = None
    skills: Optional[list[str]] = None
    employment_history: Optional[list[EmploymentEntry]] = None
    education: Optional[list[EducationEntry]] = None
    certifications: Optional[list[CertificationEntry]] = None
    projects: Optional[list[ProjectEntry]] = None
    languages: Optional[list[str]] = None
    verified_answers: Optional[VerifiedAnswers] = None
    profile_reviewed: Optional[bool] = None


class CVUploadResponse(BaseModel):
    message: str
    profile: ProfileResponse
    extraction_notes: list[str] = Field(default_factory=list)
