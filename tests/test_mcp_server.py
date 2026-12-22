"""MCP server (EXT-03): tool surface, sandbox confinement, agent-loop wrapper. Offline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import anyio
import pytest

pytest.importorskip("mcp")

from metaharness import config  # noqa: E402
from metaharness.config import Settings  # noqa: E402
from metaharness.mcp_server import build_server  # noqa: E402
from metaharness.tools.sandbox import task_sandbox_dir  # noqa: E402


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    s = Settings(sandbox_root=tmp_path / "sandbox", state_db=tmp_path / "state.db")
    monkeypatch.setattr(config, "_settings", s)
    return build_server()


def call(server: Any, name: str, **args: Any) -> str:
    async def _go() -> Any:
        return await server.call_tool(name, args)

    result = anyio.run(_go)
    content = getattr(result, "content", result)
    if isinstance(content, tuple):  # some SDK versions return (content, structured)
        content = content[0]
    return "".join(getattr(c, "text", str(c)) for c in content)


def test_tool_surface(server: Any) -> None:
    names = {t.name for t in anyio.run(server.list_tools)}
    assert names == {
        "run_shell",
        "write_file",
        "read_file",
        "list_files",
        "search_knowledge",
        "run_task",
    }


def test_file_roundtrip(server: Any, tmp_path: Path) -> None:
    assert "wrote 2 bytes" in call(server, "write_file", path="a.txt", content="hi")
    assert call(server, "read_file", path="a.txt") == "hi"
    assert call(server, "list_files") == "a.txt"
    assert (tmp_path / "sandbox" / "mcp" / "a.txt").read_text() == "hi"


def test_run_shell_in_sandbox(server: Any) -> None:
    call(server, "write_file", path="x.txt", content="42", task_id="t1")
    assert "42" in call(server, "run_shell", cmd="cat x.txt", task_id="t1")


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("read_file", {"path": "../../etc/passwd"}),
        ("write_file", {"path": "/tmp/evil.txt", "content": "x"}),
        ("list_files", {"pattern": "../*"}),
        ("list_files", {"task_id": "../outside"}),
        ("run_shell", {"cmd": "true", "task_id": "a/b"}),
        ("run_task", {"task": "x", "thread_id": ".."}),
    ],
)
def test_escapes_are_errors(server: Any, tmp_path: Path, tool: str, args: dict[str, Any]) -> None:
    assert call(server, tool, **args).startswith("ERROR")
    assert not (tmp_path / "outside").exists()


@pytest.mark.parametrize("bad", ["", "..", ".hidden", "a/b", "../x", "x" * 65, "a b"])
def test_task_sandbox_dir_rejects_bad_ids(server: Any, bad: str) -> None:
    with pytest.raises(ValueError):
        task_sandbox_dir(bad)


def test_search_knowledge_down_is_error_text(server: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from metaharness.tools import knowledge

    def down(*a: Any, **k: Any) -> str:
        raise ConnectionError("qdrant down")

    monkeypatch.setattr(knowledge, "search", down)
    assert call(server, "search_knowledge", query="q").startswith("ERROR: knowledge base")


def test_run_task_reports_state(server: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from metaharness import graph

    seen: dict[str, Any] = {}

    def fake(task: str, *, thread_id: str | None = None, **kw: Any) -> dict[str, Any]:
        seen.update(task=task, thread_id=thread_id)
        return {"status": "done", "route": "direct", "final_answer": "51"}

    monkeypatch.setattr(graph, "run_task", fake)
    out = call(server, "run_task", task="17*3?", thread_id="job1")
    assert seen == {"task": "17*3?", "thread_id": "job1"}
    assert out.splitlines()[:2] == ["status: done", "route: direct"]
    assert out.endswith("51")


def test_run_task_backend_failure_is_error_text(
    server: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from metaharness import graph

    def boom(*a: Any, **k: Any) -> dict[str, Any]:
        raise ConnectionError("lead down")

    monkeypatch.setattr(graph, "run_task", boom)
    assert call(server, "run_task", task="x").startswith("ERROR: agent loop failed")
