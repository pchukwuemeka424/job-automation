"""Application and application event models."""

from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel

from app.models.enums import ApplicationStatus, JobProvider


# Statuses that represent a terminal or in-flight submission — used for idempotency
SUBMITTED_LIKE = {
    ApplicationStatus.SUBMITTING,
    ApplicationStatus.SUBMITTED,
    ApplicationStatus.CONFIRMATION_PENDING,
    ApplicationStatus.EMPLOYER_RESPONSE_RECEIVED,
}


class Application(Document):
    user_id: Indexed(str)
    job_id: Indexed(str)
    match_id: Optional[str] = None
    provider: JobProvider
    employer_name: str = ""
    job_title: str = ""
    status: ApplicationStatus = ApplicationStatus.DISCOVERED
    tailored_cv_document_id: Optional[str] = None
    cover_letter_document_id: Optional[str] = None
    application_answers: dict[str, Any] = Field(default_factory=dict)
    auto_answered_sensitive: dict[str, Any] = Field(default_factory=dict)
    sensitive_questions_pending: list[str] = Field(default_factory=list)
    external_application_ref: Optional[str] = None
    submission_confirmation: Optional[str] = None
    submission_response: dict[str, Any] = Field(default_factory=dict)
    submission_idempotency_key: Optional[str] = None
    application_url: str = ""
    requires_external_completion: bool = False
    intervention_reason: str = ""
    error_message: str = ""
    submitted_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    telegram_approval_sent_at: Optional[datetime] = None
    telegram_message_id: Optional[int] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "applications"
        indexes = [
            IndexModel([("user_id", 1), ("job_id", 1)], unique=True),
            IndexModel([("user_id", 1), ("status", 1)]),
            IndexModel([("user_id", 1), ("created_at", -1)]),
            # Partial, not sparse: unsubmitted applications store an explicit null key,
            # which a sparse unique index still treats as a duplicate.
            IndexModel(
                [("submission_idempotency_key", 1)],
                unique=True,
                partialFilterExpression={"submission_idempotency_key": {"$type": "string"}},
            ),
            IndexModel([("external_application_ref", 1)], sparse=True),
        ]


class ApplicationEvent(Document):
    application_id: Indexed(str)
    user_id: Indexed(str)
    event_type: str
    description: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    external_response_ref: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "application_events"
        indexes = [
            IndexModel([("application_id", 1), ("timestamp", -1)]),
            IndexModel([("user_id", 1), ("timestamp", -1)]),
        ]
