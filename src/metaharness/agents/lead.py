"""Lead Engineer agent: big thinking model on the R9700 (vLLM :8000)."""
from __future__ import annotations

from pathlib import Path

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from ..config import get_settings

_FALLBACK = (
    "You are the Lead Engineer. Plan, write code, and review worker output. "
    "Delegate execution to the worker agent via tools."
)


def _repo_root() -> Path:
    # agents/lead.py -> metaharness -> src -> <repo>
    return Path(__file__).resolve().parents[3]


def _system_prompt() -> str:
    p = _repo_root() / "prompts" / "lead-system.md"
    if not p.exists():
        p = Path("prompts/lead-system.md")
    return p.read_text() if p.exists() else _FALLBACK


def lead_agent(*, temperature: float = 0.2, max_tokens: int | None = 8192) -> ChatOpenAI:
    s = get_settings()
    return ChatOpenAI(
        model=s.lead_model,
        base_url=s.lead_base_url,
        api_key=SecretStr(s.openai_api_key),
        temperature=temperature,
        max_completion_tokens=max_tokens,
        timeout=s.llm_timeout_s,
        max_retries=s.llm_retries,
    )


def lead_system_prompt() -> str:
    return _system_prompt()
