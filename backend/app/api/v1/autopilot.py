"""Autopilot control endpoints."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.core.deps import CurrentUser
from app.models.autopilot import AgentTask, AutopilotSettings
from app.models.enums import AutopilotStatus
from app.models.profile import CandidateProfile
from app.services.rematch import fresh_start, queue_rematch
from app.schemas.autopilot import AutopilotSettingsUpdate, AutopilotStatusResponse

router = APIRouter()


async def _get_or_create(user_id: str) -> AutopilotSettings:
    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == user_id)
    if settings is None:
        settings = AutopilotSettings(user_id=user_id)
        await settings.insert()
    return settings


def _to_response(s: AutopilotSettings, tasks: list | None = None) -> AutopilotStatusResponse:
    return AutopilotStatusResponse(
        status=s.status,
        automation_mode=s.automation_mode,
        max_daily_applications=s.max_daily_applications,
        applications_today=s.applications_today,
        auto_submit_enabled=s.auto_submit_enabled,
        min_match_score=s.min_match_score,
        last_discovery_at=s.last_discovery_at,
        next_discovery_at=s.next_discovery_at,
        last_email_check_at=s.last_email_check_at,
        last_error=s.last_error,
        jobs_processed_today=s.jobs_processed_today,
        applications_submitted_total=s.applications_submitted_total,
        emergency_stop=s.emergency_stop,
        recent_tasks=[
            {
                "id": str(t.id),
                "agent": t.agent_name.value,
                "task_type": t.task_type,
                "status": t.status.value,
                "error": t.error_details,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in (tasks or [])
        ],
    )


@router.get("/status", response_model=AutopilotStatusResponse)
async def get_status(user: CurrentUser):
    s = await _get_or_create(str(user.id))
    tasks = (
        await AgentTask.find(AgentTask.user_id == str(user.id))
        .sort(-AgentTask.created_at)
        .limit(20)
        .to_list()
    )
    return _to_response(s, tasks)


async def _require_current_cv(user_id: str) -> CandidateProfile:
    profile = await CandidateProfile.find_one(CandidateProfile.user_id == user_id)
    if profile is None or (
        not profile.original_cv_key
        and not profile.professional_summary
        and not profile.skills
    ):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Upload and review your current CV before starting or restarting Autopilot",
                "code": "validation_error",
            },
        )
    return profile


@router.post("/start", response_model=AutopilotStatusResponse)
async def start_autopilot(user: CurrentUser):
    await _require_current_cv(str(user.id))

    s = await _get_or_create(str(user.id))
    s.status = AutopilotStatus.RUNNING
    s.emergency_stop = False
    s.last_error = ""
    s.next_discovery_at = datetime.now(timezone.utc) + timedelta(
        seconds=get_settings().job_discovery_interval
    )
    s.updated_at = datetime.now(timezone.utc)
    await s.save()

    await _fresh_kickoff(str(user.id))
    return _to_response(s)


async def _fresh_kickoff(user_id: str) -> None:
    """Clear unsubmitted work, then discover, re-match everything, and run the pipeline."""
    await fresh_start(user_id)
    try:
        from app.workers.tasks import discover_jobs

        discover_jobs.delay()
    except Exception:
        # Redis may be unavailable in local/dev — status still updated
        pass
    # The pipeline (prepare + Telegram approval) runs after re-matching finishes
    queue_rematch(user_id, run_pipeline=True)


@router.post("/pause", response_model=AutopilotStatusResponse)
async def pause_autopilot(user: CurrentUser):
    s = await _get_or_create(str(user.id))
    s.status = AutopilotStatus.PAUSED
    s.updated_at = datetime.now(timezone.utc)
    await s.save()
    return _to_response(s)


@router.post("/resume", response_model=AutopilotStatusResponse)
async def resume_autopilot(user: CurrentUser):
    await _require_current_cv(str(user.id))

    s = await _get_or_create(str(user.id))
    if s.emergency_stop:
        raise HTTPException(
            status_code=400,
            detail={"message": "Clear emergency stop before resuming", "code": "validation_error"},
        )
    s.status = AutopilotStatus.RUNNING
    s.updated_at = datetime.now(timezone.utc)
    await s.save()

    await _fresh_kickoff(str(user.id))
    return _to_response(s)


@router.post("/stop", response_model=AutopilotStatusResponse)
async def stop_autopilot(user: CurrentUser):
    """Emergency Stop Autopilot control."""
    s = await _get_or_create(str(user.id))
    s.status = AutopilotStatus.STOPPED
    s.emergency_stop = True
    s.updated_at = datetime.now(timezone.utc)
    await s.save()
    return _to_response(s)


@router.patch("/settings", response_model=AutopilotStatusResponse)
async def update_settings(user: CurrentUser, body: AutopilotSettingsUpdate):
    from app.models.enums import AutomationMode

    s = await _get_or_create(str(user.id))
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(s, key, value)
    # Hybrid and Full Autopilot both auto-submit non-sensitive apps
    if "automation_mode" in data and "auto_submit_enabled" not in data:
        s.auto_submit_enabled = s.automation_mode in (
            AutomationMode.HYBRID,
            AutomationMode.FULL_AUTOPILOT,
        )
    s.updated_at = datetime.now(timezone.utc)
    await s.save()
    return _to_response(s)
