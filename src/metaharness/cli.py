"""metaharness CLI."""
from __future__ import annotations

import json
import socket
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel

from .config import get_settings

app = typer.Typer(help="Local multi-agent LLM harness (dual vLLM + LangGraph).")
console = Console()


@app.command()
def run(
    task: str = typer.Argument(..., help="Task description for the lead agent."),
    budget: int = typer.Option(5, help="Max execute/inspect iterations."),
    verbose: bool = typer.Option(False, help="Stream graph state."),
    thread: str = typer.Option(None, "--thread", help="Thread id for resume/checkpoint."),
    router: bool | None = typer.Option(
        None, "--router/--no-router", help="Let the worker answer simple tasks directly."
    ),
):
    """Run a task through the plan → execute → inspect loop (fully local)."""
    import os
    os.environ["MAX_ITERATIONS"] = str(budget)
    if router is not None:
        os.environ["ROUTER_ENABLED"] = "1" if router else "0"

    from .graph import run_task

    console.print(Panel(task, title="task"))
    try:
        state = run_task(task, thread_id=thread, verbose=verbose)
    except Exception as exc:  # degraded mode: endpoints likely down
        typer.secho(f"FAILED: {exc}", fg="red")
        typer.secho("hint: `metaharness status` — are both vLLM servers up?", fg="yellow")
        raise typer.Exit(1)
    title = f"result · {state.get('status')} · {state.get('route', 'full')}"
    console.print(Panel(state.get("final_answer", "(no answer)"), title=title))
    if state.get("artifacts"):
        console.print(json.dumps(state["artifacts"], indent=2))


@app.command()
def mcp() -> None:
    """Serve the sandbox tools and agent loop over MCP (stdio)."""
    try:
        from .mcp_server import main
    except ImportError:
        typer.secho("MCP support needs the extra: pip install -e '.[mcp]'", fg="red", err=True)
        raise typer.Exit(2)
    main()


@app.command()
def models() -> None:
    """Health-check both vLLM endpoints."""
    import httpx

    s = get_settings()
    failures = 0
    for name, url in [("lead", s.lead_base_url), ("worker", s.worker_base_url)]:
        try:
            r = httpx.get(f"{url}/models", timeout=5)
            data = r.json()
            ids = [m.get("id") for m in data.get("data", [])]
            console.print(f"[green]✓[/green] {name:6} {url} -> {ids}")
        except Exception as exc:
            failures += 1
            console.print(f"[red]✗[/red] {name:6} {url} -> {type(exc).__name__}")
    if failures:
        raise typer.Exit(1)


@app.command()
def status() -> None:
    """GPU / endpoint / RAM-tier overview."""
    import subprocess

    console.rule("GPU")
    try:
        console.print(subprocess.run(["rocm-smi", "--showproductname", "--showmeminfo", "vram"],
                                    capture_output=True, text=True, timeout=20).stdout)
        pids = subprocess.run(["rocm-smi", "--showpids"], capture_output=True, text=True, timeout=20).stdout
        busy = [l for l in pids.splitlines() if l.split() and l.split()[0].isdigit()]
        console.print(", ".join(busy) if busy else "[green]no VRAM consumers[/green]")
    except Exception as exc:
        console.print(f"[red]rocm-smi unavailable: {exc}[/red]")

    console.rule("Endpoints")
    try:
        models()
    except typer.Exit:
        pass

    console.rule("RAM tier")
    s = get_settings()
    import httpx

    try:
        r = httpx.get(f"{s.qdrant_url}/collections", timeout=3)
        console.print(f"[green]✓[/green] qdrant {s.qdrant_url} -> {r.json().get('result', {}).get('collections', 'n/a')}")
    except Exception:
        console.print(f"[red]✗[/red] qdrant {s.qdrant_url} down")


@app.command()
def index(path: str = typer.Argument(..., help="Directory to index into the KB.")):
    """Add a directory to the knowledge base (CPU embeddings)."""
    from .kb import index_path

    n = index_path(Path(path))
    console.print(f"indexed {n} chunks from {path}")


if __name__ == "__main__":
    app()
