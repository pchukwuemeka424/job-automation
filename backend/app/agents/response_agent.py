"""Response Monitoring Agent: Gmail OAuth email classification."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.agents.prompts import EMAIL_CLASSIFICATION_SYSTEM, PROMPT_VERSION
from app.models.application import SUBMITTED_LIKE, Application, ApplicationEvent
from app.models.email_event import EmailEvent
from app.models.enums import ApplicationStatus, EmailClassification
from app.models.notification import Notification
from app.services.openrouter import openrouter_service

logger = logging.getLogger(__name__)


class EmailClassResult(BaseModel):
    classification: EmailClassification = EmailClassification.OTHER
    matched_employer: str = ""
    matched_job_title: str = ""
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    summary: str = ""


def _words(text: str | None) -> str:
    """Lowercase words separated by single spaces, so 'care-co.example' reads as 'care co example'."""
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _contains_words(haystack: str, needle: str) -> bool:
    """Whole-word containment on normalised text: ' care co ' is inside ' hr care co example '."""
    return bool(needle) and f" {needle} " in f" {haystack} "


class ResponseMonitoringAgent:
    async def classify_and_match(
        self,
        *,
        user_id: str,
        gmail_message_id: str,
        subject: str,
        sender: str,
        snippet: str,
        thread_id: str = "",
        received_at: datetime | None = None,
    ) -> EmailEvent | None:
        existing = await EmailEvent.find_one(
            EmailEvent.user_id == user_id,
            EmailEvent.gmail_message_id == gmail_message_id,
        )
        if existing:
            return existing

        # Get recent applications for matching context
        apps = await Application.find(
            Application.user_id == user_id,
            Application.status != ApplicationStatus.CLOSED,
        ).sort(-Application.created_at).limit(50).to_list()

        app_context = [
            {
                "id": str(a.id),
                "employer": a.employer_name,
                "title": a.job_title,
                "status": a.status.value,
            }
            for a in apps
        ]

        result = await openrouter_service.complete_structured(
            user_id=user_id,
            task_type="classification",
            system_prompt=EMAIL_CLASSIFICATION_SYSTEM,
            user_prompt=(
                f"Subject: {subject}\nFrom: {sender}\nSnippet: {snippet}\n\n"
                f"Known applications:\n{app_context}\n"
            ),
            response_model=EmailClassResult,
            prompt_version=PROMPT_VERSION,
        )

        if result.classification == EmailClassification.UNRELATED:
            event = EmailEvent(
                user_id=user_id,
                gmail_message_id=gmail_message_id,
                thread_id=thread_id,
                subject=subject,
                sender=sender,
                snippet=snippet,
                received_at=received_at,
                classification=result.classification,
                processing_status="ignored",
                matched_confidence=result.confidence,
            )
            await event.insert()
            return event

        # Match to application by employer (required) and job title (needed for confirmations)
        matched_app = self._match_application(
            apps, result, sender=sender, subject=subject, snippet=snippet
        )
        if matched_app is None and result.classification == EmailClassification.CONFIRMATION:
            logger.info("Confirmation email %s did not match a single application", gmail_message_id)

        event = EmailEvent(
            user_id=user_id,
            application_id=str(matched_app.id) if matched_app else None,
            gmail_message_id=gmail_message_id,
            thread_id=thread_id,
            subject=subject,
            sender=sender,
            snippet=snippet,
            received_at=received_at,
            classification=result.classification,
            processing_status="processed",
            matched_confidence=result.confidence,
        )
        await event.insert()

        if matched_app and result.classification == EmailClassification.CONFIRMATION:
            await self._record_confirmation(matched_app, user_id, gmail_message_id, result, received_at)
        elif matched_app:
            matched_app.status = ApplicationStatus.EMPLOYER_RESPONSE_RECEIVED
            matched_app.updated_at = datetime.now(timezone.utc)
            await matched_app.save()
            await ApplicationEvent(
                application_id=str(matched_app.id),
                user_id=user_id,
                event_type=f"email_{result.classification.value}",
                description=result.summary or f"Employer email classified as {result.classification.value}",
                external_response_ref=gmail_message_id,
            ).insert()

        await Notification(
            user_id=user_id,
            notification_type=f"email_{result.classification.value}",
            title=f"Employer response: {result.classification.value.replace('_', ' ').title()}",
            message=f"{subject[:120]}",
            link="/employer-responses",
            metadata={"email_event_id": str(event.id)},
        ).insert()

        return event

    @staticmethod
    def _match_application(
        apps: list[Application],
        result: EmailClassResult,
        *,
        sender: str,
        subject: str,
        snippet: str,
    ) -> Application | None:
        """Pick the application an email refers to.

        Employer match is required (score 2). A job title match adds 1, so a full
        match scores 3. Ties prefer applications that were already submitted.
        """
        text = _words(f"{sender} {subject} {snippet}")
        subject_text = _words(f"{subject} {snippet}")
        best: Application | None = None
        best_key: tuple[int, int] = (0, 0)
        for app in apps:
            employer = _words(app.employer_name)
            title = _words(app.job_title)
            llm_employer = _words(result.matched_employer)
            llm_title = _words(result.matched_job_title)
            employer_hit = bool(employer) and (
                _contains_words(text, employer)
                or bool(llm_employer) and _contains_words(employer, llm_employer)
            )
            title_hit = bool(title) and (
                _contains_words(subject_text, title)
                or bool(llm_title) and _contains_words(title, llm_title)
            )
            score = (2 if employer_hit else 0) + (1 if title_hit else 0)
            if score < 2:
                continue
            submitted = 1 if app.status in SUBMITTED_LIKE else 0
            key = (score, submitted)
            if key > best_key:
                best, best_key = app, key
        if best is None:
            return None
        if result.classification == EmailClassification.CONFIRMATION and best_key[0] < 3:
            # A confirmation must name both the employer and the job title.
            return None
        return best

    async def _record_confirmation(
        self,
        app: Application,
        user_id: str,
        gmail_message_id: str,
        result: EmailClassResult,
        received_at: datetime | None,
    ) -> None:
        """Attach an employer confirmation email to the application as evidence of submission."""
        now = datetime.now(timezone.utc)
        newly_confirmed = app.status not in SUBMITTED_LIKE
        app.submission_confirmation = "email"
        if app.status in (
            ApplicationStatus.AWAITING_HUMAN_INTERVENTION,
            ApplicationStatus.READY_FOR_REVIEW,
            ApplicationStatus.CONFIRMATION_PENDING,
            ApplicationStatus.SUBMITTING,
        ):
            app.status = ApplicationStatus.SUBMITTED
            app.intervention_reason = ""
            app.requires_external_completion = False
        if app.submitted_at is None:
            app.submitted_at = received_at or now
        app.updated_at = now
        await app.save()
        await ApplicationEvent(
            application_id=str(app.id),
            user_id=user_id,
            event_type="email_confirmation",
            description=(
                result.summary
                or f"Employer confirmation email received{' (application marked submitted)' if newly_confirmed else ''}"
            ),
            external_response_ref=gmail_message_id,
        ).insert()


response_agent = ResponseMonitoringAgent()
