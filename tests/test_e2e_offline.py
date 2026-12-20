"""Offline end-to-end graph test: plan -> execute -> inspect -> done.

No network, no vLLM, no Qdrant. Lead and worker are scripted stubs; file tools
are real but confined to a pytest tmp sandbox. Settings are swapped per test
via monkeypatch so the developer's .env / ~/.metaharness are never touched.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from metaharness import config
from metaharness.config import Settings
from metaharness.graph import nodes


class Msg:
    def __init__(self, content: str, tool_calls: list[dict[str, Any]] | None = None):
        self.content = content
        self.tool_calls = tool_calls or []


class ScriptedAgent:
    """Stand-in for a ChatOpenAI runnable. `respond(messages) -> str` is scripted."""

    def __init__(self, respond: Callable[[list[Any]], str], log: list[list[Any]]):
        self._respond = respond
        self._log = log

    def invoke(self, messages: list[Any]) -> Msg:
        self._log.append(messages)
        return Msg(self._respond(messages))


def _action(tool: str, **args: Any) -> str:
    return "```json\n" + json.dumps({"tool": tool, "args": args}) + "\n```"


def run_graph(task: str, thread_id: str = "t") -> dict[str, Any]:
    """Same topology as graph.builder.build_graph, but with an in-memory saver."""
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, StateGraph

    from metaharness.graph.state import AgentState

    g = StateGraph(AgentState)
    g.add_node("plan", nodes.plan)
    g.add_node("execute", nodes.execute)
    g.add_node("inspect", nodes.inspect)
    g.set_entry_point("plan")
    g.add_edge("plan", "execute")
    g.add_edge("execute", "inspect")
    g.add_conditional_edges(
        "inspect", nodes.route_after_inspect, {"execute": "execute", "end": END}
    )
    app = g.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": thread_id}}
    return app.invoke({"task": task, "status": "running"}, cfg)


@pytest.fixture
def offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Isolated settings + scripted lead/worker. Returns handles for assertions."""
    settings = Settings(
        sandbox_root=tmp_path / "sandbox",
        state_db=tmp_path / "state" / "state.db",
        max_iterations=5,
    )
    monkeypatch.setattr(config, "_settings", settings)

    worker_queue: list[str] = []
    verdicts: list[str] = []
    lead_log: list[list[Any]] = []
    worker_log: list[list[Any]] = []

    def lead_respond(messages: list[Any]) -> str:
        human = messages[-1].content
        if "ordered plan" in human:
            return '```json\n{"steps": ["write the greeting", "read it back"]}\n```'
        return verdicts.pop(0)

    def worker_respond(messages: list[Any]) -> str:
        return worker_queue.pop(0)

    monkeypatch.setattr(nodes, "lead_agent", lambda **kw: ScriptedAgent(lead_respond, lead_log))
    monkeypatch.setattr(
        nodes,
        "worker_agent_with_tools",
        lambda **kw: ScriptedAgent(worker_respond, worker_log),
    )
    return {
        "settings": settings,
        "worker_queue": worker_queue,
        "verdicts": verdicts,
        "lead_log": lead_log,
        "worker_log": worker_log,
    }


def test_plan_execute_inspect_done(offline: dict[str, Any]) -> None:
    offline["worker_queue"].extend(
        [
            _action("write_file", path="greeting.txt", content="hello offline"),
            _action("read_file", path="greeting.txt"),
        ]
    )
    offline["verdicts"].extend(
        [
            "NEXT step one written",
            "DONE both steps verified",
        ]
    )

    final = run_graph("say hello offline", thread_id="e2e-offline")

    assert final["status"] == "done"
    assert final["final_answer"].startswith("DONE")
    assert final["plan"] == ["write the greeting", "read it back"]
    assert final["current_step"] == 1
    assert final["iterations"] == 2

    # Real file tool wrote into the thread sandbox, not the host.
    sandbox_file = offline["settings"].sandbox_root / "e2e-offline" / "greeting.txt"
    assert sandbox_file.read_text() == "hello offline"

    # Lead saw the worker's read-back output before issuing the final verdict.
    last_inspect_human = offline["lead_log"][-1][-1].content
    assert "hello offline" in last_inspect_human
    assert len(offline["worker_log"]) == 2


def test_run_task_uses_real_sqlite_checkpointer(offline: dict[str, Any]) -> None:
    from metaharness.graph import run_task

    offline["worker_queue"].append(_action("list_files", pattern="*.none"))
    offline["verdicts"].append("DONE nothing to do")

    final = run_task("noop", thread_id="e2e-real-builder")

    assert final["status"] == "done"


def test_sum_1_to_10_offline_coding_task(offline: dict[str, Any]) -> None:
    """QA-04: write + run a python sum(1..10) script with zero network/LLM."""
    sum_src = "print(sum(range(1, 11)))\n"
    offline["worker_queue"].extend(
        [
            _action("write_file", path="sum.py", content=sum_src),
            _action("run_shell", cmd="python3 sum.py"),
        ]
    )
    offline["verdicts"].extend(
        [
            "NEXT script written",
            "DONE printed result is 55",
        ]
    )

    final = run_graph(
        "write a python script to sum 1..10, execute it, report result",
        thread_id="e2e-sum-1-10",
    )

    assert final["status"] == "done"
    assert "55" in final["final_answer"]
    sandbox = offline["settings"].sandbox_root / "e2e-sum-1-10"
    assert (sandbox / "sum.py").read_text() == sum_src
    # Shell ran in the sandbox; inspect saw the printed sum.
    last_inspect = offline["lead_log"][-1][-1].content
    assert "55" in last_inspect
    # Final review also sees the accepted write step, not just the last output.
    assert "Accepted steps so far" in last_inspect
    assert "wrote" in last_inspect and "sum.py" in last_inspect
    assert final["iterations"] == 2
