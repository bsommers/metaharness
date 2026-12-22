"""Graph tests with stubbed model calls (no GPU / no network required)."""
from __future__ import annotations

import pytest

from metaharness import graph
from metaharness.graph import nodes
from metaharness.graph.nodes import parse_action


class FakeResp:
    def __init__(self, content: str, tool_calls: list | None = None):
        self.content = content
        self.tool_calls = tool_calls or []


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


def test_parse_action_ignores_trailing_junk():
    assert parse_action('{"tool": "list_files", "args": {}}"}')["tool"] == "list_files"


def test_parse_action_repairs_double_escaped_quotes():
    text = '{"tool": "write_file", "args": {"path": "f.py", "content": "if n == \\\\"m\\\\":\\n  pass"}}'
    act = parse_action(text)
    assert act["args"]["content"] == 'if n == "m":\n  pass'


def test_unparseable_action_is_an_error_not_a_result(monkeypatch):
    # Real Granite output with thinking off: double-escaped quote ends the string early.
    bad = '{"tool": "write_file", "args": {"path": "fib.py", "content": "x == \\\\"m\\\\":\\n"}"}'
    _stub(monkeypatch, "worker_agent_with_tools", FakeResp(bad))
    out = nodes.execute({"plan": ["write fib.py"], "current_step": 0}, {})
    assert out["step_result"].startswith("ERROR: the tool call could not be parsed")
    xml = "<tool_call>\n<function=run_shell>\n</tool_call>"
    _stub(monkeypatch, "worker_agent_with_tools", FakeResp(xml))
    assert nodes.execute({"plan": ["s"], "current_step": 0}, {})["step_result"].startswith("ERROR")


def test_plain_prose_is_still_a_result(monkeypatch):
    _stub(monkeypatch, "worker_agent_with_tools", FakeResp("The answer is 42."))
    assert nodes.execute({"plan": ["s"], "current_step": 0}, {})["step_result"] == "The answer is 42."


def test_list_files_dispatch(monkeypatch):
    _stub(
        monkeypatch,
        "worker_agent_with_tools",
        FakeResp('{"tool": "list_files", "args": {"pattern": "*.py"}}'),
    )
    seen = {}
    monkeypatch.setattr(
        nodes.files,
        "list_files",
        lambda pattern=None, task_id="adhoc": seen.setdefault("p", pattern) or "x",
    )
    out = nodes.execute({"plan": ["s"], "current_step": 0}, {})
    assert seen["p"] == "*.py" and out["step_result"] == "*.py"


def test_unknown_tool_reports_error(monkeypatch):
    _stub(monkeypatch, "worker_agent_with_tools", FakeResp('{"tool": "nope", "args": {}}'))
    out = nodes.execute({"plan": ["s"], "current_step": 0}, {})
    assert out["step_result"].startswith("ERROR")


def test_execute_native_tool_calls(monkeypatch):
    """Primary path: AIMessage.tool_calls without JSON text."""
    _stub(
        monkeypatch,
        "worker_agent_with_tools",
        FakeResp("", tool_calls=[{"name": "read_file", "args": {"path": "a.py"}, "id": "1"}]),
    )
    seen = {}
    def _read(path, task_id="adhoc"):
        seen["path"] = path
        return "ok"

    monkeypatch.setattr(nodes.files, "read_file", _read)
    out = nodes.execute({"plan": ["read a"], "current_step": 0}, {})
    assert seen["path"] == "a.py" and out["step_result"] == "ok"


def test_search_knowledge_dispatch(monkeypatch):
    _stub(
        monkeypatch,
        "worker_agent_with_tools",
        FakeResp("", tool_calls=[{"name": "search_knowledge", "args": {"query": "lead"}, "id": "1"}]),
    )
    monkeypatch.setattr(nodes.knowledge, "search", lambda query, k=5: f"hit:{query}")
    out = nodes.execute({"plan": ["search kb"], "current_step": 0}, {})
    assert out["step_result"] == "hit:lead"


def test_resolve_action_tool_calls():
    class R:
        content = ""
        tool_calls = [{"name": "read_file", "args": {"path": "a"}, "id": "1"}]

    assert nodes.resolve_action(R()) == {"tool": "read_file", "args": {"path": "a"}}
    assert nodes.resolve_action(FakeResp('{"tool":"list_files"}'))["tool"] == "list_files"


def test_parse_granite_tool_call():
    blob = (
        "thinking...</think>\n"
        "<tool_call>\n"
        "<function=list_files>\n"
        "<parameter=pattern>\n"
        "*.md\n"
        "</parameter>\n"
        "</function>\n"
        "</tool_call>\n"
    )
    assert nodes.parse_granite_tool_call(blob) == {
        "tool": "list_files",
        "args": {"pattern": "*.md"},
    }
    assert nodes.resolve_action(FakeResp(blob))["tool"] == "list_files"


def test_resolve_action_tool_calls_with_xml_arguments():
    """vLLM sometimes puts Granite XML into function.arguments instead of JSON."""
    xml = (
        "<tool_call><function=run_shell>"
        "<parameter=cmd>python3 -c 'print(1)'</parameter>"
        "</function></tool_call>"
    )

    class R:
        content = ""
        tool_calls = [{"name": "run_shell", "args": xml, "id": "1"}]

    assert nodes.resolve_action(R()) == {
        "tool": "run_shell",
        "args": {"cmd": "python3 -c 'print(1)'"},
    }


def test_plan_structured(monkeypatch):
    _stub(monkeypatch, "lead_agent", FakeResp('{"steps": ["a", "b"]}'))
    assert nodes.plan({"task": "t"})["plan"] == ["a", "b"]
    _stub(monkeypatch, "lead_agent", FakeResp("- one\n- two"))
    assert nodes.plan({"task": "t"})["plan"] == ["one", "two"]


def test_worker_tools_cover_all_actions():
    from metaharness.agents.worker import worker_system_prompt, worker_tools
    from metaharness.graph.actions import ToolName

    names = {t["function"]["name"] for t in worker_tools()}
    assert names == {t.value for t in ToolName}
    assert "native tool" in worker_system_prompt().lower() or "tool call" in worker_system_prompt().lower()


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
