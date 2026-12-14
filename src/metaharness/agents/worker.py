"""Worker agent: fast non-thinking model on the 7900 XTX (vLLM :8001)."""
from __future__ import annotations

from langchain_openai import ChatOpenAI
from ..config import get_settings

SYSTEM_PROMPT = (
    "You are a fast execution worker. Given an instruction and context, do exactly "
    "one concrete step: run a command, read or write a file, or extract data. "
    "Prefer tool calls over prose. Never invent results — report exact outputs."
)


def worker_agent(*, temperature: float = 0.0) -> ChatOpenAI:
    s = get_settings()
    return ChatOpenAI(
        model=s.worker_model,
        base_url=s.worker_base_url,
        api_key=s.openai_api_key,
        temperature=temperature,
        max_tokens=2048,  # workers emit short tool calls / results
        timeout=s.llm_timeout_s,
        max_retries=s.llm_retries,
        # Non-thinking mode is model-specific; set when the model supports it
        # (Phase 1 spike fills this in, e.g. chat_template_kwargs).
        # extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )


def worker_tools() -> list[dict]:
    """OpenAI-style tool schemas derived from the Pydantic action models."""
    from ..graph.actions import ARG_MODELS

    return [
        {"type": "function", "function": {
            "name": t.value, "description": f"Run {t.value}",
            "parameters": m.model_json_schema()}}
        for t, m in ARG_MODELS.items()
    ]


def worker_agent_with_tools(**kw):
    """Tool-bound worker runnable (optional; nodes work without tool_calls)."""
    return worker_agent(**kw).bind_tools(worker_tools())
