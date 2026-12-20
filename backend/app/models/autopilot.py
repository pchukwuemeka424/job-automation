"""Autopilot settings and agent task models."""

from datetime import datetime, timezone
from typing import Any, Optional

from beanie import Document, Indexed
from pydantic import Field
from pymongo import IndexModel

from app.models.enums import AgentName, AutomationMode, AutopilotStatus, TaskStatus


class AutopilotSettings(Document):
    user_id: Indexed(str, unique=True)
    status: AutopilotStatus = AutopilotStatus.STOPPED
    automation_mode: AutomationMode = AutomationMode.HYBRID
    max_daily_applications: int = 10
    applications_today: int = 0
    applications_today_date: Optional[str] = None  # YYYY-MM-DD
    auto_submit_enabled: bool = True
    min_match_score: float = 0.7
    last_discovery_at: Optional[datetime] = None
    next_discovery_at: Optional[datetime] = None
    last_email_check_at: Optional[datetime] = None
    last_error: str = ""
    jobs_processed_today: int = 0
    applications_submitted_total: int = 0
    emergency_stop: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "autopilot_settings"
        indexes = [
            IndexModel([("user_id", 1)], unique=True),
            IndexModel([("status", 1)]),
        ]


class AgentTask(Document):
    user_id: Optional[str] = None
    agent_name: AgentName
    task_type: str
    status: TaskStatus = TaskStatus.PENDING
    input_ref: dict[str, Any] = Field(default_factory=dict)
    output_ref: dict[str, Any] = Field(default_factory=dict)
    error_details: str = ""
    retry_count: int = 0
    max_retries: int = 3
    celery_task_id: Optional[str] = None
    run_id: Optional[str] = None
    node_id: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "agent_tasks"
        indexes = [
            IndexModel([("user_id", 1), ("created_at", -1)]),
            IndexModel([("status", 1), ("agent_name", 1)]),
            IndexModel([("celery_task_id", 1)], sparse=True),
            IndexModel([("node_id", 1), ("created_at", -1)]),
            IndexModel([("run_id", 1)], sparse=True),
        ]
