"""Assemble the LangGraph StateGraph."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from ..config import get_settings
from .nodes import (
    direct_check,
    execute,
    inspect,
    plan,
    route,
    route_after_direct,
    route_after_execute,
    route_after_inspect,
    route_after_route,
)
from .state import AgentState

# Keep connections alive for the process lifetime. SqliteSaver.from_conn_string
# returns a context manager; exiting it closes the DB and breaks resumes.
_CHECKPOINT_CONNS: dict[str, sqlite3.Connection] = {}


def _sqlite_checkpointer(db_path: Path) -> SqliteSaver:
    key = str(db_path.resolve())
    conn = _CHECKPOINT_CONNS.get(key)
    if conn is None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(key, check_same_thread=False)
        _CHECKPOINT_CONNS[key] = conn
    return SqliteSaver(conn)


def add_nodes_and_edges(g: StateGraph) -> None:
    """route → (direct: execute → direct_check) | (full: plan → execute → inspect loop)."""
    g.add_node("route", route)
    g.add_node("plan", plan)
    g.add_node("execute", execute)
    g.add_node("inspect", inspect)
    g.add_node("direct_check", direct_check)

    g.set_entry_point("route")
    g.add_conditional_edges("route", route_after_route, {"execute": "execute", "plan": "plan"})
    g.add_edge("plan", "execute")
    g.add_conditional_edges(
        "execute", route_after_execute, {"direct_check": "direct_check", "inspect": "inspect"}
    )
    g.add_conditional_edges("direct_check", route_after_direct, {"end": END, "plan": "plan"})
    g.add_conditional_edges("inspect", route_after_inspect, {"execute": "execute", "end": END})


def build_graph(task_id: str | None = None) -> CompiledStateGraph:
    g = StateGraph(AgentState)
    add_nodes_and_edges(g)
    return g.compile(checkpointer=_sqlite_checkpointer(Path(get_settings().state_db)))


def run_task(
    task: str,
    *,
    thread_id: str | None = None,
    verbose: bool = False,
    resume: bool = False,
) -> dict[str, Any]:
    """Run a task to completion. `thread_id` enables checkpoint resume.

    When ``resume=True``, continue from the last checkpoint for ``thread_id``
    (pass ``None`` input to LangGraph) instead of starting a fresh plan.
    """
    g = build_graph()
    cfg = cast(
        RunnableConfig,
        {"configurable": {"thread_id": thread_id or "adhoc"}},
    )
    inp: dict[str, Any] | None = None if resume else {"task": task, "status": "running"}
    final_state: dict[str, Any] = {}
    for chunk in g.stream(inp, cfg, stream_mode="values"):
        if verbose:
            import json

            print(
                json.dumps(
                    {k: v for k, v in chunk.items() if k != "messages"},
                    indent=2,
                    default=str,
                )
            )
        final_state = cast(dict[str, Any], chunk)
    return final_state
