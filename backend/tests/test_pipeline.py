"""Workflow rules behind the Pipeline page and the orchestrator's run order."""

from types import SimpleNamespace

import pytest

from app.agents.orchestrator import run_stages
from app.models.pipeline import WorkflowEdge
from app.services.pipeline_workflow import (
    NODE_CATALOG,
    WorkflowValidationError,
    _find_cycle,
    active_nodes,
    default_edges,
    default_nodes,
    node_config,
    validate_workflow,
)


def _workflow(nodes=None, edges=None):
    return SimpleNamespace(nodes=nodes or default_nodes(), edges=edges or default_edges())


def test_default_workflow_is_valid_and_runs_every_agent_in_order():
    nodes, edges = validate_workflow(default_nodes(), default_edges())
    assert {n.id for n in nodes} == set(NODE_CATALOG)
    order = active_nodes(_workflow(nodes, edges))
    assert set(order) == set(NODE_CATALOG)
    for a, b in [
        ("trigger", "job_hunter"),
        ("job_hunter", "job_matching"),
        ("job_matching", "cv_tailoring"),
        ("cv_tailoring", "application_answers"),
        ("application_answers", "submission"),
        ("submission", "telegram_notifier"),
    ]:
        assert order.index(a) < order.index(b)


def test_invalid_connection_is_rejected():
    edges = default_edges() + [WorkflowEdge(source="submission", target="job_matching")]
    with pytest.raises(WorkflowValidationError, match="cannot connect"):
        validate_workflow(default_nodes(), edges)


def test_nodes_cannot_be_deleted():
    nodes = [n for n in default_nodes() if n.id != "submission"]
    with pytest.raises(WorkflowValidationError, match="only disabled"):
        validate_workflow(nodes, default_edges())


def test_cycle_detection():
    edges = [WorkflowEdge(source="a", target="b"), WorkflowEdge(source="b", target="a")]
    assert _find_cycle(["a", "b"], edges) is True
    assert _find_cycle(["a", "b"], edges[:1]) is False


def test_disabled_node_is_skipped_along_with_what_only_it_feeds():
    nodes = default_nodes()
    for n in nodes:
        if n.id == "job_matching":
            n.enabled = False
    order = active_nodes(_workflow(nodes))
    stages = run_stages(_workflow(nodes))
    assert "job_matching" not in order
    assert "cv_tailoring" not in order
    assert "submission" not in order
    assert stages == []
    # The Gmail branch has its own root, so it keeps running.
    assert "response_monitor" in order and "telegram_notifier" in order


def test_disabling_submission_keeps_earlier_stages():
    nodes = default_nodes()
    for n in nodes:
        if n.id == "submission":
            n.enabled = False
    stages = run_stages(_workflow(nodes))
    assert stages == ["job_matching", "cv_tailoring", "application_answers", "telegram_notifier"]


def test_trigger_can_feed_matching_directly_when_hunter_is_disabled():
    nodes = default_nodes()
    for n in nodes:
        if n.id == "job_hunter":
            n.enabled = False
    edges = default_edges() + [WorkflowEdge(source="trigger", target="job_matching")]
    nodes, edges = validate_workflow(nodes, edges)
    order = active_nodes(_workflow(nodes, edges))
    assert "job_hunter" not in order
    assert "job_matching" in order and "submission" in order


def test_node_config_is_clamped_and_overrides_defaults():
    nodes = default_nodes()
    for n in nodes:
        if n.id == "cv_tailoring":
            n.config = {"max_per_run": 500}
        if n.id == "application_answers":
            n.config = {"auto_answer_sensitive": False}
    nodes, edges = validate_workflow(nodes, default_edges())
    wf = _workflow(nodes, edges)
    assert node_config(wf, "cv_tailoring")["max_per_run"] == 50
    assert node_config(wf, "application_answers")["auto_answer_sensitive"] is False
    assert node_config(wf, "job_matching")["lookback_hours"] == 48


def test_non_numeric_config_is_rejected():
    nodes = default_nodes()
    for n in nodes:
        if n.id == "submission":
            n.config = {"daily_cap": "lots"}
    with pytest.raises(WorkflowValidationError, match="must be a number"):
        validate_workflow(nodes, default_edges())
