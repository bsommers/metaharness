"""Sandbox: per-task working dir + (best-effort) bubblewrap isolation.

Goal: commands run only inside SANDBOX_ROOT/<task_id>/, no network by default.
bwrap is used when available and privileged enough; otherwise we fall back to
plain bash in the task dir and flag the output as degraded (Phase 4 hardens
this: detect unprivileged user namespaces, fall back to a container).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from ..config import get_settings


_TASK_ID_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}")


def task_sandbox_dir(task_id: str = "adhoc") -> Path:
    # task_id arrives from CLI --thread and MCP clients; it must stay one path segment.
    if not _TASK_ID_RE.fullmatch(task_id):
        raise ValueError(f"invalid task id {task_id!r}: use letters, digits, '.', '_', '-'")
    root = Path(get_settings().sandbox_root) / task_id
    root.mkdir(parents=True, exist_ok=True)
    (root / "home").mkdir(exist_ok=True)
    return root


MOUNT_TARGET = "/mnt"  # bwrap mounts the per-task workdir over an EXISTING host path


def run_shell_sandboxed(cmd: str, timeout_s: int = 60, task_id: str = "adhoc") -> str:
    """Run `cmd` via bash inside the per-task sandbox. Returns combined stdout+stderr.

    Verified recipe (bwrap 0.11.1, merged-usr Ubuntu): root is ro-bind, /dev via
    --dev, workdir mounted over /mnt, no network. Degrades to plain bash (flagged)
    if bwrap is absent or unprivileged.
    """
    cwd = task_sandbox_dir(task_id)
    settings = get_settings()
    env = {
        **os.environ,
        "HOME": str(cwd),
        "XDG_CACHE_HOME": str(cwd / ".cache"),
        "PATH": _sandbox_path(),
    }

    if shutil.which("bwrap") and not settings.network_in_sandbox and Path(MOUNT_TARGET).is_dir():
        out, rc = _run(_bwrap_argv(cmd, cwd, env), timeout_s=timeout_s, env=env)
        if "not permitted" not in out.lower() and "unshare" not in out.lower() and rc != 126:
            return out
    out, rc = _run(["/usr/bin/bash", "-c", cmd], cwd=cwd, timeout_s=timeout_s, env=env)
    return out + "\n[sandbox: DEGRADED — plain bash, bwrap unavailable/unprivileged]"


def _sandbox_path() -> str:
    """Keep a lean PATH but retain whatever provides python3/python on this host."""
    base = ["/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin"]
    extras: list[str] = []
    for name in ("python3", "python"):
        found = shutil.which(name)
        if found:
            extras.append(str(Path(found).resolve().parent))
    # de-dupe, extras first so host interpreters win over missing /usr/bin/python
    seen: set[str] = set()
    ordered: list[str] = []
    for p in extras + base:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return ":".join(ordered)


def _bwrap_argv(cmd: str, cwd: Path, env: dict) -> list[str]:
    # Verified recipe (bwrap 0.11.1, merged-usr Ubuntu):
    #   - base: --ro-bind / /  (individual-dir binds hit an interpreter-ENOENT bug)
    #   - --dev /dev           (so /dev/null & /dev/zero are usable, unshared)
    #   - workdir over an EXISTING target path (/mnt); bwrap cannot mkdir fresh
    #     mountpoints on the read-only ro-bind root
    argv = [
        "bwrap",
        "--unshare-net", "--unshare-pid", "--unshare-uts", "--unshare-ipc",
        "--die-with-parent",
        "--ro-bind", "/", "/",
        "--dev", "/dev",
        "--bind", str(cwd), MOUNT_TARGET,
        "--tmpfs", "/tmp",
        "--tmpfs", "/var/tmp",
        "--proc", "/proc",
        "--chdir", MOUNT_TARGET,
    ]
    for k, v in env.items():
        if k in ("PATH", "HOME", "XDG_CACHE_HOME", "LANG", "LC_ALL"):
            argv.extend(["--setenv", k, str(v)])
    argv.extend(["--", "/usr/bin/bash", "-c", cmd])
    return argv


def _run(argv: list[str], *, timeout_s: int, cwd: Path | None = None, env: dict | None = None) -> tuple[str, int]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s, cwd=cwd, env=env)
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {timeout_s}s", 124
    out = (p.stdout or "") + (("\n[stderr]\n" + p.stderr) if p.stderr else "")
    return (out.strip() or f"(exit {p.returncode}, no output)"), p.returncode
