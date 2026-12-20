"""Failure-injection tests: tool crashes, exhausted budgets, endpoints down.

All offline. Lead/worker are scripted; httpx and graph entry points are patched
so no socket is ever opened.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from metaharness import config
from metaharness.config import Settings
from metaharness.graph import nodes


class Msg:
    def __init__(self, content: str):
        self.content = content
        self.tool_calls: list[dict[str, Any]] = []


class Agent:
    def __init__(self, text_fn: Any):
        self._fn = text_fn

    def invoke(self, messages: list[Any]) -> Msg:
        return Msg(self._fn(messages))


def _action(tool: str, **args: Any) -> str:
    return "```json\n" + json.dumps({"tool": tool, "args": args}) + "\n```"


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    s = Settings(
        sandbox_root=tmp_path / "sandbox",
        state_db=tmp_path / "state" / "state.db",
        max_iterations=5,
    )
    monkeypatch.setattr(config, "_settings", s)
    return s


def _script_lead(monkeypatch: pytest.MonkeyPatch, verdict: str) -> None:
    def respond(messages: list[Any]) -> str:
        if "ordered plan" in messages[-1].content:
            return '{"steps": ["only step"]}'
        return verdict

    monkeypatch.setattr(nodes, "lead_agent", lambda **kw: Agent(respond))


def _script_worker(monkeypatch: pytest.MonkeyPatch, reply: str) -> None:
    monkeypatch.setattr(nodes, "worker_agent_with_tools", lambda **kw: Agent(lambda m: reply))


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


# ------------------------------------------------------------ (a) tool crashes
def test_tool_exception_becomes_error_string(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    def boom(path: str, task_id: str = "adhoc") -> str:
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(nodes.files, "read_file", boom)
    _script_worker(monkeypatch, _action("read_file", path="x.txt"))

    out = nodes.execute({"plan": ["s"], "current_step": 0}, {})

    assert out["step_result"] == "ERROR: disk on fire"


def test_sandbox_escape_is_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
):
    (tmp_path / "secret.txt").write_text("nope")
    settings.sandbox_root.mkdir(parents=True, exist_ok=True)
    _script_worker(monkeypatch, _action("read_file", path="../secret.txt"))

    out = nodes.execute({"plan": ["s"], "current_step": 0}, {})

    assert out["step_result"].startswith("ERROR: path escapes sandbox")


def test_tool_failure_does_not_crash_graph(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    def boom(**kw: Any) -> str:
        raise OSError("io error")

    monkeypatch.setattr(nodes.files, "write_file", boom)
    _script_worker(monkeypatch, _action("write_file", path="a", content="b"))
    _script_lead(monkeypatch, "FAILED tool errors are unrecoverable")

    final = run_graph("write something", thread_id="resil-tool")

    assert final["status"] == "failed"
    assert final["step_result"] == "ERROR: io error"


# ------------------------------------------------------- (b) budget exhaustion
def test_inspect_with_budget_spent_marks_failed(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
):
    _script_lead(monkeypatch, "RETRY still broken")
    state = {
        "task": "t",
        "plan": ["a"],
        "current_step": 0,
        "step_result": "r",
        "iterations": settings.max_iterations,
    }

    out = nodes.inspect(state)

    assert out["status"] == "failed"
    assert "iteration budget exhausted" in out["final_answer"]


def test_route_ends_when_budget_spent(settings: Settings):
    assert (
        nodes.route_after_inspect({"status": "running", "iterations": settings.max_iterations})
        == "end"
    )


def test_run_task_retry_forever_ends_failed(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    settings.max_iterations = 2
    _script_worker(monkeypatch, _action("list_files", pattern="*.none"))
    _script_lead(monkeypatch, "RETRY keep trying")

    final = run_graph("never converges", thread_id="resil-budget")

    assert final["status"] == "failed"
    assert "iteration budget exhausted" in final.get("final_answer", "")


# --------------------------------------------------------- (c) endpoint down
def test_models_endpoint_down_exits_nonzero(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    from metaharness.cli import app

    def refuse(url: str, **kw: Any) -> None:
        raise httpx.ConnectError("connection refused", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", refuse)

    result = CliRunner().invoke(app, ["models"])

    assert result.exit_code == 1
    assert "ConnectError" in result.output


def test_models_endpoint_up_exits_zero(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    from metaharness.cli import app

    class OK:
        def json(self) -> dict[str, Any]:
            return {"data": [{"id": "lead"}]}

    monkeypatch.setattr(httpx, "get", lambda url, **kw: OK())

    result = CliRunner().invoke(app, ["models"])

    assert result.exit_code == 0
    assert "lead" in result.output


def test_run_command_reports_backend_failure(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    from metaharness import graph
    from metaharness.cli import app

    def down(task: str, **kw: Any) -> dict[str, Any]:
        raise ConnectionError("vLLM unreachable")

    monkeypatch.setattr(graph, "run_task", down)

    result = CliRunner().invoke(app, ["run", "hello"])

    assert result.exit_code == 1
    assert "vLLM unreachable" in result.output


def test_retry_feedback_reaches_worker(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    prompts: list[str] = []
    replies = [
        _action("write_file", path="/abs.py", content="x"),
        _action("write_file", path="abs.py", content="x"),
    ]

    def worker_respond(messages: list[Any]) -> str:
        prompts.append(messages[-1].content)
        return replies.pop(0)

    verdicts = ["RETRY use a relative path", "DONE written"]

    def lead_respond(messages: list[Any]) -> str:
        if "ordered plan" in messages[-1].content:
            return '{"steps": ["write abs.py"]}'
        return verdicts.pop(0)

    monkeypatch.setattr(nodes, "worker_agent_with_tools", lambda **kw: Agent(worker_respond))
    monkeypatch.setattr(nodes, "lead_agent", lambda **kw: Agent(lead_respond))

    final = run_graph("write a file", thread_id="resil-feedback")

    assert final["status"] == "done"
    assert "Reviewer feedback" not in prompts[0]
    assert "use a relative path" in prompts[1]
    assert "path escapes sandbox: /abs.py" in prompts[1]
    assert (settings.sandbox_root / "resil-feedback" / "abs.py").read_text() == "x"


# --------------------------------------- (d) worker down + checkpoint resume
def test_worker_unreachable_becomes_error_string(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
):
    def boom(**kw: Any) -> Agent:
        raise ConnectionError("vLLM worker stopped")

    monkeypatch.setattr(nodes, "worker_agent_with_tools", boom)

    out = nodes.execute({"plan": ["run something"], "current_step": 0}, {})

    assert out["status"] == "degraded"
    assert "worker unavailable" in out["step_result"]
    assert "ConnectionError" in out["step_result"]


def test_worker_down_then_recover_completes(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    """QA-05 graceful degradation: first invoke fails, RETRY, then succeeds."""
    calls = {"n": 0}

    class FlakyWorker:
        def invoke(self, messages: list[Any]) -> Msg:
            calls["n"] += 1
            if calls["n"] == 1:
                raise ConnectionError("container stopped mid-task")
            return Msg(_action("list_files", pattern="*.none"))

    monkeypatch.setattr(nodes, "worker_agent_with_tools", lambda **kw: FlakyWorker())
    _script_lead(monkeypatch, "RETRY wait for worker")

    # Override lead so second inspect says DONE after recovery.
    verdicts = ["RETRY wait for worker", "DONE recovered"]

    def respond(messages: list[Any]) -> str:
        if "ordered plan" in messages[-1].content:
            return '{"steps": ["only step"]}'
        return verdicts.pop(0)

    monkeypatch.setattr(nodes, "lead_agent", lambda **kw: Agent(respond))

    final = run_graph("survive worker bounce", thread_id="resil-worker-bounce")

    assert final["status"] == "done"
    assert calls["n"] == 2
    assert "DONE" in final["final_answer"]


def test_checkpoint_resume_after_interrupt(monkeypatch: pytest.MonkeyPatch, settings: Settings):
    """QA-05: interrupt after first inspect, then resume from SQLite checkpoint."""
    from langgraph.graph import END, StateGraph

    from metaharness.graph.builder import _sqlite_checkpointer
    from metaharness.graph.state import AgentState

    worker_queue = [
        _action("write_file", path="a.txt", content="one"),
        _action("write_file", path="b.txt", content="two"),
    ]
    verdicts = ["NEXT advance", "DONE both steps"]

    def lead_respond(messages: list[Any]) -> str:
        if "ordered plan" in messages[-1].content:
            return '{"steps": ["write a", "write b"]}'
        return verdicts.pop(0)

    def worker_respond(messages: list[Any]) -> str:
        return worker_queue.pop(0)

    monkeypatch.setattr(nodes, "lead_agent", lambda **kw: Agent(lead_respond))
    monkeypatch.setattr(nodes, "worker_agent_with_tools", lambda **kw: Agent(worker_respond))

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
    app = g.compile(checkpointer=_sqlite_checkpointer(settings.state_db))
    cfg = {"configurable": {"thread_id": "resil-resume"}}

    mid: dict[str, Any] | None = None
    for chunk in app.stream(
        {"task": "two writes", "status": "running"},
        cfg,
        stream_mode="values",
        interrupt_after=["inspect"],
    ):
        mid = chunk

    assert mid is not None
    assert mid.get("current_step") == 1
    assert mid.get("status") not in ("done", "failed")
    assert (settings.sandbox_root / "resil-resume" / "a.txt").read_text() == "one"
    assert not (settings.sandbox_root / "resil-resume" / "b.txt").exists()

    final: dict[str, Any] | None = None
    for chunk in app.stream(None, cfg, stream_mode="values"):
        final = chunk

    assert final is not None
    assert final["status"] == "done"
    assert (settings.sandbox_root / "resil-resume" / "b.txt").read_text() == "two"
