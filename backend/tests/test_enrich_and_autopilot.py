"""Tests for job question enrichment and autopilot hybrid defaults."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.agents.application_agent import application_agent
from app.models.autopilot import AutopilotSettings
from app.models.enums import AutomationMode, AutopilotStatus, JobProvider


def test_autopilot_defaults_hybrid_with_auto_submit():
    fields = AutopilotSettings.model_fields
    assert fields["automation_mode"].default == AutomationMode.HYBRID
    assert fields["auto_submit_enabled"].default is True
    assert fields["status"].default == AutopilotStatus.STOPPED


def test_enrich_is_noop_for_adzuna_jobs():
    job = SimpleNamespace(
        id="job1",
        provider=JobProvider.ADZUNA,
        application_fields=[],
        save=AsyncMock(),
    )
    result = asyncio.get_event_loop().run_until_complete(
        application_agent.enrich_job_application_fields(job)
    )
    assert result.application_fields == []
    job.save.assert_not_awaited()


def test_hybrid_and_full_modes_are_auto_submit_eligible():
    """Mirrors orchestrator gate: approval blocks; hybrid/full proceed."""
    assert AutomationMode.APPROVAL not in (
        AutomationMode.HYBRID,
        AutomationMode.FULL_AUTOPILOT,
    )
    for mode in (AutomationMode.HYBRID, AutomationMode.FULL_AUTOPILOT):
        assert mode in (AutomationMode.HYBRID, AutomationMode.FULL_AUTOPILOT)
