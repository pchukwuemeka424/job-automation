"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    account,
    activity,
    applications,
    autopilot,
    integrations,
    jobs,
    pipeline,
    preferences,
    profile,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(account.router, prefix="/account", tags=["account"])
api_router.include_router(profile.router, prefix="/profile", tags=["profile"])
api_router.include_router(preferences.router, prefix="/preferences", tags=["preferences"])
api_router.include_router(autopilot.router, prefix="/autopilot", tags=["autopilot"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(applications.router, prefix="/applications", tags=["applications"])
api_router.include_router(activity.router, tags=["activity"])
api_router.include_router(integrations.router, prefix="/integrations", tags=["integrations"])
api_router.include_router(pipeline.router, prefix="/pipeline", tags=["pipeline"])
