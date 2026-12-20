"""Application schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.models.enums import ApplicationStatus, JobProvider


class ApplicationResponse(BaseModel):
    id: str
    user_id: str
    job_id: str
    provider: JobProvider
    employer_name: str
    job_title: str
    status: ApplicationStatus
    tailored_cv_document_id: Optional[str]
    cover_letter_document_id: Optional[str]
    application_answers: dict[str, Any]
    sensitive_questions_pending: list[str]
    external_application_ref: Optional[str]
    submission_confirmation: Optional[str]
    application_url: str
    requires_external_completion: bool
    intervention_reason: str
    error_message: str
    submitted_at: Optional[datetime]
    approved_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class ApplicationListResponse(BaseModel):
    items: list[ApplicationResponse]
    total: int
    page: int
    page_size: int


class ApplicationEventResponse(BaseModel):
    id: str
    application_id: str
    event_type: str
    description: str
    timestamp: datetime


class ApproveRequest(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class MarkSubmittedRequest(BaseModel):
    reference: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=1000)
