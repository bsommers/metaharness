"""File tools restricted to the sandbox root."""
from __future__ import annotations

from pathlib import Path

from ..config import get_settings
from .sandbox import task_sandbox_dir


def _resolve(path: str, task_id: str = "adhoc") -> Path:
    root = task_sandbox_dir(task_id)
    p = (root / path).resolve()
    if root.resolve() not in p.parents and p != root.resolve():
        raise PermissionError(
            f"path escapes sandbox: {path} (use a relative path such as "
            f"'{Path(path).name or 'file.txt'}')"
        )
    return p


def write_file(path: str, content: str, task_id: str = "adhoc") -> str:
    p = _resolve(path, task_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return f"wrote {len(content)} bytes to {path}"


def read_file(path: str, task_id: str = "adhoc") -> str:
    p = _resolve(path, task_id)
    if not p.is_file():
        return f"ERROR: no such file: {path}"
    return p.read_text()[:200_000]


def list_files(pattern: str | None = None, task_id: str = "adhoc") -> str:
    root = task_sandbox_dir(task_id)
    if pattern and (Path(pattern).is_absolute() or ".." in Path(pattern).parts):
        raise PermissionError(f"pattern escapes sandbox: {pattern}")
    files = sorted(root.rglob(pattern or "*"))
    return "\n".join(str(f.relative_to(root)) for f in files if f.is_file()) or "(empty sandbox)"
