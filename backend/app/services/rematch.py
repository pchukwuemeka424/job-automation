"""Helpers for keeping job matches in sync with the user's current CV and preferences."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from beanie.operators import In

from app.models.application import Application, ApplicationEvent
from app.models.enums import ApplicationStatus
from app.models.job import JobMatch
from app.models.preferences import JobPreferences
from app.models.profile import CandidateProfile

logger = logging.getLogger(__name__)

_EARLY_APP_STATUSES = {ApplicationStatus.DISCOVERED, ApplicationStatus.MATCHED}

# Applications that were never sent to an employer and can be rebuilt from scratch
UNSUBMITTED_APP_STATUSES = [
    ApplicationStatus.DISCOVERED,
    ApplicationStatus.MATCHED,
    ApplicationStatus.PREPARING,
    ApplicationStatus.READY_FOR_REVIEW,
    ApplicationStatus.AWAITING_CREDENTIALS,
    ApplicationStatus.AWAITING_HUMAN_INTERVENTION,
    ApplicationStatus.SUBMISSION_FAILED,
]


async def fresh_start(user_id: str) -> dict[str, int]:
    """Clear unsubmitted applications and all non-rejected matches for a clean Autopilot run.

    Submitted, in-flight, and employer-responded applications are kept, along with their
    matches, so nothing already sent to an employer is lost or re-applied to.
    """
    pending = await Application.find(
        Application.user_id == user_id,
        In(Application.status, UNSUBMITTED_APP_STATUSES),
    ).to_list()
    pending_ids = [str(a.id) for a in pending]
    if pending_ids:
        await ApplicationEvent.find(
            In(ApplicationEvent.application_id, pending_ids)
        ).delete()
        for app in pending:
            await app.delete()

    kept_apps = await Application.find(Application.user_id == user_id).to_list()
    protected_job_ids = {a.job_id for a in kept_apps}

    matches = await JobMatch.find(
        JobMatch.user_id == user_id,
        JobMatch.user_rejected == False,  # noqa: E712
    ).to_list()
    deleted_matches = 0
    for m in matches:
        if m.job_id in protected_job_ids:
            continue
        await m.delete()
        deleted_matches += 1

    logger.info(
        "Fresh start for %s: removed %s applications and %s matches",
        user_id,
        len(pending),
        deleted_matches,
    )
    return {"applications_removed": len(pending), "matches_removed": deleted_matches}


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def current_version(
    profile: Optional[CandidateProfile], prefs: Optional[JobPreferences]
) -> Optional[datetime]:
    """Latest change time across the CV/profile and preferences."""
    stamps = [
        s
        for s in (
            _aware(profile.updated_at) if profile else None,
            _aware(prefs.updated_at) if prefs else None,
        )
        if s is not None
    ]
    return max(stamps) if stamps else None


def is_current(match: JobMatch, version: Optional[datetime]) -> bool:
    if version is None:
        return True
    stamp = _aware(match.profile_version)
    return stamp is not None and stamp >= version


async def load_current_version(user_id: str) -> Optional[datetime]:
    profile = await CandidateProfile.find_one(CandidateProfile.user_id == user_id)
    prefs = await JobPreferences.find_one(JobPreferences.user_id == user_id)
    return current_version(profile, prefs)


async def reset_stale_matches(user_id: str) -> int:
    """Delete matches scored against an older CV/preferences version.

    Rejected matches and matches whose application has progressed past MATCHED are kept.
    """
    version = await load_current_version(user_id)
    if version is None:
        return 0

    matches = await JobMatch.find(
        JobMatch.user_id == user_id,
        JobMatch.user_rejected == False,  # noqa: E712
    ).to_list()
    stale = [m for m in matches if not is_current(m, version)]
    if not stale:
        return 0

    job_ids = [m.job_id for m in stale]
    active_apps = await Application.find(
        Application.user_id == user_id,
        In(Application.job_id, job_ids),
    ).to_list()
    protected = {a.job_id for a in active_apps if a.status not in _EARLY_APP_STATUSES}

    deleted = 0
    for m in stale:
        if m.job_id in protected:
            continue
        await m.delete()
        deleted += 1
    logger.info("Removed %s stale matches for user %s", deleted, user_id)
    return deleted


REMATCH_FLAG_TTL_SECONDS = 1800


def _rematch_flag_key(user_id: str) -> str:
    return f"careeros:rematching:{user_id}"


def _redis():
    import redis

    from app.config import get_settings

    return redis.Redis.from_url(get_settings().redis_url)


def set_rematching(user_id: str, active: bool) -> None:
    try:
        client = _redis()
        if active:
            client.set(_rematch_flag_key(user_id), "1", ex=REMATCH_FLAG_TTL_SECONDS)
        else:
            client.delete(_rematch_flag_key(user_id))
    except Exception:
        logger.debug("Could not update rematch flag for %s", user_id)


def is_rematching(user_id: str) -> bool:
    try:
        return bool(_redis().exists(_rematch_flag_key(user_id)))
    except Exception:
        return False


def queue_rematch(user_id: str, run_pipeline: bool = False) -> None:
    """Queue a background re-match; silently skipped if the broker is unavailable.

    With run_pipeline, the Autopilot pipeline runs after re-matching so the two never
    score the same jobs concurrently.
    """
    try:
        from app.workers.tasks import rematch_user_jobs

        set_rematching(user_id, True)
        rematch_user_jobs.delay(user_id, run_pipeline)
    except Exception:
        set_rematching(user_id, False)
        logger.warning("Could not queue rematch for %s", user_id)
