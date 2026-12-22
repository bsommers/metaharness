"""Worker agent: fast non-thinking model on the 7900 XTX (vLLM :8001)."""
from __future__ import annotations

from pathlib import Path

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from ..config import get_settings

_FALLBACK = (
    "You are a fast execution worker. Given an instruction and context, do exactly "
    "one concrete step via a native tool call (or a JSON action fallback). "
    "Prefer tool calls over prose. Never invent results — report exact outputs. "
    "Use python3 (never python) for interpreters."
)


def _repo_root() -> Path:
    # agents/worker.py -> metaharness -> src -> <repo>
    return Path(__file__).resolve().parents[3]


def _system_prompt() -> str:
    p = _repo_root() / "prompts" / "worker-system.md"
    if not p.exists():
        p = Path("prompts/worker-system.md")
    return p.read_text() if p.exists() else _FALLBACK


def worker_system_prompt() -> str:
    return _system_prompt()


def worker_agent(*, temperature: float = 0.0, thinking: bool = True) -> ChatOpenAI:
    """``thinking=False`` skips Granite's reasoning preamble (~1800 tokens, ~20 s)."""
    s = get_settings()
    return ChatOpenAI(
        model=s.worker_model,
        base_url=s.worker_base_url,
        api_key=SecretStr(s.openai_api_key),
        temperature=temperature,
        max_completion_tokens=2048,  # workers emit short tool calls / results
        timeout=s.llm_timeout_s,
        max_retries=s.llm_retries,
        extra_body=None if thinking else {"chat_template_kwargs": {"enable_thinking": False}},
    )


def router_agent() -> ChatOpenAI:
    """Worker model as a one-word SIMPLE/COMPLEX task classifier."""
    s = get_settings()
    return ChatOpenAI(
        model=s.worker_model,
        base_url=s.worker_base_url,
        api_key=SecretStr(s.openai_api_key),
        temperature=0.0,
        max_completion_tokens=4,
        timeout=min(s.llm_timeout_s, 15),
        max_retries=0,  # a slow or failed classification just takes the full path
        # Granite otherwise starts with reasoning prose and never reaches the label.
        # vLLM structured `choice` is not applied behind --reasoning-parser granite.
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )


def worker_tools() -> list[dict]:
    """OpenAI-style tool schemas derived from the Pydantic action models."""
    from ..graph.actions import ARG_MODELS

    return [
        {
            "type": "function",
            "function": {
                "name": t.value,
                "description": f"Run {t.value}",
                "parameters": m.model_json_schema(),
            },
        }
        for t, m in ARG_MODELS.items()
    ]


def worker_agent_with_tools(**kw):
    """Primary worker runnable: ChatOpenAI bound to sandboxed tool schemas."""
    return worker_agent(**kw).bind_tools(worker_tools())
