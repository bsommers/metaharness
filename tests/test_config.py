"""Settings loading: env overrides, caching, explicit construction. No network."""

from __future__ import annotations

from pathlib import Path

import pytest

from metaharness import config


@pytest.fixture
def fresh_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    # monkeypatch restores the original cached value on teardown.
    monkeypatch.setattr(config, "_settings", None)


def test_env_overrides_settings(monkeypatch: pytest.MonkeyPatch, fresh_cache: None) -> None:
    monkeypatch.setenv("MAX_ITERATIONS", "7")
    monkeypatch.setenv("LLM_TIMEOUT_S", "9")

    s = config.get_settings()

    assert s.max_iterations == 7
    assert s.llm_timeout_s == 9


def test_get_settings_is_cached(fresh_cache: None) -> None:
    assert config.get_settings() is config.get_settings()


def test_explicit_paths_are_kept(tmp_path: Path) -> None:
    s = config.Settings(sandbox_root=tmp_path, state_db=tmp_path / "x.db")

    assert isinstance(s.sandbox_root, Path)
    assert s.sandbox_root == tmp_path
    assert s.state_db == tmp_path / "x.db"


def test_default_endpoints_are_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("LEAD_BASE_URL", "WORKER_BASE_URL", "QDRANT_URL"):
        monkeypatch.delenv(var, raising=False)
    s = config.Settings(_env_file=None)  # type: ignore[call-arg]

    assert s.lead_base_url.startswith("http://127.0.0.1")
    assert s.worker_base_url.startswith("http://127.0.0.1")
    assert s.qdrant_url.startswith("http://127.0.0.1")


def test_tilde_paths_expand(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SANDBOX_ROOT", "~/.metaharness/sandbox-test")
    monkeypatch.setenv("STATE_DB", "~/.metaharness/state-test.db")
    s = config.Settings(_env_file=None)  # type: ignore[call-arg]

    assert "~" not in str(s.sandbox_root)
    assert s.sandbox_root == Path.home() / ".metaharness" / "sandbox-test"
    assert s.state_db == Path.home() / ".metaharness" / "state-test.db"


def test_default_paths_are_under_home(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("SANDBOX_ROOT", "STATE_DB"):
        monkeypatch.delenv(var, raising=False)
    s = config.Settings(_env_file=None)  # type: ignore[call-arg]

    home = Path.home().resolve()
    assert s.sandbox_root.expanduser().resolve().is_relative_to(home)
    assert s.state_db.expanduser().resolve().is_relative_to(home)
    assert "/var/lib/" not in str(s.sandbox_root)
