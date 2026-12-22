"""Router node (EXT-01): SIMPLE tasks go worker-only; anything else uses the lead.

Offline: router, worker and lead are scripted stubs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from metaharness import config
from metaharness.config import Settings
from metaharness.graph import nodes


class Msg:
    def __init__(self, content: str):
        self.content = content
        self.tool_calls: list[dict[str, Any]] = []


class Agent:
    def __init__(self, text_fn: Any, log: list[Any] | None = None):
        self._fn = text_fn
        self._log = log if log is not None else []

    def invoke(self, messages: list[Any]) -> Msg:
        self._log.append(messages)
        return Msg(self._fn(messages))


def _action(tool: str, **args: Any) -> str:
    return "```json\n" + json.dumps({"tool": tool, "args": args}) + "\n```"


def run_graph(task: str) -> dict[str, Any]:
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import StateGraph

    from metaharness.graph.builder import add_nodes_and_edges
    from metaharness.graph.state import AgentState

    g = StateGraph(AgentState)
    add_nodes_and_edges(g)
    app = g.compile(checkpointer=InMemorySaver())
    return app.invoke({"task": task, "status": "running"}, {"configurable": {"thread_id": "r"}})


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    s = Settings(
        sandbox_root=tmp_path / "sandbox",
        state_db=tmp_path / "state.db",
        max_iterations=5,
        router_enabled=True,
    )
    monkeypatch.setattr(config, "_settings", s)
    logs: dict[str, list[Any]] = {"router": [], "lead": [], "worker": []}
    state: dict[str, Any] = {"label": "SIMPLE", "worker": [], "lead_verdict": "DONE ok"}

    def lead_respond(messages: list[Any]) -> str:
        if "ordered plan" in messages[-1].content:
            return '{"steps": ["only step"]}'
        return str(state["lead_verdict"])

    def router_respond(messages: list[Any]) -> str:
        label = state["label"]
        if isinstance(label, Exception):
            raise label
        return str(label)

    monkeypatch.setattr(nodes, "router_agent", lambda: Agent(router_respond, logs["router"]))
    monkeypatch.setattr(nodes, "lead_agent", lambda **kw: Agent(lead_respond, logs["lead"]))
    worker_kwargs: list[dict[str, Any]] = []

    def worker_factory(**kw: Any) -> Agent:
        worker_kwargs.append(kw)
        return Agent(lambda m: state["worker"].pop(0), logs["worker"])

    monkeypatch.setattr(nodes, "worker_agent_with_tools", worker_factory)
    return {"settings": s, "logs": logs, "state": state, "worker_kwargs": worker_kwargs}


def test_direct_path_disables_worker_thinking(env: dict[str, Any]) -> None:
    env["state"]["worker"] = [_action("read_file", path="missing.txt"), _action("list_files")]
    run_graph("show missing.txt")
    assert env["worker_kwargs"] == [{"thinking": False}, {"thinking": True}]


def test_worker_thinking_setting_disables_full_path_thinking(env: dict[str, Any]) -> None:
    env["settings"].worker_thinking = False
    env["state"]["worker"] = [_action("read_file", path="missing.txt"), _action("list_files")]
    run_graph("show missing.txt")
    assert env["worker_kwargs"] == [{"thinking": False}, {"thinking": False}]


def test_simple_task_skips_lead(env: dict[str, Any]) -> None:
    env["state"]["worker"] = [_action("list_files")]
    out = run_graph("list the files")
    assert out["route"] == "direct"
    assert out["status"] == "done"
    assert out["final_answer"] == "(empty sandbox)"
    assert env["logs"]["lead"] == []


def test_simple_prose_answer_is_final(env: dict[str, Any]) -> None:
    env["state"]["worker"] = ["4"]
    out = run_graph("what is 2+2?")
    assert (out["route"], out["status"], out["final_answer"]) == ("direct", "done", "4")


def test_complex_task_uses_lead(env: dict[str, Any]) -> None:
    env["state"]["label"] = "COMPLEX"
    env["state"]["worker"] = [_action("list_files")]
    out = run_graph("write a script, run it, and fix any errors")
    assert out["route"] == "full"
    assert out["status"] == "done"
    assert len(env["logs"]["lead"]) == 2  # plan + inspect


def test_failed_direct_attempt_escalates_to_lead(env: dict[str, Any]) -> None:
    env["state"]["worker"] = [_action("read_file", path="missing.txt"), _action("list_files")]
    out = run_graph("show missing.txt")
    assert out["route"] == "full"
    assert out["status"] == "done"
    assert len(env["logs"]["worker"]) == 2
    assert len(env["logs"]["lead"]) == 2


def test_classifier_down_takes_full_path(env: dict[str, Any]) -> None:
    env["state"]["label"] = ConnectionError("worker down")
    env["state"]["worker"] = [_action("list_files")]
    out = run_graph("list the files")
    assert out["route"] == "full"
    assert out["status"] == "done"


@pytest.mark.parametrize("label", ["", "maybe", "COMPLEX.", "simple-ish"])
def test_unclear_label_takes_full_path(env: dict[str, Any], label: str) -> None:
    env["state"]["label"] = label
    assert nodes.route({"task": "x"})["route"] == "full"


@pytest.mark.parametrize("label", ["SIMPLE", "simple", "**SIMPLE**", "Simple."])
def test_simple_label_variants(env: dict[str, Any], label: str) -> None:
    env["state"]["label"] = label
    assert nodes.route({"task": "x"})["route"] == "direct"


def test_long_task_skips_classifier(env: dict[str, Any]) -> None:
    out = nodes.route({"task": "x" * (env["settings"].router_max_chars + 1)})
    assert out == {"route": "full"}
    assert env["logs"]["router"] == []


def test_disabled_router_skips_classifier(env: dict[str, Any]) -> None:
    env["settings"].router_enabled = False
    assert nodes.route({"task": "list files"}) == {"route": "full"}
    assert env["logs"]["router"] == []


@pytest.mark.parametrize(
    ("result", "failed"),
    [
        ("", True),
        ("ERROR: no such file: a", True),
        ('Traceback (most recent call last):\n  File "a.py"', True),
        ("(exit 2, no output)", True),
        ("(exit 0, no output)", False),
        ("55", False),
        ("wrote 12 bytes to a.py", False),
    ],
)
def test_looks_failed(result: str, failed: bool) -> None:
    assert nodes._looks_failed(result) is failed
