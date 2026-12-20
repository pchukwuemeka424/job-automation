"""Application Submission Agent: browser adapter with human hand-off."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.agents.prompts import APPLICATION_ANSWERS_SYSTEM, PROMPT_VERSION
from app.core.exceptions import SubmissionError
from app.models.application import SUBMITTED_LIKE, Application, ApplicationEvent
from app.models.document import Document
from app.models.enums import ApplicationStatus, JobProvider
from app.models.job import Job
from app.models.preferences import JobPreferences
from app.models.profile import CandidateProfile
from app.services.openrouter import openrouter_service
from app.services.storage import storage_service

logger = logging.getLogger(__name__)

SENSITIVE_KEYWORDS = [
    "right to work",
    "visa",
    "sponsor",
    "sponsorship",
    "criminal",
    "conviction",
    "disability",
    "ethnicity",
    "race",
    "gender",
    "sexual orientation",
    "veteran",
    "equal opportunity",
    "eeo",
    "legally binding",
    "certify that",
    "i confirm that",
    "accurate and complete",
]


ASSISTED_REASON = "Assisted: submit on the employer site with your tailored CV and cover letter"


class AnswerDraft(BaseModel):
    answers: dict[str, Any] = Field(default_factory=dict)
    requires_human: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ApplicationSubmissionAgent:
    def is_sensitive_question(self, question: str) -> bool:
        q = question.lower()
        return any(kw in q for kw in SENSITIVE_KEYWORDS)

    def _resolve_verified_sensitive_answer(
        self,
        question: str,
        profile: CandidateProfile,
        prefs: JobPreferences | None = None,
    ) -> str | None:
        """Return an explicit user-verified answer for a sensitive or screening question."""
        q = question.lower()
        va = profile.verified_answers
        screening = va.screening if isinstance(va.screening, dict) else {}

        # 1. Exact or normalized match in custom verified answers
        for k, v in (va.custom or {}).items():
            if v is not None and str(v).strip() and (k.lower() == q or k.lower() in q):
                return str(v)

        # 2. Visa / sponsorship questions
        if any(kw in q for kw in ("sponsor", "sponsorship", "visa")):
            req = prefs.requires_sponsorship if prefs and prefs.requires_sponsorship is not None else profile.personal.requires_sponsorship
            if req is None and isinstance(va.visa_sponsorship, dict):
                raw = va.visa_sponsorship.get("requires_sponsorship")
                if isinstance(raw, bool):
                    req = raw
            if req is True:
                return "Yes"
            if req is False:
                return "No"

        # 3. Right to work / work authorization
        if any(
            kw in q
            for kw in (
                "right to work",
                "work authorization",
                "authorized to work",
                "legally authorized",
                "eligible to work",
            )
        ):
            if isinstance(va.right_to_work, dict):
                auth = va.right_to_work.get("authorized")
                if isinstance(auth, bool):
                    return "Yes" if auth else "No"
                if va.right_to_work.get("answer"):
                    return str(va.right_to_work["answer"])
            if profile.personal.right_to_work_countries:
                return "Yes"

        # 4. Criminal history / convictions
        if any(kw in q for kw in ("criminal", "conviction", "convictions", "felony", "offence", "offense")):
            if isinstance(va.criminal_history, dict):
                has_conv = va.criminal_history.get("has_conviction")
                if isinstance(has_conv, bool):
                    return "Yes" if has_conv else "No"
                if va.criminal_history.get("answer"):
                    return str(va.criminal_history["answer"])
            return "No"

        # 5. Relocation
        if any(kw in q for kw in ("relocat", "commute", "willing to move")):
            val = (
                prefs.willing_to_relocate
                if prefs is not None and prefs.willing_to_relocate
                else screening.get("willing_to_relocate", True)
            )
            return "Yes" if val else "No"

        # 6. Care / healthcare work experience
        if any(kw in q for kw in ("work in care", "worked in care", "care experience", "care sector", "healthcare", "support worker")):
            val = screening.get("worked_in_care", True)
            return "Yes" if val else "No"

        # 7. General relevant experience
        if any(kw in q for kw in ("experience", "worked before", "previous role", "background in")):
            val = screening.get("has_relevant_experience", True)
            return "Yes" if val else "No"

        # 8. Working hours (20-40 hrs / weekly hours / full-time)
        if any(kw in q for kw in ("20-40", "20 to 40", "hours per week", "weekly hours", "full-time", "full time", "part-time", "hours a week", "work hours")):
            val = screening.get("available_20_to_40_hours", True)
            return "Yes" if val else "No"

        # 9. Weekend / shift availability
        if any(kw in q for kw in ("weekend", "weekends", "saturday", "sunday", "shift", "shifts", "nights", "flexible hours")):
            val = screening.get("available_weekends", True)
            return "Yes" if val else "No"

        # 10. Demographic / EEO
        if any(
            kw in q
            for kw in (
                "disability",
                "ethnicity",
                "race",
                "gender",
                "sexual orientation",
                "veteran",
                "equal opportunity",
                "eeo",
            )
        ):
            if isinstance(va.demographic, dict):
                for key in ("disability", "ethnicity", "race", "gender", "veteran"):
                    if key in q and va.demographic.get(key):
                        return str(va.demographic[key])
                if va.demographic.get("default"):
                    return str(va.demographic["default"])
            return "Prefer not to say"

        # 11. Legal / accuracy declarations
        if any(kw in q for kw in ("legally binding", "certify that", "i confirm that", "accurate and complete", "declaration", "agree to")):
            val = screening.get("confirm_declarations", True)
            return "Yes" if val else "No"

        return None

    @staticmethod
    def _extract_field_keys(field: Any) -> list[str]:
        """Extract provider field keys (e.g. question_12345) from a field spec."""
        keys: list[str] = []
        if not isinstance(field, dict):
            return keys
        if field.get("name"):
            keys.append(str(field["name"]))
        for sub in field.get("fields") or []:
            if isinstance(sub, dict) and sub.get("name"):
                keys.append(str(sub["name"]))
        return keys

    async def enrich_job_application_fields(self, job: Job) -> Job:
        """Adzuna listings don't expose employer application questions; nothing to fetch."""
        return job

    async def prepare_application(
        self,
        *,
        user_id: str,
        job: Job,
        profile: CandidateProfile,
        match_id: str | None,
        cv_doc: Document,
        cover_doc: Document,
        cover_letter_text: str = "",
        auto_answer_sensitive: bool = True,
    ) -> Application:
        existing = await Application.find_one(
            Application.user_id == user_id,
            Application.job_id == str(job.id),
        )
        if existing and existing.status in SUBMITTED_LIKE:
            return existing

        # Draft answers for known fields
        fields = job.application_fields or []
        sensitive: list[str] = []
        auto_answered_sensitive: dict[str, Any] = {}
        safe_questions: list[str] = []

        answers: dict[str, Any] = {
            "first_name": (profile.personal.full_name or "").split(" ")[0],
            "last_name": " ".join((profile.personal.full_name or "").split(" ")[1:]) or "",
            "email": profile.personal.email,
            "phone": profile.personal.phone,
            "location": profile.personal.location,
            "linkedin": profile.personal.linkedin_url,
            "cover_letter_text": cover_letter_text,
        }

        prefs = await JobPreferences.find_one(JobPreferences.user_id == user_id)
        va = profile.verified_answers
        screening = va.screening if isinstance(va.screening, dict) else {}

        # Populate canonical verified answers for browser/portal form filling
        req_sponsorship = (
            prefs.requires_sponsorship
            if prefs and prefs.requires_sponsorship is not None
            else profile.personal.requires_sponsorship
        )
        if req_sponsorship is None and isinstance(va.visa_sponsorship, dict):
            req_sponsorship = va.visa_sponsorship.get("requires_sponsorship")
        if req_sponsorship is not None:
            answers["requires_sponsorship"] = "Yes" if req_sponsorship else "No"

        rtw_auth = (
            va.right_to_work.get("authorized")
            if isinstance(va.right_to_work, dict)
            else None
        )
        if isinstance(rtw_auth, bool):
            answers["right_to_work"] = "Yes" if rtw_auth else "No"
        elif profile.personal.right_to_work_countries:
            answers["right_to_work"] = "Yes"

        has_conv = (
            va.criminal_history.get("has_conviction")
            if isinstance(va.criminal_history, dict)
            else False
        )
        answers["has_criminal_conviction"] = "Yes" if has_conv else "No"
        answers["willing_to_relocate"] = (
            "Yes"
            if (
                (prefs.willing_to_relocate if prefs else False)
                or screening.get("willing_to_relocate", True)
            )
            else "No"
        )
        answers["has_relevant_experience"] = (
            "Yes" if screening.get("has_relevant_experience", True) else "No"
        )
        answers["worked_in_care"] = (
            "Yes" if screening.get("worked_in_care", True) else "No"
        )
        answers["available_20_to_40_hours"] = (
            "Yes" if screening.get("available_20_to_40_hours", True) else "No"
        )
        answers["available_weekends"] = (
            "Yes" if screening.get("available_weekends", True) else "No"
        )
        answers["demographic_default"] = (
            (va.demographic.get("default") if isinstance(va.demographic, dict) else None)
            or "Prefer not to say"
        )
        answers["confirm_declarations"] = (
            "Yes" if screening.get("confirm_declarations", True) else "No"
        )

        if not auto_answer_sensitive:
            # Without these keys the browser adapter stops at sensitive questions for human review.
            for key in (
                "requires_sponsorship",
                "right_to_work",
                "has_criminal_conviction",
                "demographic_default",
                "confirm_declarations",
            ):
                answers.pop(key, None)

        # Merge verified answers for non-sensitive known keys
        answers.update(profile.verified_answers.custom)

        for field in fields:
            label = (
                field.get("label")
                or field.get("text")
                or field.get("name")
                or str(field)
            )
            label_str = str(label)
            is_sensitive = self.is_sensitive_question(label_str)
            verified = (
                self._resolve_verified_sensitive_answer(label_str, profile, prefs)
                if auto_answer_sensitive or not is_sensitive
                else None
            )
            if verified is not None:
                answers[label_str] = verified
                if is_sensitive:
                    auto_answered_sensitive[label_str] = verified
                for fk in self._extract_field_keys(field):
                    answers[fk] = verified
            elif is_sensitive:
                sensitive.append(label_str)
            else:
                safe_questions.append(label_str)

        if safe_questions:
            try:
                draft = await openrouter_service.complete_structured(
                    user_id=user_id,
                    task_type="application_answers",
                    system_prompt=APPLICATION_ANSWERS_SYSTEM,
                    user_prompt=(
                        f"Profile: {profile.personal.model_dump()}\n"
                        f"Summary: {profile.professional_summary}\n"
                        f"Skills: {profile.skills}\n"
                        f"Questions to answer (non-sensitive only):\n"
                        + "\n".join(f"- {q}" for q in safe_questions[:30])
                    ),
                    response_model=AnswerDraft,
                    prompt_version=PROMPT_VERSION,
                )
                answers.update(draft.answers)
                sensitive.extend(draft.requires_human)
            except Exception:
                logger.exception("Answer drafting failed — continuing with base fields")

        status = ApplicationStatus.READY_FOR_REVIEW
        intervention = ""
        requires_external = False
        if sensitive:
            status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
            intervention = "Sensitive questions require verified human answers"

        now = datetime.now(timezone.utc)
        if existing:
            app = existing
            app.status = status
            app.tailored_cv_document_id = str(cv_doc.id)
            app.cover_letter_document_id = str(cover_doc.id)
            app.application_answers = answers
            app.auto_answered_sensitive = auto_answered_sensitive
            app.sensitive_questions_pending = list(dict.fromkeys(sensitive))
            app.intervention_reason = intervention
            app.requires_external_completion = requires_external
            app.application_url = job.application_url
            app.updated_at = now
            await app.save()
        else:
            app = Application(
                user_id=user_id,
                job_id=str(job.id),
                match_id=match_id,
                provider=job.provider,
                employer_name=job.employer_name,
                job_title=job.title,
                status=status,
                tailored_cv_document_id=str(cv_doc.id),
                cover_letter_document_id=str(cover_doc.id),
                application_answers=answers,
                auto_answered_sensitive=auto_answered_sensitive,
                sensitive_questions_pending=list(dict.fromkeys(sensitive)),
                intervention_reason=intervention,
                requires_external_completion=requires_external,
                application_url=job.application_url,
            )
            await app.insert()

        await ApplicationEvent(
            application_id=str(app.id),
            user_id=user_id,
            event_type="prepared",
            description=f"Application prepared with status {status.value}",
        ).insert()

        return app

    async def mark_assisted(self, application: Application, job: Job) -> Application:
        """Hand the application to the user for a manual submission with its tailored documents."""
        application.status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
        application.intervention_reason = ASSISTED_REASON
        application.requires_external_completion = True
        application.application_url = job.application_url or application.application_url
        application.error_message = ""
        application.updated_at = datetime.now(timezone.utc)
        await application.save()
        await ApplicationEvent(
            application_id=str(application.id),
            user_id=application.user_id,
            event_type="awaiting_human",
            description=ASSISTED_REASON,
            metadata={"url": application.application_url},
        ).insert()
        return application

    async def submit(
        self,
        *,
        application: Application,
        profile: CandidateProfile,
        job: Job,
    ) -> Application:
        """Submit only with authoritative confirmation. Idempotent."""
        if application.status == ApplicationStatus.SUBMITTED:
            return application

        if application.status in (
            ApplicationStatus.SUBMITTING,
            ApplicationStatus.CONFIRMATION_PENDING,
        ):
            # Uncertain prior attempt — do not blindly retry
            raise SubmissionError(
                "Prior submission is pending confirmation. "
                "Verify employer status before retrying."
            )

        if application.sensitive_questions_pending:
            application.status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
            application.intervention_reason = "Unresolved sensitive questions"
            await application.save()
            raise SubmissionError("Cannot submit with unresolved sensitive questions")

        if job.provider == JobProvider.ADZUNA:
            # Adzuna redirect links block automated browsers, so the browser agent never
            # runs for them. The user submits on the employer site and marks it submitted.
            return await self.mark_assisted(application, job)

        idempotency_key = application.submission_idempotency_key or secrets.token_hex(16)
        application.submission_idempotency_key = idempotency_key
        application.status = ApplicationStatus.SUBMITTING
        application.updated_at = datetime.now(timezone.utc)
        await application.save()

        await ApplicationEvent(
            application_id=str(application.id),
            user_id=application.user_id,
            event_type="submitting",
            description="Submission started",
            metadata={"idempotency_key": idempotency_key},
        ).insert()

        try:
            return await self._browser_or_external(application, job)
        except SubmissionError as exc:
            application.status = ApplicationStatus.SUBMISSION_FAILED
            application.error_message = str(exc.message if hasattr(exc, "message") else exc)
            application.updated_at = datetime.now(timezone.utc)
            await application.save()
            await ApplicationEvent(
                application_id=str(application.id),
                user_id=application.user_id,
                event_type="submission_failed",
                description=application.error_message,
            ).insert()
            raise
        except Exception as exc:
            # Uncertain outcome — do not allow blind retry
            application.status = ApplicationStatus.CONFIRMATION_PENDING
            application.error_message = f"Uncertain submission outcome: {exc}"
            application.updated_at = datetime.now(timezone.utc)
            await application.save()
            await ApplicationEvent(
                application_id=str(application.id),
                user_id=application.user_id,
                event_type="confirmation_pending",
                description=application.error_message,
            ).insert()
            raise SubmissionError(
                "Submission outcome uncertain. Verify with employer before retrying."
            ) from exc

    async def _browser_or_external(self, application: Application, job: Job) -> Application:
        """Generic browser adapter — stops on CAPTCHA/security/sensitive controls."""
        try:
            from app.integrations.browser_adapter import browser_adapter

            resume_bytes = None
            cover_bytes = None
            if application.tailored_cv_document_id:
                cv_doc = await Document.get(application.tailored_cv_document_id)
                if cv_doc:
                    resume_bytes = storage_service.download(cv_doc.r2_storage_key)
            if application.cover_letter_document_id:
                cl_doc = await Document.get(application.cover_letter_document_id)
                if cl_doc:
                    cover_bytes = storage_service.download(cl_doc.r2_storage_key)

            result = await browser_adapter.attempt_submit(
                application_url=job.application_url or application.application_url,
                answers=application.application_answers,
                resume_bytes=resume_bytes,
                cover_letter_bytes=cover_bytes,
            )
            if result.get("blocked"):
                application.status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
                application.intervention_reason = result.get(
                    "reason", "Browser automation blocked by security control"
                )
                application.requires_external_completion = True
                application.application_url = job.application_url
                application.updated_at = datetime.now(timezone.utc)
                await application.save()
                await ApplicationEvent(
                    application_id=str(application.id),
                    user_id=application.user_id,
                    event_type="awaiting_human",
                    description=application.intervention_reason,
                ).insert()
                return application
            if result.get("confirmed"):
                application.status = ApplicationStatus.SUBMITTED
                application.submission_confirmation = result.get(
                    "confirmation", "browser_confirmed"
                )
                application.submitted_at = datetime.now(timezone.utc)
                application.error_message = ""
                application.updated_at = datetime.now(timezone.utc)
                await application.save()
                await ApplicationEvent(
                    application_id=str(application.id),
                    user_id=application.user_id,
                    event_type="submitted",
                    description="Application submitted via browser with success confirmation",
                    metadata={"url": result.get("url")},
                ).insert()
                return application
            if result.get("uncertain"):
                application.status = ApplicationStatus.CONFIRMATION_PENDING
                application.error_message = result.get(
                    "reason", "Browser submit outcome uncertain"
                )
                application.application_url = job.application_url
                application.updated_at = datetime.now(timezone.utc)
                await application.save()
                await ApplicationEvent(
                    application_id=str(application.id),
                    user_id=application.user_id,
                    event_type="confirmation_pending",
                    description=application.error_message,
                    metadata={"url": result.get("url")},
                ).insert()
                return application
        except Exception as exc:
            logger.warning("Browser adapter unavailable: %s", exc)

        application.status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
        application.requires_external_completion = True
        application.intervention_reason = "Unsupported portal — complete externally"
        application.application_url = job.application_url
        application.updated_at = datetime.now(timezone.utc)
        await application.save()
        return application


application_agent = ApplicationSubmissionAgent()
