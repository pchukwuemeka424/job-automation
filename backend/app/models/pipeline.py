"""Editable agent workflow shown on the Pipeline page."""

from datetime import datetime, timezone
from typing import Any

from beanie import Document, Indexed
from pydantic import BaseModel, Field
from pymongo import IndexModel


class WorkflowPosition(BaseModel):
    x: float = 0.0
    y: float = 0.0


class WorkflowNode(BaseModel):
    id: str
    type: str
    enabled: bool = True
    position: WorkflowPosition = Field(default_factory=WorkflowPosition)
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    source: str
    target: str


class PipelineWorkflow(Document):
    user_id: Indexed(str, unique=True)
    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "pipeline_workflows"
        indexes = [IndexModel([("user_id", 1)], unique=True)]
