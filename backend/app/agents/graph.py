"""LangGraph state graph built from the user's saved pipeline workflow.

Each active workflow node becomes one graph node. Nodes are chained in the
workflow's dependency order, so a stage only starts after everything that feeds it.
"""

from __future__ import annotations

import operator
from typing import Annotated, Awaitable, Callable, TypedDict

from langgraph.graph import END, StateGraph


class GraphState(TypedDict, total=False):
    user_id: str
    run_id: str
    completed: Annotated[list[str], operator.add]


StageRunner = Callable[[str], Awaitable[None]]


def build_workflow_graph(stages: list[str], run_stage: StageRunner):
    graph = StateGraph(GraphState)

    def make_node(node_id: str):
        async def node(state: GraphState) -> GraphState:
            await run_stage(node_id)
            return {"completed": [node_id]}

        return node

    if not stages:
        async def noop(state: GraphState) -> GraphState:
            return {"completed": []}

        graph.add_node("noop", noop)
        graph.set_entry_point("noop")
        graph.add_edge("noop", END)
        return graph.compile()

    for node_id in stages:
        graph.add_node(node_id, make_node(node_id))
    graph.set_entry_point(stages[0])
    for current, nxt in zip(stages, stages[1:]):
        graph.add_edge(current, nxt)
    graph.add_edge(stages[-1], END)
    return graph.compile()


async def run_pipeline_graph(user_id: str):
    from app.agents.orchestrator import orchestrator

    return await orchestrator.run_user_pipeline(user_id)
