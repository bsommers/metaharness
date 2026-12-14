"""Graph nodes: plan (lead) → execute (worker) → inspect (lead).

Each node is a plain function: (AgentState, RunnableConfig) -> dict.
Nodes are intentionally thin so they can be stubbed in tests.
"""
from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from ..agents import lead_agent, lead_system_prompt, worker_agent
from ..config import get_settings
from ..tools import knowledge, shell, files  # noqa: F401  (registered below)
from typing import get_args

from .actions import Action, InspectVerdict
from .state import AgentState

log = logging.getLogger(__name__)


def _tool_specs() -> dict[str, str]:
    """Compact tool descriptions embedded in prompts (no structured tool API
    required for Phase 3; agents emit JSON action blocks)."""
    return {
        "run_shell": '{"cmd": str, "timeout_s": int?}',
        "write_file": '{"path": str, "content": str}',
        "read_file": '{"path": str}',
        "list_files": '{"pattern": str?}',
        "search_knowledge": '{"query": str, "k": int?}',
    }


def _action_block() -> str:
    return (
        "\n\nRespond with EXACTLY ONE action as a JSON object in a ```json block, "
        "e.g. {\"tool\": \"run_shell\", \"args\": {\"cmd\": \"python3 sum.py\"}}. "
        "Prefer python3 over python. Available tools: "
        + json.dumps(_tool_specs(), indent=0)
    )


def parse_action(text: str) -> dict | None:
    """Extract an action dict with a 'tool' key from a ```json fence, or from
    raw text that is entirely a JSON object."""
    import re

    candidates = []
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        candidates.append(m.group(1))
    candidates.append(text.strip())
    for c in candidates:
        try:
            obj = json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict) and "tool" in obj:
            return obj
    return None


def resolve_action(resp) -> dict | None:
    """Prefer native AIMessage.tool_calls; fall back to parsing text."""
    calls = getattr(resp, "tool_calls", None)
    if calls:
        c = calls[0]
        name = c.get("name") if isinstance(c, dict) else getattr(c, "name", None)
        args = c.get("args") if isinstance(c, dict) else getattr(c, "args", None)
        if name:
            return {"tool": name, "args": args or {}}
    text = resp if isinstance(resp, str) else getattr(resp, "content", "")
    if not isinstance(text, str):
        text = str(text)
    return parse_action(text)


def _parse_steps(text: str) -> list[str] | None:
    import re

    m = re.search(r"```json\s*(.*?)\s*```", text, re.DOTALL)
    for c in ([m.group(1)] if m else []) + [text.strip()]:
        try:
            obj = json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict):
            obj = obj.get("steps")
        if isinstance(obj, list) and obj and all(isinstance(x, str) for x in obj):
            return [x.strip() for x in obj if x.strip()] or None

    # Numbered markdown sections → one step per section (not every line).
    sections = re.split(r"(?m)(?=^\s*\d+[.)]\s+)", text.strip())
    steps = []
    for sec in sections:
        sec = sec.strip()
        if not sec or not re.match(r"^\d+[.)]\s+", sec):
            continue
        # Drop fenced code noise; keep the imperative gist.
        body = re.sub(r"```.*?```", " ", sec, flags=re.DOTALL)
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            steps.append(body[:500])
    return steps or None


def _parse_verdict(text: str) -> str:
    import re

    lines = text.strip().splitlines()
    if not lines:
        return "FAILED"
    words = re.findall(r"[A-Za-z]+", lines[0])
    w = words[0].upper() if words else ""
    return w if w in get_args(InspectVerdict) else "FAILED"


# ---------------------------------------------------------------- plan (lead)
def plan(state: AgentState) -> dict:
    task = state.get("task", "")
    resp = lead_agent().invoke([
        SystemMessage(content=lead_system_prompt()),
        HumanMessage(content=(
            f"Task: {task}\n\n"
            "Produce an ordered plan of 1-5 concrete executable steps. "
            'Prefer a JSON object: {"steps": ["...", "..."]}. '
            "Each step must name the tool action (write_file / run_shell / …) "
            "and use python3 (not python) for any interpreter."
        )),
    ])
    text = resp.content if hasattr(resp, "content") else str(resp)
    steps = _parse_steps(text) or [ln.strip("- •\t ") for ln in text.splitlines() if ln.strip("- •\t ")]
    steps = steps or [text.strip()]
    log.info("plan: %d steps", len(steps))
    return {
        "plan": steps,
        "current_step": 0,
        "status": "running",
        "iterations": 0,
        "step_result": "",
        "final_answer": "",
    }


def _task_id(config: RunnableConfig) -> str:
    return str((config.get("configurable") or {}).get("thread_id") or "adhoc")


# ------------------------------------------------------------- execute (worker)
def execute(state: AgentState, config: RunnableConfig) -> dict:
    step = state["plan"][state["current_step"]]
    task_id = _task_id(config)
    resp = worker_agent().invoke([
        SystemMessage(content=(
            "You are a fast execution worker. Do exactly the step given. "
            "Use python3 (never python) for interpreters."
        )),
        HumanMessage(content=f"Step: {step}{_action_block()}"),
    ])
    text = resp.content if hasattr(resp, "content") else str(resp)
    raw = resolve_action(resp)
    result = text
    if raw:
        try:
            act = Action(**raw)
            args = act.validated_args()
            tool = act.tool.value
            if tool == "run_shell":
                from ..tools.sandbox import run_shell_sandboxed
                result = run_shell_sandboxed(
                    args["cmd"], args.get("timeout_s", 60), task_id=task_id
                )
            elif tool == "write_file":
                result = files.write_file(**args, task_id=task_id)
            elif tool == "read_file":
                result = files.read_file(**args, task_id=task_id)
            elif tool == "list_files":
                result = files.list_files(**args, task_id=task_id)
            elif tool == "search_knowledge":
                result = knowledge.search(**args)
        except Exception as exc:  # noqa: BLE001 — report to lead, don't crash graph
            log.exception("execute: tool failed")
            result = f"ERROR: {exc}"
    return {"step_result": result}


# ------------------------------------------------------------- inspect (lead)
def inspect(state: AgentState) -> dict:
    s = get_settings()
    iterations = state.get("iterations", 0)
    last_step, n = state["current_step"], len(state["plan"])
    result = state.get("step_result", "")
    resp = lead_agent().invoke([
        SystemMessage(content=(
            "You are the Lead Engineer reviewing a worker step. Decide verdict. "
            "Reply with ONE word on the first line: DONE (all goals reached), "
            "RETRY (same step again, include fix guidance), "
            "NEXT (advance step), or FAILED (unrecoverable). "
            "Then a short justification. "
            "DONE only if EVERY task goal is evidenced in worker output "
            "(e.g. a script that must run must show the printed result, not just a write)."
        )),
        HumanMessage(content=(
            f"Task: {state.get('task', '')}\n"
            f"Step {last_step + 1}/{n}: {state['plan'][last_step]}\n"
            f"Worker output:\n{result[:8000]}\n"
        )),
    ])
    text = resp.content if hasattr(resp, "content") else str(resp)
    verdict: InspectVerdict = _parse_verdict(text)  # type: ignore[assignment]
    next_iter = iterations + 1

    if iterations >= s.max_iterations:
        return {"status": "failed", "final_answer": f"iteration budget exhausted\n{text}"}
    if verdict == "DONE":
        return {"status": "done", "final_answer": text, "iterations": next_iter}
    if verdict == "NEXT" and last_step + 1 < n:
        if next_iter >= s.max_iterations:
            return {
                "status": "failed",
                "final_answer": f"iteration budget exhausted\n{text}",
                "iterations": next_iter,
            }
        return {"current_step": last_step + 1, "iterations": next_iter}
    if verdict == "NEXT":  # last step, treat as done with caveats
        return {"status": "done", "final_answer": text, "iterations": next_iter}
    if verdict == "RETRY":
        if next_iter >= s.max_iterations:
            return {
                "status": "failed",
                "final_answer": f"iteration budget exhausted\n{text}",
                "iterations": next_iter,
            }
        return {"iterations": next_iter}  # same step, feedback in context
    return {"status": "failed", "final_answer": text, "iterations": next_iter}


def route_after_inspect(state: AgentState) -> str:
    status = state.get("status", "running")
    if status in ("done", "failed") or state.get("iterations", 0) >= get_settings().max_iterations:
        return "end"
    return "execute"
