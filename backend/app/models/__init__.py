"""Beanie document models."""

from app.models.user import User
from app.models.profile import CandidateProfile
from app.models.preferences import JobPreferences
from app.models.job import Job, JobMatch
from app.models.document import Document
from app.models.application import Application, ApplicationEvent
from app.models.autopilot import AutopilotSettings, AgentTask
from app.models.email_event import EmailEvent
from app.models.notification import Notification
from app.models.ai_usage import AIUsage, GmailIntegration, TelegramIntegration
from app.models.pipeline import PipelineWorkflow

document_models = [
    User,
    CandidateProfile,
    JobPreferences,
    Job,
    JobMatch,
    Document,
    Application,
    ApplicationEvent,
    AutopilotSettings,
    AgentTask,
    EmailEvent,
    Notification,
    AIUsage,
    GmailIntegration,
    TelegramIntegration,
    PipelineWorkflow,
]

__all__ = [
    "User",
    "CandidateProfile",
    "JobPreferences",
    "Job",
    "JobMatch",
    "Document",
    "Application",
    "ApplicationEvent",
    "AutopilotSettings",
    "AgentTask",
    "EmailEvent",
    "Notification",
    "AIUsage",
    "GmailIntegration",
    "TelegramIntegration",
    "PipelineWorkflow",
    "document_models",
]
