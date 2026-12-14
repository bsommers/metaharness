"""Sandbox and file-tool tests."""
from __future__ import annotations

import pytest

from metaharness.tools import files, sandbox


def test_sandbox_roundtrip(tmp_path, monkeypatch):
    from metaharness.config import Settings
    monkeypatch.setenv("SANDBOX_ROOT", str(tmp_path))
    import metaharness.config as cfg

    cfg._settings = Settings(sandbox_root=tmp_path)

    out = sandbox.run_shell_sandboxed("echo hello-metaharness", task_id="t1")
    assert "hello-metaharness" in out
    assert "DEGRADED" not in out  # bwrap isolation must be active on this host

    assert "wrote" in files.write_file("hello.txt", "abc123")
    assert files.read_file("hello.txt") == "abc123"
    assert "hello.txt" in files.list_files()


def test_path_escape_blocked(tmp_path, monkeypatch):
    from metaharness.config import Settings
    cfg = __import__("metaharness.config", fromlist=["config"])
    monkeypatch.setenv("SANDBOX_ROOT", str(tmp_path / "sb"))
    cfg._settings = Settings(sandbox_root=tmp_path / "sb")
    (tmp_path / "sb").mkdir(parents=True, exist_ok=True)
    (tmp_path / "secret.txt").write_text("top secret")

    with pytest.raises(PermissionError):
        files.read_file("../secret.txt")
