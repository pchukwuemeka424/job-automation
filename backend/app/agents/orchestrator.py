"""CareerOS Orchestrator: runs the agents in the order of the user's saved workflow."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, TypedDict

from beanie.operators import In

from app.agents.application_agent import application_agent
from app.agents.cv_optimisation_agent import cv_optimisation_agent
from app.agents.job_hunter_agent import MAX_SEARCH_QUERIES, job_hunter_agent
from app.agents.matching_agent import matching_agent
from app.config import get_settings
from app.integrations.telegram import telegram_service
from app.models.application import Application
from app.models.autopilot import AgentTask, AutopilotSettings
from app.models.document import Document
from app.models.enums import (
    AgentName,
    ApplicationStatus,
    AutomationMode,
    AutopilotStatus,
    JobProvider,
    MatchRecommendation,
    TaskStatus,
)
from app.models.job import Job, JobMatch
from app.models.notification import Notification
from app.models.pipeline import PipelineWorkflow
from app.models.preferences import JobPreferences
from app.models.profile import CandidateProfile
from app.services.pipeline_workflow import (
    APPLICATION_ANSWERS,
    CV_TAILORING,
    JOB_HUNTER,
    JOB_MATCHING,
    SUBMISSION,
    TELEGRAM_NOTIFIER,
    TRIGGER,
    active_nodes,
    get_or_create_workflow,
    node_config,
)
from app.services.rematch import current_version, is_current

logger = logging.getLogger(__name__)

REMATCH_JOB_LIMIT = 300

# Nodes executed inside a per-user run. Discovery is shared and the Gmail monitor
# runs on its own schedule, so neither is part of this sequence.
USER_STAGES = (JOB_MATCHING, CV_TAILORING, APPLICATION_ANSWERS, SUBMISSION, TELEGRAM_NOTIFIER)


def run_stages(workflow: PipelineWorkflow) -> list[str]:
    """Stages of a per-user run, in order. The notifier only joins when a stage in the run feeds it."""
    order = active_nodes(workflow)
    stages = [n for n in order if n in USER_STAGES and n != TELEGRAM_NOTIFIER]
    feeds_notifier = any(
        e.target == TELEGRAM_NOTIFIER and e.source in stages for e in workflow.edges
    )
    if TELEGRAM_NOTIFIER in order and feeds_notifier:
        stages.append(TELEGRAM_NOTIFIER)
    return stages


class PipelineState(TypedDict, total=False):
    user_id: str
    run_id: str
    nodes: list[str]
    discovery_result: dict
    matches_created: int
    applications_prepared: int
    applications_submitted: int
    errors: list[str]


@dataclass
class TailoredItem:
    match: JobMatch
    job: Job
    cv: Document
    cover_letter: Document
    cover_letter_text: str


@dataclass
class RunContext:
    user_id: str
    run_id: str
    profile: CandidateProfile
    prefs: JobPreferences
    settings: AutopilotSettings
    workflow: PipelineWorkflow
    order: list[str]
    state: PipelineState
    tailored: list[TailoredItem] = field(default_factory=list)
    messages_sent: int = 0

    def config(self, node_id: str) -> dict[str, Any]:
        return node_config(self.workflow, node_id)

    def notify(self, flag: str) -> bool:
        return TELEGRAM_NOTIFIER in self.order and bool(self.config(TELEGRAM_NOTIFIER).get(flag, True))


class CareerOSOrchestrator:
    async def _discovery_limits(self, user_id: str | None) -> tuple[int, int] | None:
        """Search limits from the Job Hunter node, or None when no workflow has it active."""
        if user_id:
            workflows = [await get_or_create_workflow(user_id)]
        else:
            workflows = [
                await get_or_create_workflow(s.user_id)
                for s in await AutopilotSettings.find_all().to_list()
            ]
            if not workflows:
                return MAX_SEARCH_QUERIES, get_settings().adzuna_max_pages or 1
        configs = [node_config(w, JOB_HUNTER) for w in workflows if JOB_HUNTER in active_nodes(w)]
        if not configs:
            return None
        return (
            max(int(c.get("max_queries", MAX_SEARCH_QUERIES)) for c in configs),
            max(int(c.get("max_pages", 1)) for c in configs),
        )

    async def run_discovery(
        self, run_id: str | None = None, user_id: str | None = None
    ) -> dict[str, Any]:
        limits = await self._discovery_limits(user_id)
        if limits is None:
            logger.info("Job Hunter is disabled in every workflow — skipping discovery")
            return {"skipped": True}
        max_queries, max_pages = limits
        # Discovery results are shared by every user, so the task is stored without one.
        task = await self._start_task(
            None, AgentName.JOB_HUNTER, "discover_all", node_id=JOB_HUNTER, run_id=run_id
        )
        try:
            result = await job_hunter_agent.discover_all(
                max_queries=max_queries, max_pages=max_pages
            )
            if result.get("errors") and not result.get("new") and not result.get("updated"):
                await self._fail_task(task, result.get("error") or "Adzuna search failed")
            else:
                await self._complete_task(task, result)
            return result
        except Exception as exc:
            await self._fail_task(task, str(exc))
            raise

    async def run_user_pipeline(
        self, user_id: str, run_id: str | None = None, force: bool = False
    ) -> PipelineState:
        settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == user_id)
        if settings is None:
            return {"user_id": user_id, "errors": ["Autopilot settings missing"]}
        if settings.emergency_stop:
            return {"user_id": user_id, "errors": ["Emergency stop active"]}
        if not force and settings.status != AutopilotStatus.RUNNING:
            return {"user_id": user_id, "errors": ["Autopilot not running"]}

        workflow = await get_or_create_workflow(user_id)
        order = active_nodes(workflow)
        if TRIGGER not in order:
            return {"user_id": user_id, "errors": ["Schedule trigger is disabled"]}

        run_id = run_id or uuid.uuid4().hex
        stages = run_stages(workflow)
        state: PipelineState = {
            "user_id": user_id,
            "run_id": run_id,
            "nodes": stages,
            "matches_created": 0,
            "applications_prepared": 0,
            "applications_submitted": 0,
            "errors": [],
        }
        trigger_task = await self._start_task(
            user_id, AgentName.ORCHESTRATOR, "pipeline_run", node_id=TRIGGER, run_id=run_id
        )

        profile = await CandidateProfile.find_one(CandidateProfile.user_id == user_id)
        prefs = await JobPreferences.find_one(JobPreferences.user_id == user_id)
        if profile is None or prefs is None:
            state["errors"].append("Profile or preferences missing")
            await self._fail_task(trigger_task, "Upload a CV and save job preferences first")
            return state

        today = date.today().isoformat()
        if settings.applications_today_date != today:
            settings.applications_today = 0
            settings.jobs_processed_today = 0
            settings.applications_today_date = today
            await settings.save()

        ctx = RunContext(
            user_id=user_id,
            run_id=run_id,
            profile=profile,
            prefs=prefs,
            settings=settings,
            workflow=workflow,
            order=order,
            state=state,
        )

        from app.agents.graph import build_workflow_graph

        graph = build_workflow_graph(stages, lambda node_id: self._run_stage(node_id, ctx))
        await graph.ainvoke({"user_id": user_id, "run_id": run_id, "completed": []})

        now = datetime.now(timezone.utc)
        settings.last_discovery_at = now
        settings.next_discovery_at = now + timedelta(seconds=get_settings().job_discovery_interval)
        settings.updated_at = now
        await settings.save()

        await self._complete_task(
            trigger_task,
            {
                "runs": 1,
                "matched": state["matches_created"],
                "prepared": state["applications_prepared"],
                "submitted": state["applications_submitted"],
                "errors": len(state["errors"]),
            },
        )
        return state

    async def _run_stage(self, node_id: str, ctx: RunContext) -> None:
        if node_id == JOB_MATCHING:
            await self._match_new_jobs(ctx)
        elif node_id == CV_TAILORING:
            await self._tailor_documents(ctx)
        elif node_id == APPLICATION_ANSWERS:
            await self._answer_applications(ctx)
        elif node_id == SUBMISSION:
            await self._process_submissions(ctx)
        elif node_id == TELEGRAM_NOTIFIER:
            task = await self._start_task(
                ctx.user_id, AgentName.NOTIFIER, "notify", node_id=TELEGRAM_NOTIFIER, run_id=ctx.run_id
            )
            await self._complete_task(task, {"sent": ctx.messages_sent})

    async def _match_new_jobs(self, ctx: RunContext) -> None:
        cfg = ctx.config(JOB_MATCHING)
        task = await self._start_task(
            ctx.user_id, AgentName.JOB_MATCHING, "match_jobs", node_id=JOB_MATCHING, run_id=ctx.run_id
        )
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=int(cfg["lookback_hours"]))
            jobs = await Job.find(
                Job.is_expired == False,  # noqa: E712
                Job.discovered_at >= cutoff,
            ).limit(int(cfg["max_jobs_per_run"])).to_list()

            matched = await self._match_jobs(
                ctx.user_id, ctx.profile, ctx.prefs, jobs, ctx.settings, ctx.state
            )
            ctx.state["matches_created"] = matched
            await self._complete_task(task, {"matched": matched, "considered": len(jobs)})
        except Exception as exc:
            await self._fail_task(task, str(exc))
            ctx.state["errors"].append(str(exc))

    async def _match_jobs(
        self,
        user_id: str,
        profile: CandidateProfile,
        prefs: JobPreferences,
        jobs: list[Job],
        settings: AutopilotSettings | None,
        state: PipelineState,
    ) -> int:
        """Match jobs that pass the role pre-filter and lack a current-version match."""
        version = current_version(profile, prefs)
        matched = 0
        for job in jobs:
            existing = await JobMatch.find_one(
                JobMatch.user_id == user_id,
                JobMatch.job_id == str(job.id),
            )
            if existing and (existing.user_rejected or is_current(existing, version)):
                continue
            if not matching_agent.passes_role_prefilter(job, prefs):
                continue

            try:
                await matching_agent.match_job(
                    user_id=user_id, job=job, profile=profile, prefs=prefs
                )
                matched += 1
                if settings is not None:
                    settings.jobs_processed_today += 1
            except Exception as exc:
                logger.exception("Match failed for job %s", job.id)
                state["errors"].append(f"match:{job.id}:{exc}")
        return matched

    async def rematch_all(self, user_id: str) -> PipelineState:
        """Re-score all open jobs against the user's current CV and preferences.

        Runs regardless of Autopilot status so Matched Jobs reflects a newly uploaded CV.
        """
        state: PipelineState = {"user_id": user_id, "matches_created": 0, "errors": []}
        profile = await CandidateProfile.find_one(CandidateProfile.user_id == user_id)
        prefs = await JobPreferences.find_one(JobPreferences.user_id == user_id)
        if profile is None:
            state["errors"].append("Profile missing")
            return state
        if prefs is None:
            prefs = JobPreferences(user_id=user_id)
            await prefs.insert()

        task = await self._start_task(
            user_id, AgentName.JOB_MATCHING, "rematch_all", node_id=JOB_MATCHING
        )
        try:
            jobs = (
                await Job.find(Job.is_expired == False)  # noqa: E712
                .sort(-Job.discovered_at)
                .limit(REMATCH_JOB_LIMIT)
                .to_list()
            )
            matched = await self._match_jobs(user_id, profile, prefs, jobs, None, state)
            state["matches_created"] = matched
            await self._complete_task(task, {"matched": matched, "considered": len(jobs)})
        except Exception as exc:
            await self._fail_task(task, str(exc))
            state["errors"].append(str(exc))
        return state

    async def _tailor_documents(self, ctx: RunContext) -> None:
        cfg = ctx.config(CV_TAILORING)
        task = await self._start_task(
            ctx.user_id, AgentName.CV_OPTIMISATION, "tailor_documents", node_id=CV_TAILORING, run_id=ctx.run_id
        )
        try:
            min_score = (
                ctx.prefs.min_match_score
                if ctx.prefs.min_match_score is not None
                else ctx.settings.min_match_score
            )
            version = current_version(ctx.profile, ctx.prefs)
            candidates = (
                await JobMatch.find(
                    JobMatch.user_id == ctx.user_id,
                    In(
                        JobMatch.recommendation,
                        [MatchRecommendation.APPLY, MatchRecommendation.REVIEW],
                    ),
                    JobMatch.user_rejected == False,  # noqa: E712
                    JobMatch.match_score >= min_score,
                    {"eligibility.meets_mandatory": True},
                )
                .sort(-JobMatch.match_score)
                .limit(100)
                .to_list()
            )
            matches = [m for m in candidates if is_current(m, version)]

            limit = int(cfg["max_per_run"])
            for match in matches:
                if len(ctx.tailored) >= limit:
                    break
                existing_app = await Application.find_one(
                    Application.user_id == ctx.user_id,
                    Application.job_id == match.job_id,
                )
                if existing_app and existing_app.status not in (
                    ApplicationStatus.DISCOVERED,
                    ApplicationStatus.MATCHED,
                ):
                    continue
                job = await Job.get(match.job_id)
                if job is None or job.is_expired:
                    continue
                try:
                    await application_agent.enrich_job_application_fields(job)
                    docs = await cv_optimisation_agent.generate_documents(
                        user_id=ctx.user_id, profile=ctx.profile, job=job
                    )
                    ctx.tailored.append(
                        TailoredItem(
                            match=match,
                            job=job,
                            cv=docs["cv"],
                            cover_letter=docs["cover_letter"],
                            cover_letter_text=docs.get("cover_letter_text", ""),
                        )
                    )
                except Exception as exc:
                    logger.exception("Tailoring failed for match %s", match.id)
                    ctx.state["errors"].append(f"tailor:{match.id}:{exc}")

            await self._complete_task(task, {"documents": len(ctx.tailored)})
        except Exception as exc:
            await self._fail_task(task, str(exc))
            ctx.state["errors"].append(str(exc))
            return

        if APPLICATION_ANSWERS not in ctx.order and ctx.tailored:
            # Keep the tailored documents: create the applications without auto-answering
            # sensitive questions, so they wait in the Review queue instead.
            await self._create_applications(ctx, auto_answer_sensitive=False)

    async def _answer_applications(self, ctx: RunContext) -> None:
        cfg = ctx.config(APPLICATION_ANSWERS)
        task = await self._start_task(
            ctx.user_id,
            AgentName.APPLICATION_SUBMISSION,
            "answer_questions",
            node_id=APPLICATION_ANSWERS,
            run_id=ctx.run_id,
        )
        try:
            result = await self._create_applications(
                ctx, auto_answer_sensitive=bool(cfg.get("auto_answer_sensitive", True))
            )
            await self._complete_task(task, result)
        except Exception as exc:
            await self._fail_task(task, str(exc))
            ctx.state["errors"].append(str(exc))

    async def _create_applications(
        self, ctx: RunContext, *, auto_answer_sensitive: bool
    ) -> dict[str, int]:
        prepared = auto_answered = needs_review = 0
        for item in ctx.tailored:
            try:
                app = await application_agent.prepare_application(
                    user_id=ctx.user_id,
                    job=item.job,
                    profile=ctx.profile,
                    match_id=str(item.match.id),
                    cv_doc=item.cv,
                    cover_doc=item.cover_letter,
                    cover_letter_text=item.cover_letter_text,
                    auto_answer_sensitive=auto_answer_sensitive,
                )
            except Exception as exc:
                logger.exception("Prepare failed for match %s", item.match.id)
                ctx.state["errors"].append(f"prepare:{item.match.id}:{exc}")
                continue

            prepared += 1
            auto_answered += len(app.auto_answered_sensitive or {})
            if app.sensitive_questions_pending:
                needs_review += 1
                await Notification(
                    user_id=ctx.user_id,
                    notification_type="needs_review",
                    title="Sensitive questions need review",
                    message=(
                        f"{app.job_title} at {app.employer_name} "
                        "has questions the agent could not answer"
                    ),
                    link=f"/review?application={app.id}",
                ).insert()

            wants_approval = (
                ctx.settings.automation_mode == AutomationMode.APPROVAL
                or app.status == ApplicationStatus.AWAITING_HUMAN_INTERVENTION
            )
            if wants_approval and app.telegram_approval_sent_at is None and ctx.notify("notify_on_review"):
                try:
                    if await telegram_service.send_application_approval_request(
                        user_id=ctx.user_id, application=app, job=item.job, match=item.match
                    ):
                        ctx.messages_sent += 1
                except Exception:
                    logger.warning("Telegram approval notification failed for app %s", app.id)

        ctx.state["applications_prepared"] = prepared
        ctx.tailored = []
        return {"prepared": prepared, "auto_answered": auto_answered, "needs_review": needs_review}

    async def _process_submissions(self, ctx: RunContext) -> None:
        settings = ctx.settings
        # Approval mode never auto-submits. Hybrid and Full Autopilot submit every
        # application whose questions were all answered from verified answers.
        if settings.automation_mode == AutomationMode.APPROVAL:
            return
        if settings.automation_mode not in (
            AutomationMode.HYBRID,
            AutomationMode.FULL_AUTOPILOT,
        ) and not settings.auto_submit_enabled:
            return

        task = await self._start_task(
            ctx.user_id, AgentName.APPLICATION_SUBMISSION, "submit", node_id=SUBMISSION, run_id=ctx.run_id
        )
        try:
            apps = await Application.find(
                Application.user_id == ctx.user_id,
                Application.status == ApplicationStatus.READY_FOR_REVIEW,
            ).limit(settings.max_daily_applications).to_list()

            submitted = needs_review = 0
            for app in apps:
                if settings.applications_today >= settings.max_daily_applications:
                    break
                if app.sensitive_questions_pending:
                    app.status = ApplicationStatus.AWAITING_HUMAN_INTERVENTION
                    app.intervention_reason = (
                        app.intervention_reason
                        or "Sensitive questions require verified human answers"
                    )
                    app.updated_at = datetime.now(timezone.utc)
                    await app.save()
                    needs_review += 1
                    continue

                job = await Job.get(app.job_id)
                if job is None:
                    continue
                try:
                    if job.provider == JobProvider.ADZUNA:
                        # Adzuna links block automated browsers. Skip the browser agent and
                        # hand the package to the user to submit with the tailored documents.
                        result = await application_agent.mark_assisted(app, job)
                    else:
                        result = await application_agent.submit(
                            application=app, profile=ctx.profile, job=job
                        )
                except Exception as exc:
                    ctx.state["errors"].append(f"submit:{app.id}:{exc}")
                    continue

                if result.status == ApplicationStatus.SUBMITTED:
                    submitted += 1
                    settings.applications_today += 1
                    settings.applications_submitted_total += 1
                    await Notification(
                        user_id=ctx.user_id,
                        notification_type="application_submitted",
                        title="Application submitted",
                        message=f"{result.job_title} at {result.employer_name}",
                        link=f"/applications/{result.id}",
                    ).insert()
                    flag = "notify_on_submit"
                else:
                    needs_review += 1
                    flag = "notify_on_review"
                if ctx.notify(flag):
                    try:
                        if await telegram_service.send_submission_result(ctx.user_id, result):
                            ctx.messages_sent += 1
                    except Exception:
                        logger.warning("Telegram submission result failed for app %s", app.id)

            ctx.state["applications_submitted"] = submitted
            await settings.save()
            await self._complete_task(
                task, {"submitted": submitted, "needs_review": needs_review, "attempted": len(apps)}
            )
        except Exception as exc:
            await self._fail_task(task, str(exc))
            ctx.state["errors"].append(str(exc))

    async def _start_task(
        self,
        user_id: str | None,
        agent: AgentName,
        task_type: str,
        *,
        node_id: str | None = None,
        run_id: str | None = None,
    ) -> AgentTask:
        task = AgentTask(
            user_id=user_id,
            agent_name=agent,
            task_type=task_type,
            node_id=node_id,
            run_id=run_id,
            status=TaskStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
        )
        await task.insert()
        return task

    async def _complete_task(self, task: AgentTask, output: dict[str, Any]) -> None:
        task.status = TaskStatus.COMPLETED
        task.output_ref = output
        task.completed_at = datetime.now(timezone.utc)
        await task.save()

    async def _fail_task(self, task: AgentTask, error: str) -> None:
        task.status = TaskStatus.FAILED
        task.error_details = error
        task.completed_at = datetime.now(timezone.utc)
        await task.save()


orchestrator = CareerOSOrchestrator()
