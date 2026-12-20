"""Pipeline page: editable agent workflow plus live per-node runtime state."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.core.deps import CurrentUser
from app.models.autopilot import AgentTask, AutopilotSettings
from app.models.enums import TaskStatus
from app.models.pipeline import PipelineWorkflow, WorkflowEdge, WorkflowNode
from app.services.pipeline_workflow import (
    ALLOWED_EDGES,
    DEFAULT_POSITIONS,
    JOB_HUNTER,
    NODE_CATALOG,
    TRIGGER,
    WorkflowValidationError,
    active_nodes,
    get_or_create_workflow,
    save_workflow,
)

logger = logging.getLogger(__name__)
router = APIRouter()

STALE_RUNNING_AFTER = timedelta(minutes=20)
EDGE_ACTIVE_WINDOW = timedelta(seconds=120)


class WorkflowUpdate(BaseModel):
    nodes: list[WorkflowNode]
    edges: list[WorkflowEdge]


def _catalog() -> list[dict[str, Any]]:
    return [
        {
            "type": node_type,
            "label": meta["label"],
            "agent": meta["agent"],
            "description": meta["description"],
            "output_label": meta["output_label"],
            "config_fields": meta["config_fields"],
            "allowed_targets": sorted(ALLOWED_EDGES[node_type]),
            "default_position": {"x": DEFAULT_POSITIONS[node_type][0], "y": DEFAULT_POSITIONS[node_type][1]},
        }
        for node_type, meta in NODE_CATALOG.items()
    ]


def _workflow_response(workflow: PipelineWorkflow) -> dict[str, Any]:
    return {
        "nodes": [n.model_dump() for n in workflow.nodes],
        "edges": [e.model_dump() for e in workflow.edges],
        "active": active_nodes(workflow),
        "catalog": _catalog(),
        "updated_at": workflow.updated_at.isoformat(),
    }


def _user_scope(user_id: str) -> dict[str, Any]:
    # Discovery is shared across users, so its tasks are stored without a user_id.
    return {"$or": [{"user_id": user_id}, {"user_id": None}]}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _task_summary(task: AgentTask) -> dict[str, Any]:
    started = _aware(task.started_at)
    completed = _aware(task.completed_at)
    duration = (completed - started).total_seconds() if started and completed else None
    return {
        "id": str(task.id),
        "run_id": task.run_id,
        "status": task.status.value,
        "task_type": task.task_type,
        "output": task.output_ref,
        "error": task.error_details,
        "started_at": started.isoformat() if started else None,
        "completed_at": completed.isoformat() if completed else None,
        "duration_seconds": round(duration, 1) if duration is not None else None,
    }


def _node_status(task: AgentTask | None, now: datetime) -> tuple[str, str]:
    if task is None:
        return "idle", ""
    if task.status == TaskStatus.RUNNING:
        started = _aware(task.started_at) or _aware(task.created_at)
        if started and now - started > STALE_RUNNING_AFTER:
            return "failed", "Run was interrupted before it finished"
        return "running", ""
    if task.status == TaskStatus.FAILED:
        return "failed", task.error_details
    if task.status == TaskStatus.COMPLETED:
        return "completed", ""
    return "idle", ""


@router.get("/workflow")
async def get_workflow(user: CurrentUser):
    workflow = await get_or_create_workflow(str(user.id))
    return _workflow_response(workflow)


@router.put("/workflow")
async def update_workflow(user: CurrentUser, body: WorkflowUpdate):
    try:
        workflow = await save_workflow(str(user.id), body.nodes, body.edges)
    except WorkflowValidationError as exc:
        raise HTTPException(status_code=422, detail={"message": str(exc), "code": "invalid_workflow"})
    return _workflow_response(workflow)


@router.get("/runtime")
async def get_runtime(user: CurrentUser):
    user_id = str(user.id)
    now = datetime.now(timezone.utc)
    workflow = await get_or_create_workflow(user_id)
    scope = _user_scope(user_id)

    latest_trigger = (
        await AgentTask.find({"node_id": TRIGGER, **scope}).sort(-AgentTask.created_at).first_or_none()
    )
    current_run = latest_trigger.run_id if latest_trigger else None

    since = now - timedelta(hours=24)
    nodes: dict[str, Any] = {}
    for node in workflow.nodes:
        meta = NODE_CATALOG[node.type]
        latest = (
            await AgentTask.find({"node_id": node.id, **scope}).sort(-AgentTask.created_at).first_or_none()
        )
        status, error = _node_status(latest, now)
        recent = await AgentTask.find(
            {"node_id": node.id, "status": TaskStatus.COMPLETED.value, "created_at": {"$gte": since}, **scope}
        ).to_list(500)
        count = 0
        for t in recent:
            value = (t.output_ref or {}).get(meta["output_key"])
            if isinstance(value, (int, float)):
                count += int(value)
        last_value = (latest.output_ref or {}).get(meta["output_key"]) if latest else None
        nodes[node.id] = {
            "status": status,
            "error": error,
            "run_id": latest.run_id if latest else None,
            "last_output": latest.output_ref if latest else {},
            "last_run_at": (_aware(latest.completed_at) or _aware(latest.started_at)).isoformat()
            if latest and (latest.completed_at or latest.started_at)
            else None,
            "count_24h": count,
            "message": f"{int(last_value)} {meta['output_label']}" if isinstance(last_value, (int, float)) else "",
            "_completed_at": _aware(latest.completed_at) if latest else None,
        }

    active = set(active_nodes(workflow))
    active_edges: list[str] = []
    for e in workflow.edges:
        if e.source not in active or e.target not in active:
            continue
        src, tgt = nodes[e.source], nodes[e.target]
        handed_off = (
            src["status"] == "completed"
            and src["_completed_at"] is not None
            and now - src["_completed_at"] < EDGE_ACTIVE_WINDOW
        )
        if tgt["status"] == "running" or handed_off:
            active_edges.append(f"{e.source}->{e.target}")
    for n in nodes.values():
        n.pop("_completed_at", None)

    settings = await AutopilotSettings.find_one(AutopilotSettings.user_id == user_id)
    return {
        "run_id": current_run,
        "running": any(n["status"] == "running" for n in nodes.values()),
        "nodes": nodes,
        "active_edges": active_edges,
        "autopilot": {
            "status": settings.status.value if settings else "stopped",
            "mode": settings.automation_mode.value if settings else "approval",
            "applications_today": settings.applications_today if settings else 0,
            "daily_cap": settings.max_daily_applications if settings else 0,
            "emergency_stop": settings.emergency_stop if settings else False,
        },
        "generated_at": now.isoformat(),
    }


@router.get("/nodes/{node_id}/tasks")
async def get_node_tasks(user: CurrentUser, node_id: str, limit: int = Query(20, ge=1, le=100)):
    if node_id not in NODE_CATALOG:
        raise HTTPException(status_code=404, detail={"message": "Unknown node", "code": "not_found"})
    tasks = (
        await AgentTask.find({"node_id": node_id, **_user_scope(str(user.id))})
        .sort(-AgentTask.created_at)
        .limit(limit)
        .to_list()
    )
    return {"node_id": node_id, "tasks": [_task_summary(t) for t in tasks]}


@router.post("/run")
async def run_now(user: CurrentUser):
    user_id = str(user.id)
    workflow = await get_or_create_workflow(user_id)
    order = active_nodes(workflow)
    if TRIGGER not in order:
        raise HTTPException(
            status_code=409,
            detail={"message": "The Schedule trigger is disabled, so the pipeline cannot run", "code": "trigger_disabled"},
        )
    run_id = uuid.uuid4().hex
    try:
        from celery import chain

        from app.workers.tasks import discover_jobs, run_user_pipeline

        steps = []
        if JOB_HUNTER in order:
            steps.append(discover_jobs.si(run_id=run_id, user_id=user_id))
        steps.append(run_user_pipeline.si(user_id, run_id=run_id, force=True))
        chain(*steps).apply_async()
    except Exception as exc:
        logger.exception("Could not queue pipeline run")
        raise HTTPException(
            status_code=503,
            detail={"message": f"Could not reach the background worker: {exc}", "code": "worker_unavailable"},
        )
    return {"queued": True, "run_id": run_id, "nodes": order}
