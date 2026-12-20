"""Celery application configuration."""

from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "careeros",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=600,
    task_time_limit=900,
    broker_connection_retry_on_startup=True,
)

celery_app.conf.beat_schedule = {
    "discover-jobs": {
        "task": "app.workers.tasks.discover_jobs",
        "schedule": float(settings.job_discovery_interval),
    },
    "run-autopilot-pipelines": {
        "task": "app.workers.tasks.run_all_autopilot_pipelines",
        "schedule": 300.0,  # every 5 minutes — only processes running users
    },
    "monitor-emails": {
        "task": "app.workers.tasks.monitor_all_emails",
        "schedule": float(settings.email_monitoring_interval),
    },
    "poll-telegram-approvals": {
        "task": "app.workers.tasks.poll_telegram_approvals",
        "schedule": 15.0,
    },
    "daily-summary": {
        "task": "app.workers.tasks.send_daily_summaries",
        "schedule": crontab(hour=settings.daily_summary_hour, minute=0),
    },
}
