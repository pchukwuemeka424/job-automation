"""Autopilot schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.enums import AutomationMode, AutopilotStatus


class AutopilotSettingsUpdate(BaseModel):
    automation_mode: Optional[AutomationMode] = None
    max_daily_applications: Optional[int] = Field(default=None, ge=1, le=100)
    auto_submit_enabled: Optional[bool] = None
    min_match_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class AutopilotStatusResponse(BaseModel):
    status: AutopilotStatus
    automation_mode: AutomationMode
    max_daily_applications: int
    applications_today: int
    auto_submit_enabled: bool
    min_match_score: float
    last_discovery_at: Optional[datetime]
    next_discovery_at: Optional[datetime]
    last_email_check_at: Optional[datetime]
    last_error: str
    jobs_processed_today: int
    applications_submitted_total: int
    emergency_stop: bool
    recent_tasks: list[dict] = Field(default_factory=list)
