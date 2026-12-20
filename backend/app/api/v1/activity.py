"""Activity, notifications, and analytics endpoints."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.core.deps import CurrentUser
from app.models.application import Application
from app.models.autopilot import AgentTask, AutopilotSettings
from app.models.enums import ApplicationStatus
from app.models.job import Job, JobMatch
from app.models.notification import Notification
from app.services.openrouter import openrouter_service

router = APIRouter()


@router.get("/activity")
async def get_activity(user: CurrentUser, limit: int = Query(50, ge=1, le=200)):
    tasks = (
        await AgentTask.find(AgentTask.user_id == str(user.id))
        .sort(-AgentTask.created_at)
        .limit(limit)
        .to_list()
    )
    notifications = (
        await Notification.find(Notification.user_id == str(user.id))
        .sort(-Notification.created_at)
        .limit(limit)
        .to_list()
    )
    return {
        "tasks": [
            {
                "id": str(t.id),
                "agent": t.agent_name.value,
                "task_type": t.task_type,
                "status": t.status.value,
                "error": t.error_details,
                "created_at": t.created_at.isoformat(),
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in tasks
        ],
        "notifications": [
            {
                "id": str(n.id),
                "type": n.notification_type,
                "title": n.title,
                "message": n.message,
                "read": n.read,
                "link": n.link,
                "created_at": n.created_at.isoformat(),
            }
            for n in notifications
        ],
    }


@router.get("/notifications")
async def get_notifications(
    user: CurrentUser,
    unread_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
):
    filters = [Notification.user_id == str(user.id)]
    if unread_only:
        filters.append(Notification.read == False)  # noqa: E712
    items = (
        await Notification.find(*filters)
        .sort(-Notification.created_at)
        .limit(limit)
        .to_list()
    )
    return {
        "items": [
            {
                "id": str(n.id),
                "type": n.notification_type,
                "title": n.title,
                "message": n.message,
                "read": n.read,
                "link": n.link,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ]
    }


@router.post("/notifications/{notification_id}/read")
async def mark_read(notification_id: str, user: CurrentUser):
    n = await Notification.get(notification_id)
    if n and n.user_id == str(user.id):
        n.read = True
        await n.save()
    return {"ok": True}


@router.get("/analytics")
async def get_analytics(user: CurrentUser):
    uid = str(user.id)
    jobs_total = await Job.find(Job.is_expired == False).count()  # noqa: E712
    matches = await JobMatch.find(
        JobMatch.user_id == uid, JobMatch.user_rejected == False  # noqa: E712
    ).count()
    apps = await Application.find(Application.user_id == uid).to_list()

    by_status: dict[str, int] = {}
    for a in apps:
        by_status[a.status.value] = by_status.get(a.status.value, 0) + 1

    submitted = by_status.get(ApplicationStatus.SUBMITTED.value, 0)
    awaiting = (
        by_status.get(ApplicationStatus.READY_FOR_REVIEW.value, 0)
        + by_status.get(ApplicationStatus.AWAITING_HUMAN_INTERVENTION.value, 0)
        + by_status.get(ApplicationStatus.AWAITING_CREDENTIALS.value, 0)
    )
    responses = by_status.get(ApplicationStatus.EMPLOYER_RESPONSE_RECEIVED.value, 0)
    prepared = sum(
        by_status.get(s, 0)
        for s in [
            ApplicationStatus.PREPARING.value,
            ApplicationStatus.READY_FOR_REVIEW.value,
            ApplicationStatus.AWAITING_CREDENTIALS.value,
            ApplicationStatus.AWAITING_HUMAN_INTERVENTION.value,
            ApplicationStatus.SUBMITTED.value,
        ]
    )

    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == uid)
    spend = await openrouter_service.get_daily_spend(uid)
    trend = await _daily_trend(uid, apps)

    return {
        "autopilot_status": settings.status.value if settings else "stopped",
        "jobs_discovered": jobs_total,
        "suitable_matches": matches,
        "applications_prepared": prepared,
        "applications_submitted": submitted,
        "applications_awaiting_review": awaiting,
        "employer_responses": responses,
        "daily_ai_spend_usd": round(spend, 4),
        "applications_by_status": by_status,
        "applications_today": settings.applications_today if settings else 0,
        "jobs_processed_today": settings.jobs_processed_today if settings else 0,
        **trend,
    }


TREND_DAYS = 14
TREND_KEYS = ("discovered", "matched", "prepared", "submitted", "awaiting", "responses")


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


async def _daily_trend(uid: str, apps: list[Application]) -> dict:
    """Per-day counts for the last TREND_DAYS days plus 7-day vs previous 7-day totals."""
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=TREND_DAYS - 1)
    since = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)
    days = [start + timedelta(days=i) for i in range(TREND_DAYS)]
    buckets = {d: dict.fromkeys(TREND_KEYS, 0) for d in days}

    def bump(when: datetime | None, key: str) -> None:
        when = _as_utc(when)
        if when and when >= since:
            day = when.date()
            if day in buckets:
                buckets[day][key] += 1

    jobs = await Job.find(Job.discovered_at >= since).project(_DiscoveredAt).to_list()
    for j in jobs:
        bump(j.discovered_at, "discovered")

    matches = await JobMatch.find(
        JobMatch.user_id == uid, JobMatch.created_at >= since
    ).to_list()
    for m in matches:
        bump(m.created_at, "matched")

    awaiting_statuses = {
        ApplicationStatus.READY_FOR_REVIEW,
        ApplicationStatus.AWAITING_HUMAN_INTERVENTION,
        ApplicationStatus.AWAITING_CREDENTIALS,
    }
    for a in apps:
        bump(a.created_at, "prepared")
        bump(a.submitted_at, "submitted")
        if a.status in awaiting_statuses:
            bump(a.created_at, "awaiting")
        if a.status == ApplicationStatus.EMPLOYER_RESPONSE_RECEIVED:
            bump(a.updated_at, "responses")

    daily = [{"date": d.isoformat(), **buckets[d]} for d in days]
    last_7 = {k: sum(row[k] for row in daily[-7:]) for k in TREND_KEYS}
    prev_7 = {k: sum(row[k] for row in daily[-14:-7]) for k in TREND_KEYS}
    return {"daily": daily, "last_7_days": last_7, "previous_7_days": prev_7}


class _DiscoveredAt(BaseModel):
    discovered_at: datetime
