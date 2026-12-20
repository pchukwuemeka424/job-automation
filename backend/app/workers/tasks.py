"""Celery task definitions. Autopilot continues when users are logged out."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _run(coro):
    """Run async coroutine in sync Celery worker."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


async def _ensure_db():
    from app.database import connect_db

    await connect_db()


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, name="app.workers.tasks.discover_jobs")
def discover_jobs(self, run_id: str | None = None, user_id: str | None = None):
    async def _inner():
        await _ensure_db()
        from app.agents.orchestrator import orchestrator

        return await orchestrator.run_discovery(run_id=run_id, user_id=user_id)

    try:
        result = _run(_inner())
        logger.info("Discovery complete: %s", result)
        return result
    except Exception as exc:
        logger.exception("Discovery failed")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=2,
    default_retry_delay=120,
    name="app.workers.tasks.run_user_pipeline",
)
def run_user_pipeline(self, user_id: str, run_id: str | None = None, force: bool = False):
    async def _inner():
        await _ensure_db()
        from app.agents.orchestrator import orchestrator

        return await orchestrator.run_user_pipeline(user_id, run_id=run_id, force=force)

    try:
        return _run(_inner())
    except Exception as exc:
        logger.exception("Pipeline failed for %s", user_id)
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=1,
    default_retry_delay=60,
    name="app.workers.tasks.rematch_user_jobs",
)
def rematch_user_jobs(self, user_id: str, run_pipeline: bool = False):
    """Re-score all open jobs against the user's current CV and preferences."""
    async def _inner():
        await _ensure_db()
        from app.agents.orchestrator import orchestrator

        return await orchestrator.rematch_all(user_id)

    from app.services.rematch import set_rematching

    try:
        result = _run(_inner())
    except Exception as exc:
        logger.exception("Rematch failed for %s", user_id)
        set_rematching(user_id, False)
        raise self.retry(exc=exc)

    set_rematching(user_id, False)
    if run_pipeline:
        run_user_pipeline.delay(user_id)
    return result


@celery_app.task(name="app.workers.tasks.run_all_autopilot_pipelines")
def run_all_autopilot_pipelines():
    async def _inner():
        await _ensure_db()
        from app.models.autopilot import AutopilotSettings
        from app.models.enums import AutopilotStatus

        running = await AutopilotSettings.find(
            AutopilotSettings.status == AutopilotStatus.RUNNING,
            AutopilotSettings.emergency_stop == False,  # noqa: E712
        ).to_list()
        queued = 0
        for s in running:
            run_user_pipeline.delay(s.user_id)
            queued += 1
        return {"queued": queued}

    return _run(_inner())


@celery_app.task(name="app.workers.tasks.monitor_all_emails")
def monitor_all_emails():
    async def _inner():
        await _ensure_db()
        from app.integrations.gmail import gmail_service
        from app.models.ai_usage import GmailIntegration
        from app.models.autopilot import AutopilotSettings
        from app.models.enums import AutopilotStatus

        from app.agents.orchestrator import orchestrator
        from app.models.enums import AgentName
        from app.services.pipeline_workflow import RESPONSE_MONITOR, active_nodes, get_or_create_workflow

        integrations = await GmailIntegration.find(GmailIntegration.connected == True).to_list()  # noqa: E712
        processed = 0
        for integ in integrations:
            workflow = await get_or_create_workflow(integ.user_id)
            if RESPONSE_MONITOR not in active_nodes(workflow):
                continue
            task = await orchestrator._start_task(
                integ.user_id, AgentName.RESPONSE_MONITORING, "poll_inbox", node_id=RESPONSE_MONITOR
            )
            try:
                count = await gmail_service.poll_user_inbox(integ.user_id)
                processed += count
                await orchestrator._complete_task(task, {"processed": count})
                settings = await AutopilotSettings.find_one(
                    AutopilotSettings.user_id == integ.user_id
                )
                if settings:
                    settings.last_email_check_at = datetime.now(timezone.utc)
                    await settings.save()
            except Exception as exc:
                logger.exception("Email poll failed for %s", integ.user_id)
                await orchestrator._fail_task(task, str(exc))
        return {"processed": processed}

    return _run(_inner())


@celery_app.task(name="app.workers.tasks.send_daily_summaries")
def send_daily_summaries():
    async def _inner():
        await _ensure_db()
        from datetime import date

        from app.models.application import Application
        from app.models.autopilot import AutopilotSettings
        from app.models.notification import Notification
        from app.services.openrouter import openrouter_service

        settings_list = await AutopilotSettings.find_all().to_list()
        for s in settings_list:
            today = date.today().isoformat()
            apps_today = s.applications_today if s.applications_today_date == today else 0
            spend = await openrouter_service.get_daily_spend(s.user_id)
            await Notification(
                user_id=s.user_id,
                notification_type="daily_summary",
                title="Daily Autopilot Summary",
                message=(
                    f"Status: {s.status.value}. "
                    f"Applications today: {apps_today}. "
                    f"Jobs processed: {s.jobs_processed_today}. "
                    f"AI spend: ${spend:.4f}."
                ),
                link="/overview",
            ).insert()
        return {"sent": len(settings_list)}

    return _run(_inner())


@celery_app.task(name="app.workers.tasks.poll_telegram_approvals")
def poll_telegram_approvals():
    """Poll connected Telegram bots for Approve / Reject button clicks."""
    async def _inner():
        await _ensure_db()
        from app.integrations.telegram import telegram_service
        from app.models.ai_usage import TelegramIntegration

        integrations = await TelegramIntegration.find(
            TelegramIntegration.connected == True  # noqa: E712
        ).to_list()
        handled = 0
        for integ in integrations:
            try:
                handled += await telegram_service.poll_updates(integ)
            except Exception:
                logger.exception("Telegram poll failed for %s", integ.user_id)
        return {"handled": handled}

    return _run(_inner())


@celery_app.task(
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    name="app.workers.tasks.submit_approved_application",
)
def submit_approved_application(self, application_id: str):
    """Submit a user-approved application and send the result to Telegram."""
    async def _inner():
        await _ensure_db()
        from datetime import date

        from app.agents.application_agent import application_agent
        from app.integrations.telegram import telegram_service
        from app.models.application import Application
        from app.models.autopilot import AutopilotSettings
        from app.models.enums import ApplicationStatus
        from app.models.job import Job
        from app.models.notification import Notification
        from app.models.profile import CandidateProfile

        app = await Application.get(application_id)
        if app is None:
            return {"status": "not_found"}

        profile = await CandidateProfile.find_one(
            CandidateProfile.user_id == app.user_id
        )
        job = await Job.get(app.job_id)
        if profile is None or job is None:
            return {"status": "missing_profile_or_job"}

        try:
            result = await application_agent.submit(
                application=app, profile=profile, job=job
            )
            if result.status == ApplicationStatus.SUBMITTED:
                settings = await AutopilotSettings.find_one(
                    AutopilotSettings.user_id == app.user_id
                )
                if settings:
                    today = date.today().isoformat()
                    if settings.applications_today_date != today:
                        settings.applications_today = 0
                        settings.applications_today_date = today
                    settings.applications_today += 1
                    settings.applications_submitted_total += 1
                    await settings.save()
                await Notification(
                    user_id=app.user_id,
                    notification_type="application_submitted",
                    title="Application submitted",
                    message=f"{result.job_title} at {result.employer_name}",
                    link=f"/applications/{result.id}",
                ).insert()
        except Exception as exc:
            logger.exception("Approved submission failed for %s", application_id)
            result = await Application.get(application_id) or app
            if not result.error_message:
                result.error_message = str(exc)

        try:
            await telegram_service.send_submission_result(app.user_id, result)
        except Exception:
            logger.warning("Failed to send Telegram result for %s", application_id)
        return {"status": getattr(result.status, "value", str(result.status))}

    return _run(_inner())
