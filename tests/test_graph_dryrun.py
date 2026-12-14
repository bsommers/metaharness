"""Graph tests with stubbed model calls (no GPU / no network required)."""
from __future__ import annotations

import pytest

from metaharness import graph
from metaharness.graph import nodes
from metaharness.graph.nodes import parse_action


class FakeResp:
    def __init__(self, content: str):
        self.content = content


def test_parse_action():
    text = 'Sure!\n```json\n{"tool": "run_shell", "args": {"cmd": "echo hi"}}\n```\nbye'
    assert parse_action(text)["tool"] == "run_shell"
    assert parse_action("no json here") is None
    assert parse_action("```json\n{\"notool\": 1}\n```") is None


def test_route_end_conditions(monkeypatch):
    from metaharness.config import get_settings

    s = get_settings()
    state_done = {"status": "done"}
    assert nodes.route_after_inspect(state_done) == "end"
    state_running = {"status": "running", "iterations": 0}
    assert nodes.route_after_inspect(state_running) == "execute"
    state_burned = {"status": "running", "iterations": s.max_iterations}
    assert nodes.route_after_inspect(state_burned) == "end"


def test_inspect_verdicts(monkeypatch):
    seq = iter(["DONE all goals reached\nbecause it works"])

    def fake_invoke(self, messages):
        return FakeResp(next(seq))

    monkeypatch.setattr("metaharness.agents.lead.ChatOpenAI", lambda **kw: object())
    lead = FakeResp("DONE")
    monkeypatch.setattr(graph.nodes, "lead_agent", lambda **kw: type("L", (), {"invoke": lambda self, m: lead})())
    out = nodes.inspect({"task": "t", "plan": ["a"], "current_step": 0,
                         "step_result": "ok", "iterations": 0})
    assert out["status"] == "done"


def _stub(monkeypatch, name, resp):
    monkeypatch.setattr(nodes, name, lambda **kw: type("A", (), {"invoke": lambda self, m: resp})())


def test_parse_action_raw_json():
    assert parse_action('{"tool": "list_files", "args": {}}')["tool"] == "list_files"
    assert parse_action('{"x": 1}') is None


def test_list_files_dispatch(monkeypatch):
    _stub(monkeypatch, "worker_agent", FakeResp('{"tool": "list_files", "args": {"pattern": "*.py"}}'))
    seen = {}
    monkeypatch.setattr(
        nodes.files,
        "list_files",
        lambda pattern=None, task_id="adhoc": seen.setdefault("p", pattern) or "x",
    )
    out = nodes.execute({"plan": ["s"], "current_step": 0}, {})
    assert seen["p"] == "*.py" and out["step_result"] == "*.py"


def test_unknown_tool_reports_error(monkeypatch):
    _stub(monkeypatch, "worker_agent", FakeResp('{"tool": "nope", "args": {}}'))
    out = nodes.execute({"plan": ["s"], "current_step": 0}, {})
    assert out["step_result"].startswith("ERROR")


def test_resolve_action_tool_calls():
    class R:
        content = ""
        tool_calls = [{"name": "read_file", "args": {"path": "a"}, "id": "1"}]

    assert nodes.resolve_action(R()) == {"tool": "read_file", "args": {"path": "a"}}
    assert nodes.resolve_action(FakeResp('{"tool":"list_files"}'))["tool"] == "list_files"


def test_plan_structured(monkeypatch):
    _stub(monkeypatch, "lead_agent", FakeResp('{"steps": ["a", "b"]}'))
    assert nodes.plan({"task": "t"})["plan"] == ["a", "b"]
    _stub(monkeypatch, "lead_agent", FakeResp("- one\n- two"))
    assert nodes.plan({"task": "t"})["plan"] == ["one", "two"]


@pytest.mark.parametrize("text,upd", [
    ("RETRY: fix it", {"iterations": 1}),
    ("**NEXT.** go", {"current_step": 1, "iterations": 1}),
    ("failed - bad", {"status": "failed"}),
    ("garbage", {"status": "failed"}),
])
def test_inspect_paths(monkeypatch, text, upd):
    _stub(monkeypatch, "lead_agent", FakeResp(text))
    out = nodes.inspect({"task": "t", "plan": ["a", "b"], "current_step": 0,
                         "step_result": "r", "iterations": 0})
    for k, v in upd.items():
        assert out[k] == v
