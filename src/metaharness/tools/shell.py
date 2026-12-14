"""Plain shell execution (non-sandboxed). Exposed deliberately NOT to agents —
use tools.sandbox.run_shell_sandboxed instead."""
from __future__ import annotations

import subprocess


def run(cmd: str, timeout_s: int = 60, cwd: str | None = None) -> str:
    p = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True,
                       timeout=timeout_s, cwd=cwd)
    return (p.stdout or "") + (("\n[stderr]\n" + p.stderr) if p.stderr else "")
