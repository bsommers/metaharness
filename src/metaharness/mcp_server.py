"""MCP server (stdio) exposing the sandboxed tools and the agent loop (EXT-03).

Run with ``metaharness mcp``. Requires the ``mcp`` extra: ``pip install -e '.[mcp]'``.
Every tool works inside SANDBOX_ROOT/<task_id>/; ``task_id`` must be a single
path segment (letters, digits, '.', '_', '-').
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .tools import files, knowledge
from .tools.sandbox import run_shell_sandboxed

DEFAULT_TASK = "mcp"

INSTRUCTIONS = (
    "Local metaharness tools. Files and shell commands are confined to a per-task "
    "sandbox directory (no network by default). Use run_task to hand a whole coding "
    "task to the local lead/worker agent loop."
)


def _guard(fn: Any, *args: Any, **kwargs: Any) -> str:
    """Return tool errors as text so clients see them instead of a protocol error."""
    try:
        return str(fn(*args, **kwargs))
    except (PermissionError, ValueError, OSError) as exc:
        return f"ERROR: {exc}"


def build_server() -> MCPServer:
    server: MCPServer = MCPServer(name="metaharness", instructions=INSTRUCTIONS)

    @server.tool(description="Run a bash command in the task sandbox. Returns stdout+stderr.")
    def run_shell(cmd: str, timeout_s: int = 60, task_id: str = DEFAULT_TASK) -> str:
        timeout_s = max(1, min(timeout_s, 600))
        return _guard(run_shell_sandboxed, cmd, timeout_s, task_id=task_id)

    @server.tool(description="Write a text file (path relative to the task sandbox).")
    def write_file(path: str, content: str, task_id: str = DEFAULT_TASK) -> str:
        return _guard(files.write_file, path, content, task_id=task_id)

    @server.tool(description="Read a text file (path relative to the task sandbox).")
    def read_file(path: str, task_id: str = DEFAULT_TASK) -> str:
        return _guard(files.read_file, path, task_id=task_id)

    @server.tool(description="List files in the task sandbox, optionally filtered by a glob.")
    def list_files(pattern: str | None = None, task_id: str = DEFAULT_TASK) -> str:
        return _guard(files.list_files, pattern, task_id=task_id)

    @server.tool(description="Semantic search over the local knowledge base (Qdrant).")
    def search_knowledge(query: str, k: int = 5) -> str:
        try:
            return knowledge.search(query, max(1, min(k, 20)))
        except Exception as exc:  # noqa: BLE001 — Qdrant down must not kill the server
            return f"ERROR: knowledge base unavailable: {type(exc).__name__}: {exc}"

    @server.tool(
        description=(
            "Run a coding task through the local agent loop (router, lead plan, worker "
            "execute, lead inspect). Returns status, route and final answer. Can take minutes."
        )
    )
    async def run_task(task: str, thread_id: str = DEFAULT_TASK) -> str:
        import anyio

        from .graph import run_task as _run_task
        from .tools.sandbox import task_sandbox_dir

        err = _guard(task_sandbox_dir, thread_id)
        if err.startswith("ERROR"):
            return err
        try:
            state = await anyio.to_thread.run_sync(lambda: _run_task(task, thread_id=thread_id))
        except Exception as exc:  # noqa: BLE001 — endpoints down → report, keep serving
            return f"ERROR: agent loop failed: {type(exc).__name__}: {exc}"
        return (
            f"status: {state.get('status')}\n"
            f"route: {state.get('route', 'full')}\n"
            f"sandbox task_id: {thread_id}\n\n"
            f"{state.get('final_answer', '(no answer)')}"
        )

    return server


def main() -> None:
    build_server().run("stdio")
