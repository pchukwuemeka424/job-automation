"""Workflow rules for the agent pipeline: node catalog, defaults, validation and run order."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.models.autopilot import AutopilotSettings
from app.models.enums import AgentName
from app.models.pipeline import PipelineWorkflow, WorkflowEdge, WorkflowNode, WorkflowPosition
from app.models.preferences import JobPreferences


class WorkflowValidationError(ValueError):
    pass


TRIGGER = "trigger"
JOB_HUNTER = "job_hunter"
JOB_MATCHING = "job_matching"
CV_TAILORING = "cv_tailoring"
APPLICATION_ANSWERS = "application_answers"
SUBMISSION = "submission"
TELEGRAM_NOTIFIER = "telegram_notifier"
RESPONSE_MONITOR = "response_monitor"

ROOT_TYPES = (TRIGGER, RESPONSE_MONITOR)

NODE_CATALOG: dict[str, dict[str, Any]] = {
    TRIGGER: {
        "label": "Schedule trigger",
        "agent": AgentName.ORCHESTRATOR.value,
        "description": "Starts a pipeline run every 5 minutes while Autopilot is running.",
        "output_key": "runs",
        "output_label": "runs",
        "config_fields": [],
    },
    JOB_HUNTER: {
        "label": "Job Hunter",
        "agent": AgentName.JOB_HUNTER.value,
        "description": "Searches Adzuna for UK vacancies using your job preferences.",
        "output_key": "new",
        "output_label": "new jobs",
        "config_fields": [
            {"key": "max_queries", "label": "Job titles searched per run", "type": "number", "min": 1, "max": 10, "step": 1, "default": 5},
            {"key": "max_pages", "label": "Result pages per title", "type": "number", "min": 1, "max": 5, "step": 1, "default": 1},
        ],
    },
    JOB_MATCHING: {
        "label": "Job Matching",
        "agent": AgentName.JOB_MATCHING.value,
        "description": "Scores new jobs against your CV and preferences.",
        "output_key": "matched",
        "output_label": "matched",
        "config_fields": [
            {"key": "min_match_score", "label": "Minimum match score", "type": "number", "min": 0, "max": 1, "step": 0.05, "default": 0.6},
            {"key": "lookback_hours", "label": "Match jobs found in the last (hours)", "type": "number", "min": 6, "max": 168, "step": 6, "default": 48},
            {"key": "max_jobs_per_run", "label": "Jobs scored per run", "type": "number", "min": 10, "max": 300, "step": 10, "default": 100},
        ],
    },
    CV_TAILORING: {
        "label": "CV Tailoring",
        "agent": AgentName.CV_OPTIMISATION.value,
        "description": "Writes a tailored CV and cover letter for each strong match.",
        "output_key": "documents",
        "output_label": "CVs tailored",
        "config_fields": [
            {"key": "max_per_run", "label": "Applications prepared per run", "type": "number", "min": 1, "max": 50, "step": 1, "default": 20},
        ],
    },
    APPLICATION_ANSWERS: {
        "label": "Application Answers",
        "agent": AgentName.APPLICATION_SUBMISSION.value,
        "description": "Fills screening and sensitive questions from your verified answers.",
        "output_key": "prepared",
        "output_label": "ready",
        "config_fields": [
            {"key": "auto_answer_sensitive", "label": "Answer sensitive questions automatically", "type": "boolean", "default": True},
        ],
    },
    SUBMISSION: {
        "label": "Browser Submission",
        "agent": AgentName.APPLICATION_SUBMISSION.value,
        "description": "Opens the employer form, fills it in and submits.",
        "output_key": "submitted",
        "output_label": "submitted",
        "config_fields": [
            {"key": "daily_cap", "label": "Applications per day", "type": "number", "min": 1, "max": 50, "step": 1, "default": 10},
        ],
    },
    TELEGRAM_NOTIFIER: {
        "label": "Telegram Notifier",
        "agent": AgentName.NOTIFIER.value,
        "description": "Messages you about submissions and anything that needs review.",
        "output_key": "sent",
        "output_label": "messages",
        "config_fields": [
            {"key": "notify_on_submit", "label": "Notify when an application is submitted", "type": "boolean", "default": True},
            {"key": "notify_on_review", "label": "Notify when an application needs review", "type": "boolean", "default": True},
        ],
    },
    RESPONSE_MONITOR: {
        "label": "Response Monitor",
        "agent": AgentName.RESPONSE_MONITORING.value,
        "description": "Reads Gmail for employer replies and updates applications.",
        "output_key": "processed",
        "output_label": "emails",
        "config_fields": [],
    },
}

ALLOWED_EDGES: dict[str, set[str]] = {
    TRIGGER: {JOB_HUNTER, JOB_MATCHING},
    JOB_HUNTER: {JOB_MATCHING},
    JOB_MATCHING: {CV_TAILORING},
    CV_TAILORING: {APPLICATION_ANSWERS},
    APPLICATION_ANSWERS: {SUBMISSION, TELEGRAM_NOTIFIER},
    SUBMISSION: {TELEGRAM_NOTIFIER},
    RESPONSE_MONITOR: {TELEGRAM_NOTIFIER},
    TELEGRAM_NOTIFIER: set(),
}

# Two rows keep the canvas readable at fit-to-view zoom; row two continues from row one.
DEFAULT_POSITIONS: dict[str, tuple[float, float]] = {
    TRIGGER: (0, 0),
    JOB_HUNTER: (300, 0),
    JOB_MATCHING: (600, 0),
    CV_TAILORING: (900, 0),
    APPLICATION_ANSWERS: (150, 260),
    SUBMISSION: (470, 200),
    TELEGRAM_NOTIFIER: (800, 300),
    RESPONSE_MONITOR: (470, 420),
}

DEFAULT_EDGES: list[tuple[str, str]] = [
    (TRIGGER, JOB_HUNTER),
    (JOB_HUNTER, JOB_MATCHING),
    (JOB_MATCHING, CV_TAILORING),
    (CV_TAILORING, APPLICATION_ANSWERS),
    (APPLICATION_ANSWERS, SUBMISSION),
    (APPLICATION_ANSWERS, TELEGRAM_NOTIFIER),
    (SUBMISSION, TELEGRAM_NOTIFIER),
    (RESPONSE_MONITOR, TELEGRAM_NOTIFIER),
]


def default_config(node_type: str) -> dict[str, Any]:
    config = {f["key"]: f["default"] for f in NODE_CATALOG[node_type]["config_fields"]}
    if node_type == JOB_HUNTER:
        config["max_pages"] = get_settings().adzuna_max_pages or 1
    return config


def default_nodes() -> list[WorkflowNode]:
    return [
        WorkflowNode(
            id=node_type,
            type=node_type,
            enabled=True,
            position=WorkflowPosition(x=DEFAULT_POSITIONS[node_type][0], y=DEFAULT_POSITIONS[node_type][1]),
            config=default_config(node_type),
        )
        for node_type in NODE_CATALOG
    ]


def default_edges() -> list[WorkflowEdge]:
    return [WorkflowEdge(source=s, target=t) for s, t in DEFAULT_EDGES]


def _coerce_config(node_type: str, raw: dict[str, Any]) -> dict[str, Any]:
    config = default_config(node_type)
    for field in NODE_CATALOG[node_type]["config_fields"]:
        key = field["key"]
        if key not in (raw or {}):
            continue
        value = raw[key]
        if field["type"] == "boolean":
            config[key] = bool(value)
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise WorkflowValidationError(f"{NODE_CATALOG[node_type]['label']}: '{field['label']}' must be a number")
        number = min(max(number, field["min"]), field["max"])
        config[key] = int(number) if float(field["step"]).is_integer() else round(number, 4)
    return config


def _find_cycle(node_ids: list[str], edges: list[WorkflowEdge]) -> bool:
    graph: dict[str, list[str]] = {n: [] for n in node_ids}
    for e in edges:
        graph[e.source].append(e.target)
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        state[n] = 1
        for nxt in graph[n]:
            if state.get(nxt) == 1 or (nxt not in state and visit(nxt)):
                return True
        state[n] = 2
        return False

    return any(n not in state and visit(n) for n in node_ids)


def validate_workflow(
    nodes: list[WorkflowNode], edges: list[WorkflowEdge]
) -> tuple[list[WorkflowNode], list[WorkflowEdge]]:
    """Return cleaned nodes and edges, or raise WorkflowValidationError."""
    seen: dict[str, WorkflowNode] = {}
    for node in nodes:
        if node.type not in NODE_CATALOG:
            raise WorkflowValidationError(f"Unknown node type '{node.type}'")
        if node.id != node.type:
            raise WorkflowValidationError(f"Node id must match its type ('{node.type}')")
        if node.id in seen:
            raise WorkflowValidationError(f"Duplicate node '{node.id}'")
        seen[node.id] = node
    missing = set(NODE_CATALOG) - set(seen)
    if missing:
        labels = ", ".join(NODE_CATALOG[m]["label"] for m in sorted(missing))
        raise WorkflowValidationError(f"Agent nodes cannot be deleted, only disabled: {labels}")

    cleaned_nodes = [
        WorkflowNode(
            id=n.id,
            type=n.type,
            enabled=n.enabled,
            position=n.position,
            config=_coerce_config(n.type, n.config),
        )
        for n in (seen[t] for t in NODE_CATALOG)
    ]

    cleaned_edges: list[WorkflowEdge] = []
    pairs: set[tuple[str, str]] = set()
    for e in edges:
        if e.source not in seen or e.target not in seen:
            raise WorkflowValidationError("A connection points to a node that does not exist")
        if e.target not in ALLOWED_EDGES[e.source]:
            raise WorkflowValidationError(
                f"{NODE_CATALOG[e.source]['label']} cannot connect to {NODE_CATALOG[e.target]['label']}"
            )
        if (e.source, e.target) in pairs:
            continue
        pairs.add((e.source, e.target))
        cleaned_edges.append(WorkflowEdge(source=e.source, target=e.target))

    if _find_cycle(list(seen), cleaned_edges):
        raise WorkflowValidationError("The workflow contains a loop")
    return cleaned_nodes, cleaned_edges


def active_nodes(workflow: PipelineWorkflow) -> list[str]:
    """Enabled nodes reachable from a root through enabled nodes, in run order."""
    enabled = {n.id for n in workflow.nodes if n.enabled}
    children: dict[str, list[str]] = {n.id: [] for n in workflow.nodes}
    for e in workflow.edges:
        children.setdefault(e.source, []).append(e.target)

    reachable: set[str] = set()
    stack = [r for r in ROOT_TYPES if r in enabled]
    while stack:
        node = stack.pop()
        if node in reachable:
            continue
        reachable.add(node)
        stack.extend(c for c in children.get(node, []) if c in enabled)

    indegree = {n: 0 for n in reachable}
    for e in workflow.edges:
        if e.source in reachable and e.target in reachable:
            indegree[e.target] += 1
    catalog_order = list(NODE_CATALOG)
    queue = sorted((n for n, d in indegree.items() if d == 0), key=catalog_order.index)
    order: list[str] = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for c in children.get(node, []):
            if c in indegree:
                indegree[c] -= 1
                if indegree[c] == 0:
                    queue.append(c)
                    queue.sort(key=catalog_order.index)
    return order


def node_config(workflow: PipelineWorkflow, node_id: str) -> dict[str, Any]:
    for n in workflow.nodes:
        if n.id == node_id:
            return {**default_config(n.type), **(n.config or {})}
    return default_config(node_id)


async def get_or_create_workflow(user_id: str) -> PipelineWorkflow:
    workflow = await PipelineWorkflow.find_one(PipelineWorkflow.user_id == user_id)
    if workflow is None:
        workflow = PipelineWorkflow(user_id=user_id, nodes=default_nodes(), edges=default_edges())
        await workflow.insert()
    await _sync_from_settings(workflow)
    return workflow


async def _sync_from_settings(workflow: PipelineWorkflow) -> None:
    """Mirror values that also live on the Autopilot and Preferences pages."""
    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == workflow.user_id)
    prefs = await JobPreferences.find_one(JobPreferences.user_id == workflow.user_id)
    for n in workflow.nodes:
        if n.id == SUBMISSION and settings is not None:
            n.config["daily_cap"] = settings.max_daily_applications
        if n.id == JOB_MATCHING and prefs is not None and prefs.min_match_score is not None:
            n.config["min_match_score"] = prefs.min_match_score


async def save_workflow(
    user_id: str, nodes: list[WorkflowNode], edges: list[WorkflowEdge]
) -> PipelineWorkflow:
    cleaned_nodes, cleaned_edges = validate_workflow(nodes, edges)
    workflow = await PipelineWorkflow.find_one(PipelineWorkflow.user_id == user_id)
    if workflow is None:
        workflow = PipelineWorkflow(user_id=user_id)
    workflow.nodes = cleaned_nodes
    workflow.edges = cleaned_edges
    workflow.updated_at = datetime.now(timezone.utc)
    await workflow.save()

    configs = {n.id: n.config for n in cleaned_nodes}
    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == user_id)
    if settings is not None and settings.max_daily_applications != configs[SUBMISSION]["daily_cap"]:
        settings.max_daily_applications = int(configs[SUBMISSION]["daily_cap"])
        settings.updated_at = datetime.now(timezone.utc)
        await settings.save()
    prefs = await JobPreferences.find_one(JobPreferences.user_id == user_id)
    if prefs is not None and prefs.min_match_score != configs[JOB_MATCHING]["min_match_score"]:
        # updated_at is left alone: it versions matches, and a threshold change needs no re-scoring.
        prefs.min_match_score = float(configs[JOB_MATCHING]["min_match_score"])
        await prefs.save()
    return workflow
