"""Graph nodes: plan (lead) → execute (worker) → inspect (lead).

Each node is a plain function: (AgentState, RunnableConfig) -> dict.
Nodes are intentionally thin so they can be stubbed in tests.
"""
from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from ..agents import (
    lead_agent,
    lead_system_prompt,
    router_agent,
    worker_agent_with_tools,
    worker_system_prompt,
)
from ..config import get_settings
from ..tools import knowledge, shell, files  # noqa: F401  (registered below)
from typing import get_args

from .actions import Action, InspectVerdict
from .state import AgentState

log = logging.getLogger(__name__)


def _tool_specs() -> dict[str, str]:
    """Compact tool descriptions for the JSON fallback prompt."""
    return {
        "run_shell": '{"cmd": str, "timeout_s": int?}',
        "write_file": '{"path": str, "content": str}',
        "read_file": '{"path": str}',
        "list_files": '{"pattern": str?}',
        "search_knowledge": '{"query": str, "k": int?}',
    }


def _action_block() -> str:
    return (
        "\n\nTools are bound to this request. Prefer ONE native tool/function call "
        "(run_shell, write_file, read_file, list_files, search_knowledge). "
        "If you cannot emit tool_calls, respond with EXACTLY ONE JSON object in a "
        "```json block, e.g. {\"tool\": \"run_shell\", \"args\": {\"cmd\": \"python3 sum.py\"}}. "
        "Prefer python3 over python. Fallback tool schemas: "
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
    # Granite with thinking off double-escapes quotes inside strings (\\" for \");
    # only tried after the strict candidates fail.
    candidates += [c.replace('\\\\"', '\\"') for c in candidates if '\\\\"' in c]
    decoder = json.JSONDecoder()
    for c in candidates:
        try:
            # raw_decode tolerates trailing junk after a complete object.
            obj, _ = decoder.raw_decode(c)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(obj, dict) and "tool" in obj:
            return obj
    return None


def _looks_like_action(text: str) -> bool:
    """True when the worker clearly tried to call a tool (JSON or Granite markup)."""
    import re

    return bool(re.search(r'"tool"\s*:|<tool_call>|<function=', text))


def parse_granite_tool_call(text: str) -> dict | None:
    """Parse Granite / vLLM XML-ish tool markup often left in message content
    when the OpenAI-shaped tool_calls array is empty or arguments are raw text.

    Example::

        <tool_call>
        <function=list_files>
        <parameter=pattern>
        *.md
        </parameter>
        </function>
        </tool_call>
    """
    import re

    if not text:
        return None
    m = re.search(
        r"<tool_call>\s*<function=([A-Za-z_][\w]*)>(.*?)</function>\s*</tool_call>",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    if not m:
        # Sometimes only the inner function block is present.
        m = re.search(
            r"<function=([A-Za-z_][\w]*)>(.*?)</function>",
            text,
            re.DOTALL | re.IGNORECASE,
        )
    if not m:
        return None
    name, body = m.group(1), m.group(2)
    args: dict[str, str] = {}
    for pm in re.finditer(
        r"<parameter=([A-Za-z_][\w]*)>\s*(.*?)\s*</parameter>",
        body,
        re.DOTALL | re.IGNORECASE,
    ):
        args[pm.group(1)] = pm.group(2).strip()
    return {"tool": name, "args": args}


def _coerce_tool_args(args: object, raw_fallback: str = "") -> dict:
    """Normalize tool args from LangChain/OpenAI (dict or JSON/XML string)."""
    if isinstance(args, dict):
        return args
    if isinstance(args, str):
        s = args.strip()
        if not s:
            return {}
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                return obj
        except (json.JSONDecodeError, TypeError):
            pass
        granite = parse_granite_tool_call(s) or parse_granite_tool_call(raw_fallback)
        if granite:
            return granite.get("args") or {}
    return {}


def resolve_action(resp) -> dict | None:
    """Prefer OpenAI-shaped tool_calls, then Granite XML, then JSON text."""
    text = resp if isinstance(resp, str) else getattr(resp, "content", "")
    if not isinstance(text, str):
        text = str(text)

    calls = getattr(resp, "tool_calls", None)
    if calls:
        c = calls[0]
        name = c.get("name") if isinstance(c, dict) else getattr(c, "name", None)
        args = c.get("args") if isinstance(c, dict) else getattr(c, "args", None)
        # LangChain may put function.arguments on a nested dict; also accept
        # malformed string args that still embed Granite XML.
        if args is None and isinstance(c, dict):
            args = (c.get("function") or {}).get("arguments")
        if name:
            coerced = _coerce_tool_args(args, raw_fallback=text)
            # If args string was a full Granite blob, prefer its tool name.
            granite = None
            if isinstance(args, str):
                granite = parse_granite_tool_call(args)
            if granite and granite.get("tool"):
                return granite
            return {"tool": name, "args": coerced}

    granite = parse_granite_tool_call(text)
    if granite:
        return granite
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


# -------------------------------------------------------------- route (worker)
_ROUTER_PROMPT = (
    "Classify the task. Reply with ONE word.\n"
    "SIMPLE: answerable directly, or needs at most ONE tool action "
    "(one shell command, one file read/write/list, one knowledge search).\n"
    "COMPLEX: needs several actions, writing and then running code, debugging, "
    "or multi-step reasoning.\n"
    "Examples:\n"
    "Task: What is 12 squared? -> SIMPLE\n"
    "Task: Show disk usage with a shell command. -> SIMPLE\n"
    "Task: Read config.yaml -> SIMPLE\n"
    "Task: Write a script that prints hello, run it, and report the output. -> COMPLEX\n"
    "Task: Create fib.py and run it. -> COMPLEX\n"
    "Task: Fix the failing test in test_app.py -> COMPLEX"
)


def route(state: AgentState) -> dict:
    """Send short SIMPLE tasks straight to the worker; everything else to the lead."""
    s = get_settings()
    task = state.get("task", "")
    if not s.router_enabled or not task.strip() or len(task) > s.router_max_chars:
        return {"route": "full"}
    try:
        resp = router_agent().invoke(
            [SystemMessage(content=_ROUTER_PROMPT), HumanMessage(content=f"Task: {task}")]
        )
    except Exception as exc:  # noqa: BLE001 — classification is optional
        log.warning("route: classifier unavailable (%s); using full path", type(exc).__name__)
        return {"route": "full"}
    words = _message_text(resp).strip().split()
    label = words[0].strip(".:*").upper() if words else ""
    if label != "SIMPLE":
        return {"route": "full"}
    log.info("route: direct (worker only)")
    return {
        "route": "direct",
        "plan": [task],
        "current_step": 0,
        "status": "running",
        "iterations": 0,
        "step_result": "",
        "final_answer": "",
        "feedback": "",
        "history": [],
    }


def route_after_route(state: AgentState) -> str:
    return "execute" if state.get("route") == "direct" else "plan"


def route_after_execute(state: AgentState) -> str:
    return "direct_check" if state.get("route") == "direct" else "inspect"


def _looks_failed(result: str) -> bool:
    import re

    text = result.strip()
    return (
        not text
        or text.startswith("ERROR")
        or "Traceback (most recent call last)" in text
        or re.search(r"\(exit [1-9]\d*, no output\)", text) is not None
    )


def direct_check(state: AgentState) -> dict:
    """Accept the worker's single-step answer, or escalate to the lead's plan."""
    result = state.get("step_result", "")
    if state.get("status") == "degraded" or _looks_failed(result):
        log.info("route: direct attempt failed; escalating to the lead")
        return {"route": "full", "status": "running"}
    return {"status": "done", "final_answer": result, "iterations": 1}


def route_after_direct(state: AgentState) -> str:
    return "end" if state.get("status") == "done" else "plan"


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
            "and use python3 (not python) for any interpreter. "
            "File paths are relative to the sandbox working directory "
            "(e.g. sum.py, never /sum.py or /path/to/sum.py)."
        )),
    ])
    text = _message_text(resp)
    steps = _parse_steps(text) or [
        ln.strip("- •\t ") for ln in text.splitlines() if ln.strip("- •\t ")
    ]
    steps = steps or [text.strip()]
    log.info("plan: %d steps", len(steps))
    return {
        "plan": steps,
        "current_step": 0,
        "status": "running",
        "iterations": 0,
        "step_result": "",
        "final_answer": "",
        "feedback": "",
        "history": [],
    }


def _task_id(config: RunnableConfig) -> str:
    return str((config.get("configurable") or {}).get("thread_id") or "adhoc")


def _message_text(resp: object) -> str:
    """Normalize ChatOpenAI / stub message content to a plain string."""
    content = getattr(resp, "content", resp)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for p in content:
            if isinstance(p, str):
                parts.append(p)
            elif isinstance(p, dict) and "text" in p:
                parts.append(str(p["text"]))
            else:
                parts.append(str(p))
        return "".join(parts)
    return str(content)


# ------------------------------------------------------------- execute (worker)
def execute(state: AgentState, config: RunnableConfig) -> dict:
    step = state["plan"][state["current_step"]]
    task_id = _task_id(config)
    prompt = f"Step: {step}"
    feedback = state.get("feedback", "")
    if feedback:
        prompt += (
            "\n\nYour previous attempt at this step was rejected.\n"
            f"Previous output:\n{state.get('step_result', '')[:2000]}\n"
            f"Reviewer feedback:\n{feedback[:2000]}"
        )
    # Primary path: model-native tool_calls via bind_tools; JSON text is fallback.
    thinking = state.get("route") != "direct" and get_settings().worker_thinking
    try:
        resp = worker_agent_with_tools(thinking=thinking).invoke(
            [
                SystemMessage(content=worker_system_prompt()),
                HumanMessage(content=prompt + _action_block()),
            ]
        )
    except Exception as exc:  # noqa: BLE001 — worker/vLLM down must not crash the graph
        log.exception("execute: worker unavailable")
        return {
            "step_result": f"ERROR: worker unavailable: {type(exc).__name__}: {exc}",
            "status": "degraded",
        }

    text = _message_text(resp)
    raw = resolve_action(resp)
    result = text
    if not raw and _looks_like_action(text):
        result = (
            "ERROR: the tool call could not be parsed (invalid JSON or markup), so nothing "
            "was executed. Emit exactly one valid tool call.\n"
            f"Unparsed output:\n{text[:1500]}"
        )
    elif raw:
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
    history = list(state.get("history") or [])
    done_steps = "\n".join(history) or "(none yet)"
    resp = lead_agent().invoke([
        SystemMessage(content=(
            "You are the Lead Engineer reviewing ONE worker step of a multi-step plan. "
            "Judge only whether THIS step achieved what it says; earlier steps are listed "
            "as already accepted. Reply with ONE word on the first line: "
            "NEXT (this step succeeded and later steps remain), "
            "DONE (this step succeeded and, together with the accepted steps, EVERY task "
            "goal is evidenced, e.g. a script that must run shows its printed result), "
            "RETRY (this step failed or is incomplete; give concrete fix guidance), "
            "or FAILED (unrecoverable). Then a short justification."
        )),
        HumanMessage(content=(
            f"Task: {state.get('task', '')}\n"
            f"Accepted steps so far:\n{done_steps}\n\n"
            f"Current step {last_step + 1}/{n}: {state['plan'][last_step]}\n"
            f"Worker output:\n{result[:8000]}\n"
        )),
    ])
    text = _message_text(resp)
    verdict: InspectVerdict = _parse_verdict(text)  # type: ignore[assignment]
    next_iter = iterations + 1
    accepted = history + [f"{last_step + 1}. {state['plan'][last_step]} -> {result[:500]}"]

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
        return {
            "current_step": last_step + 1,
            "iterations": next_iter,
            "feedback": "",
            "history": accepted,
        }
    if verdict == "NEXT":  # last step, treat as done with caveats
        return {"status": "done", "final_answer": text, "iterations": next_iter}
    if verdict == "RETRY":
        if next_iter >= s.max_iterations:
            return {
                "status": "failed",
                "final_answer": f"iteration budget exhausted\n{text}",
                "iterations": next_iter,
            }
        return {"iterations": next_iter, "feedback": text}  # same step, guidance to worker
    return {"status": "failed", "final_answer": text, "iterations": next_iter}


def route_after_inspect(state: AgentState) -> str:
    status = state.get("status", "running")
    if status in ("done", "failed") or state.get("iterations", 0) >= get_settings().max_iterations:
        return "end"
    return "execute"
