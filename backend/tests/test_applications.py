"""Assisted submission: Adzuna applications go to the user, and mark-submitted keeps tracking accurate."""

import asyncio
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from app.agents import application_agent as agent_module
from app.agents import response_agent as response_module
from app.agents.application_agent import ASSISTED_REASON, application_agent
from app.agents.response_agent import EmailClassResult, ResponseMonitoringAgent
from app.api.v1 import applications as api
from app.models.enums import ApplicationStatus, EmailClassification, JobProvider
from app.schemas.application import MarkSubmittedRequest

NOW = datetime.now(timezone.utc)


def _run(coro):
    """Run a coroutine on a private loop. asyncio.run() would clear the global loop for other tests."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class _Doc(SimpleNamespace):
    """Stands in for a Beanie document: plain attributes plus an async save()."""

    async def save(self):
        self.saved = True


def _application(**overrides):
    data = dict(
        id="app1",
        user_id="u1",
        job_id="j1",
        provider=JobProvider.ADZUNA,
        employer_name="Care Co",
        job_title="Care Assistant",
        status=ApplicationStatus.READY_FOR_REVIEW,
        tailored_cv_document_id="cv1",
        cover_letter_document_id="cl1",
        application_answers={},
        sensitive_questions_pending=[],
        external_application_ref=None,
        submission_confirmation=None,
        application_url="https://www.adzuna.co.uk/land/ad/1",
        requires_external_completion=False,
        intervention_reason="",
        error_message="",
        submitted_at=None,
        approved_at=None,
        created_at=NOW,
        updated_at=NOW,
    )
    data.update(overrides)
    return _Doc(**data)


@pytest.fixture
def events(monkeypatch):
    """Capture ApplicationEvent inserts instead of writing to MongoDB."""
    recorded = []

    class FakeEvent:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        async def insert(self):
            recorded.append(self.kwargs)

    monkeypatch.setattr(agent_module, "ApplicationEvent", FakeEvent)
    monkeypatch.setattr(api, "ApplicationEvent", FakeEvent)
    monkeypatch.setattr(response_module, "ApplicationEvent", FakeEvent)
    return recorded


# ---------------------------------------------------------------------------
# Adzuna is never sent to the browser agent
# ---------------------------------------------------------------------------


def test_adzuna_submit_is_handed_to_user_without_browser(events, monkeypatch):
    async def browser_must_not_run(*args, **kwargs):
        raise AssertionError("browser agent must not run for Adzuna applications")

    monkeypatch.setattr(application_agent, "_browser_or_external", browser_must_not_run)
    app = _application()
    job = SimpleNamespace(provider=JobProvider.ADZUNA, application_url="https://adzuna.example/job")

    result = _run(application_agent.submit(application=app, profile=None, job=job))

    assert result.status == ApplicationStatus.AWAITING_HUMAN_INTERVENTION
    assert result.intervention_reason == ASSISTED_REASON
    assert result.requires_external_completion is True
    assert result.application_url == "https://adzuna.example/job"
    assert events[-1]["event_type"] == "awaiting_human"


def test_mark_assisted_is_used_by_orchestrator_path(events, monkeypatch):
    """The orchestrator calls mark_assisted directly for Adzuna; it must not touch the browser."""

    async def browser_must_not_run(*args, **kwargs):
        raise AssertionError("browser agent must not run for Adzuna applications")

    monkeypatch.setattr(application_agent, "_browser_or_external", browser_must_not_run)
    app = _application()
    job = SimpleNamespace(provider=JobProvider.ADZUNA, application_url="https://adzuna.example/job")

    result = _run(application_agent.mark_assisted(app, job))

    assert result.status == ApplicationStatus.AWAITING_HUMAN_INTERVENTION
    assert result.intervention_reason == ASSISTED_REASON


def test_sensitive_questions_still_block_assisted_hand_off(events, monkeypatch):
    app = _application(sensitive_questions_pending=["Do you require visa sponsorship?"])
    job = SimpleNamespace(provider=JobProvider.ADZUNA, application_url="https://adzuna.example/job")

    with pytest.raises(Exception, match="sensitive questions"):
        _run(application_agent.submit(application=app, profile=None, job=job))
    assert app.status == ApplicationStatus.AWAITING_HUMAN_INTERVENTION


# ---------------------------------------------------------------------------
# POST /applications/{id}/mark-submitted
# ---------------------------------------------------------------------------


def _wire_mark_submitted(monkeypatch, app, settings):
    async def fake_get(_id):
        return app

    class FakeApplicationModel:
        get = staticmethod(fake_get)

    class FakeSettingsModel:
        user_id = "user_id"

        @staticmethod
        async def find_one(*args, **kwargs):
            return settings

    monkeypatch.setattr(api, "Application", FakeApplicationModel)
    monkeypatch.setattr(api, "AutopilotSettings", FakeSettingsModel)


def _settings(**overrides):
    data = dict(
        user_id="u1",
        applications_today=2,
        applications_today_date=date.today().isoformat(),
        applications_submitted_total=5,
        updated_at=NOW,
    )
    data.update(overrides)
    return _Doc(**data)


def _user():
    return SimpleNamespace(id="u1")


def test_mark_submitted_updates_status_reference_counters_and_events(events, monkeypatch):
    app = _application(
        status=ApplicationStatus.AWAITING_HUMAN_INTERVENTION,
        intervention_reason=ASSISTED_REASON,
        requires_external_completion=True,
    )
    settings = _settings()
    _wire_mark_submitted(monkeypatch, app, settings)

    response = _run(
        api.mark_submitted(
            "app1", _user(), MarkSubmittedRequest(reference="REF-123", note="Sent via form")
        )
    )

    assert response.status == ApplicationStatus.SUBMITTED
    assert app.status == ApplicationStatus.SUBMITTED
    assert app.submission_confirmation == "manual"
    assert app.external_application_ref == "REF-123"
    assert app.submitted_at is not None
    assert app.requires_external_completion is False
    assert app.intervention_reason == ""
    assert settings.applications_today == 3
    assert settings.applications_submitted_total == 6
    assert events[-1]["event_type"] == "submitted"
    assert "REF-123" in events[-1]["description"]
    assert "Sent via form" in events[-1]["description"]


def test_mark_submitted_resets_daily_counter_on_a_new_day(events, monkeypatch):
    app = _application(status=ApplicationStatus.AWAITING_HUMAN_INTERVENTION)
    settings = _settings(applications_today=7, applications_today_date="2000-01-01")
    _wire_mark_submitted(monkeypatch, app, settings)

    _run(api.mark_submitted("app1", _user(), MarkSubmittedRequest()))

    assert settings.applications_today == 1
    assert settings.applications_submitted_total == 6


def test_mark_submitted_is_idempotent_for_already_submitted(events, monkeypatch):
    app = _application(status=ApplicationStatus.SUBMITTED)
    settings = _settings()
    _wire_mark_submitted(monkeypatch, app, settings)

    response = _run(api.mark_submitted("app1", _user(), MarkSubmittedRequest()))

    assert response.status == ApplicationStatus.SUBMITTED
    assert settings.applications_submitted_total == 5
    assert events == []


# ---------------------------------------------------------------------------
# Employer confirmation emails are matched on employer AND job title
# ---------------------------------------------------------------------------


def _result(classification, employer="", title=""):
    return EmailClassResult(
        classification=classification,
        matched_employer=employer,
        matched_job_title=title,
        summary="Employer confirmation",
    )


def _candidate(employer, title, status=ApplicationStatus.SUBMITTED):
    return SimpleNamespace(employer_name=employer, job_title=title, status=status)


def test_confirmation_matches_when_employer_and_title_are_in_the_email():
    apps = [_candidate("Care Co", "Care Assistant"), _candidate("Other Ltd", "Nurse")]
    matched = ResponseMonitoringAgent._match_application(
        apps,
        _result(EmailClassification.CONFIRMATION),
        sender="jobs@care-co.example",
        subject="Application received: Care Assistant",
        snippet="Thanks for applying to Care Co",
    )
    assert matched is apps[0]


def test_confirmation_without_job_title_is_not_attached():
    apps = [_candidate("Care Co", "Senior Care Assistant")]
    matched = ResponseMonitoringAgent._match_application(
        apps,
        _result(EmailClassification.CONFIRMATION),
        sender="jobs@care-co.example",
        subject="Thanks for applying",
        snippet="We have received your application",
    )
    assert matched is None


def test_other_emails_still_match_on_employer_alone():
    apps = [_candidate("Care Co", "Care Assistant")]
    matched = ResponseMonitoringAgent._match_application(
        apps,
        _result(EmailClassification.INTERVIEW_INVITE),
        sender="hr@care-co.example",
        subject="Interview invitation",
        snippet="We would like to meet",
    )
    assert matched is apps[0]


def test_title_only_match_does_not_attach_an_email():
    apps = [_candidate("Care Co", "Care Assistant")]
    matched = ResponseMonitoringAgent._match_application(
        apps,
        _result(EmailClassification.OTHER),
        sender="newsletter@jobs.example",
        subject="Care Assistant jobs near you",
        snippet="Top roles this week",
    )
    assert matched is None


def test_tie_prefers_the_application_already_submitted():
    apps = [
        _candidate("Care Co", "Care Assistant", status=ApplicationStatus.READY_FOR_REVIEW),
        _candidate("Care Co", "Care Assistant", status=ApplicationStatus.SUBMITTED),
    ]
    matched = ResponseMonitoringAgent._match_application(
        apps,
        _result(EmailClassification.CONFIRMATION),
        sender="jobs@care-co.example",
        subject="Care Assistant application received",
        snippet="",
    )
    assert matched is apps[1]


def test_confirmation_records_event_and_marks_pending_application_submitted(events):
    app = _application(status=ApplicationStatus.AWAITING_HUMAN_INTERVENTION, intervention_reason="x")

    _run(
        response_module.response_agent._record_confirmation(
            app,
            "u1",
            "gmail-msg-1",
            _result(EmailClassification.CONFIRMATION, "Care Co", "Care Assistant"),
            None,
        )
    )

    assert app.status == ApplicationStatus.SUBMITTED
    assert app.submission_confirmation == "email"
    assert app.submitted_at is not None
    assert app.intervention_reason == ""
    assert events[-1]["event_type"] == "email_confirmation"
    assert events[-1]["external_response_ref"] == "gmail-msg-1"
