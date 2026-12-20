"""Shared enumerations."""

from enum import Enum


class AccountStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class AutomationMode(str, Enum):
    FULL_AUTOPILOT = "full_autopilot"
    APPROVAL = "approval"
    HYBRID = "hybrid"


class AutopilotStatus(str, Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"


class ApplicationStatus(str, Enum):
    DISCOVERED = "DISCOVERED"
    MATCHED = "MATCHED"
    REJECTED = "REJECTED"
    PREPARING = "PREPARING"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    AWAITING_CREDENTIALS = "AWAITING_CREDENTIALS"
    AWAITING_HUMAN_INTERVENTION = "AWAITING_HUMAN_INTERVENTION"
    SUBMITTING = "SUBMITTING"
    SUBMITTED = "SUBMITTED"
    SUBMISSION_FAILED = "SUBMISSION_FAILED"
    CONFIRMATION_PENDING = "CONFIRMATION_PENDING"
    EMPLOYER_RESPONSE_RECEIVED = "EMPLOYER_RESPONSE_RECEIVED"
    CLOSED = "CLOSED"


class MatchRecommendation(str, Enum):
    APPLY = "APPLY"
    REVIEW = "REVIEW"
    REJECT = "REJECT"


class JobProvider(str, Enum):
    ADZUNA = "adzuna"
    GENERIC = "generic"


class DocumentType(str, Enum):
    ORIGINAL_CV = "original_cv"
    TAILORED_CV = "tailored_cv"
    COVER_LETTER = "cover_letter"
    SUPPORTING_STATEMENT = "supporting_statement"


class AgentName(str, Enum):
    PROFILE = "profile"
    JOB_HUNTER = "job_hunter"
    JOB_MATCHING = "job_matching"
    CV_OPTIMISATION = "cv_optimisation"
    APPLICATION_SUBMISSION = "application_submission"
    RESPONSE_MONITORING = "response_monitoring"
    NOTIFIER = "notifier"
    ORCHESTRATOR = "orchestrator"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


class EmailClassification(str, Enum):
    CONFIRMATION = "confirmation"
    REJECTION = "rejection"
    REQUEST_INFO = "request_info"
    INTERVIEW_INVITE = "interview_invite"
    OTHER = "other"
    UNRELATED = "unrelated"


class CredentialStatus(str, Enum):
    ACTIVE = "active"
    INVALID = "invalid"
    EXPIRED = "expired"
    UNVERIFIED = "unverified"


class RemotePreference(str, Enum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    ANY = "any"
