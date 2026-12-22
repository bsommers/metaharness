"""Central configuration (env-driven, pydantic-settings)."""
from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # vLLM / OpenAI-compatible endpoints (local servers ignore the key)
    lead_base_url: str = "http://127.0.0.1:8000/v1"
    lead_model: str = "lead"
    worker_base_url: str = "http://127.0.0.1:8001/v1"
    worker_model: str = "worker"
    openai_api_key: str = "local"

    # Knowledge base
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_collection: str = "metaharness_kb"
    embed_model: str = "BAAI/bge-m3"

    # Runtime — defaults live under ~/.metaharness (no root, no host-specific paths)
    sandbox_root: Path = Path.home() / ".metaharness" / "sandbox"
    max_iterations: int = 5
    # Router: the worker classifies short tasks; SIMPLE ones skip the lead entirely.
    router_enabled: bool = True
    router_max_chars: int = 200
    # Granite reasoning on full-path execute steps (direct route always runs without it).
    worker_thinking: bool = True
    llm_timeout_s: int = 120
    llm_retries: int = 3
    network_in_sandbox: bool = False
    log_level: str = "INFO"
    state_db: Path = Path.home() / ".metaharness" / "state.db"

    @field_validator("sandbox_root", "state_db", mode="before")
    @classmethod
    def _expand_path(cls, v: object) -> object:
        if isinstance(v, str):
            return Path(v).expanduser()
        if isinstance(v, Path):
            return v.expanduser()
        return v


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
