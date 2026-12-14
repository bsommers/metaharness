#!/usr/bin/env python3
"""Deterministic SVG (+ optional PNG) docs graphics for metaharness.

Usage (from repo root):
  python3 scripts/render-graphics.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
EXAMPLES = OUT / "examples"

FONT_UI = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
FONT_MONO = "ui-monospace, 'Cascadia Code', 'Fira Code', Menlo, Consolas, monospace"

DEFS = """
  <defs>
    <linearGradient id="bg-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#04070f"/>
      <stop offset="50%" stop-color="#081022"/>
      <stop offset="100%" stop-color="#040814"/>
    </linearGradient>
    <radialGradient id="core-glow" cx="50%" cy="40%" r="55%">
      <stop offset="0%" stop-color="#00e5ff" stop-opacity="0.14"/>
      <stop offset="70%" stop-color="#0284c7" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="#050811" stop-opacity="0"/>
    </radialGradient>
    <pattern id="minor-grid" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#38bdf8" stroke-width="0.5" stroke-opacity="0.08"/>
    </pattern>
    <pattern id="major-grid" width="96" height="96" patternUnits="userSpaceOnUse">
      <rect width="96" height="96" fill="url(#minor-grid)"/>
      <path d="M 96 0 L 0 0 0 96" fill="none" stroke="#00e5ff" stroke-width="0.9" stroke-opacity="0.16"/>
      <circle cx="0" cy="0" r="1.4" fill="#00e5ff" fill-opacity="0.32"/>
    </pattern>
    <filter id="neon-glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>
"""


def hud(x: int, y: int, w: int, h: int, size: int = 10, color: str = "#00e5ff") -> str:
    return "\n".join(
        [
            f'<path d="M {x} {y + size} L {x} {y} L {x + size} {y}" fill="none" stroke="{color}" stroke-width="2"/>',
            f'<path d="M {x + w - size} {y} L {x + w} {y} L {x + w} {y + size}" fill="none" stroke="{color}" stroke-width="2"/>',
            f'<path d="M {x} {y + h - size} L {x} {y + h} L {x + size} {y + h}" fill="none" stroke="{color}" stroke-width="2"/>',
            f'<path d="M {x + w - size} {y + h} L {x + w} {y + h} L {x + w} {y + h - size}" fill="none" stroke="{color}" stroke-width="2"/>',
        ]
    )


def panel(x: int, y: int, w: int, h: int, title: str, lines: list[str], accent: str = "#00e5ff") -> str:
    body = "\n".join(
        f'<text x="{x + 16}" y="{y + 54 + i * 20}" fill="#94a3b8" font-family="{FONT_MONO}" font-size="13">{line}</text>'
        for i, line in enumerate(lines)
    )
    return f"""
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#0b1428" fill-opacity="0.92" stroke="{accent}" stroke-width="1.5"/>
  {hud(x, y, w, h, color=accent)}
  <text x="{x + 16}" y="{y + 28}" fill="#f0f6fc" font-family="{FONT_UI}" font-size="16" font-weight="600">{title}</text>
  {body}
"""


def canvas(w: int, h: int, body: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" height="auto">
{DEFS}
  <rect width="{w}" height="{h}" fill="url(#bg-grad)"/>
  <rect width="{w}" height="{h}" fill="url(#major-grid)"/>
  <rect width="{w}" height="{h}" fill="url(#core-glow)"/>
{body}
</svg>
"""


def write_svg(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")


def svg_to_png(svg_path: Path, png_path: Path, width: int = 1600) -> bool:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    converters = []
    if shutil.which("inkscape"):
        converters.append(
            [
                "inkscape",
                str(svg_path),
                "--export-type=png",
                f"--export-filename={png_path}",
                f"--export-width={width}",
            ]
        )
    if shutil.which("rsvg-convert"):
        converters.append(["rsvg-convert", "-w", str(width), "-o", str(png_path), str(svg_path)])
    if shutil.which("magick"):
        converters.append(
            ["magick", "-background", "none", str(svg_path), "-resize", f"{width}x", str(png_path)]
        )
    for cmd in converters:
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"wrote {png_path.relative_to(ROOT)}")
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
    print(f"warn: no PNG converter succeeded for {svg_path.name}", file=sys.stderr)
    return False


def logo_banner() -> None:
    body = f"""
  <text x="60" y="130" fill="#00e5ff" font-family="{FONT_MONO}" font-size="64" font-weight="700" filter="url(#neon-glow)">metaharness</text>
  <text x="64" y="178" fill="#94a3b8" font-family="{FONT_UI}" font-size="22">Local dual-GPU multi-agent harness · LangGraph · sandboxed tools · Qdrant</text>
  <g transform="translate(60,220)">
    <rect width="180" height="36" rx="4" fill="#0b1428" stroke="#00ff9d" stroke-width="1.2"/>
    <text x="14" y="24" fill="#00ff9d" font-family="{FONT_MONO}" font-size="14">offline · 42 tests</text>
    <rect x="200" y="0" width="210" height="36" rx="4" fill="#0b1428" stroke="#38bdf8" stroke-width="1.2"/>
    <text x="214" y="24" fill="#38bdf8" font-family="{FONT_MONO}" font-size="14">Mode B · worker :8001</text>
    <rect x="430" y="0" width="220" height="36" rx="4" fill="#0b1428" stroke="#ffb800" stroke-width="1.2"/>
    <text x="444" y="24" fill="#ffb800" font-family="{FONT_MONO}" font-size="14">no cloud model APIs</text>
  </g>
"""
    path = OUT / "logo.svg"
    write_svg(path, canvas(1200, 320, body))
    svg_to_png(path, OUT / "logo.png", width=1200)


def architecture_overview() -> None:
    body = f"""
  <text x="48" y="48" fill="#f0f6fc" font-family="{FONT_UI}" font-size="28" font-weight="700">System architecture</text>
  <text x="48" y="78" fill="#94a3b8" font-family="{FONT_UI}" font-size="14">plan → execute → inspect loop · local endpoints only</text>

  {panel(40, 110, 240, 150, "CLI / Typer", ["metaharness run", "metaharness models", "metaharness index", "metaharness status"], "#38bdf8")}
  {panel(320, 110, 280, 150, "LangGraph", ["plan (lead)", "execute (worker)", "inspect (lead)", "SQLite checkpointer"], "#00e5ff")}
  {panel(640, 110, 260, 150, "Tools / sandbox", ["run_shell · bwrap", "write/read/list files", "search_knowledge", "NETWORK_IN_SANDBOX=0"], "#00ff9d")}
  {panel(940, 110, 220, 150, "KB tier", ["Qdrant :6333", "BAAI/bge-m3", "CPU embed", "file caps"], "#ffb800")}

  <path d="M 280 185 L 320 185" stroke="#00e5ff" stroke-width="2" marker-end="url(#arrow)"/>
  <path d="M 600 185 L 640 185" stroke="#00e5ff" stroke-width="2"/>
  <path d="M 900 185 L 940 185" stroke="#00e5ff" stroke-width="2"/>

  {panel(120, 310, 420, 150, "Lead thinker", ["Mode A: vLLM :8000 (GPU 1)", "Mode B: Ollama :11434", "long context · review verdicts", "DONE / NEXT / RETRY / FAILED"], "#38bdf8")}
  {panel(620, 310, 420, 150, "Fast worker", ["vLLM :8001 (GPU 0)", "ibm-granite/granite-4.2-3b", "tool_calls or JSON actions", "sandboxed cwd per thread"], "#00e5ff")}

  <text x="48" y="510" fill="#94a3b8" font-family="{FONT_MONO}" font-size="13">No cross-GPU tensor parallel · endpoints are loopback · secrets stay in .env (gitignored)</text>
"""
    # simple arrow marker via triangle path instead of marker defs for portability
    path = EXAMPLES / "architecture-overview.svg"
    write_svg(path, canvas(1200, 540, body))
    svg_to_png(path, EXAMPLES / "architecture-overview.png", width=1600)


def workflow_sum() -> None:
    body = f"""
  <text x="48" y="48" fill="#f0f6fc" font-family="{FONT_UI}" font-size="28" font-weight="700">Example: sum 1..10</text>
  <text x="48" y="78" fill="#94a3b8" font-family="{FONT_UI}" font-size="14">metaharness run "write a python script that prints the sum of 1..10, run it, report the output"</text>

  {panel(40, 110, 260, 130, "1 · plan", ["Lead decomposes task", "into write → run → report", "steps"], "#38bdf8")}
  {panel(330, 110, 260, 130, "2 · execute", ["Worker write_file", "sum.py → python3 sum.py", "captures stdout"], "#00e5ff")}
  {panel(620, 110, 260, 130, "3 · inspect", ["Lead reads output", "verifies 55", "verdict DONE"], "#00ff9d")}
  {panel(910, 110, 250, 130, "result", ["status: done", "final_answer: 55", "artifacts in sandbox"], "#ffb800")}

  <path d="M 300 175 L 330 175" stroke="#00e5ff" stroke-width="2"/>
  <path d="M 590 175 L 620 175" stroke="#00e5ff" stroke-width="2"/>
  <path d="M 880 175 L 910 175" stroke="#00e5ff" stroke-width="2"/>

  <rect x="40" y="280" width="1120" height="120" rx="6" fill="#0b1428" fill-opacity="0.92" stroke="#00e5ff" stroke-width="1.5"/>
  {hud(40, 280, 1120, 120)}
  <text x="56" y="312" fill="#f0f6fc" font-family="{FONT_UI}" font-size="16" font-weight="600">Terminal mock</text>
  <text x="56" y="344" fill="#5eead4" font-family="{FONT_MONO}" font-size="14">$ SANDBOX_ROOT=./data/sandbox metaharness run "…sum of 1..10…" --thread sum-smoke --budget 8</text>
  <text x="56" y="372" fill="#00ff9d" font-family="{FONT_MONO}" font-size="14">result · done   →   55</text>
"""
    path = EXAMPLES / "workflow-sum.svg"
    write_svg(path, canvas(1200, 440, body))
    svg_to_png(path, EXAMPLES / "workflow-sum.png", width=1600)


def getting_started_card() -> None:
    body = f"""
  <text x="48" y="48" fill="#f0f6fc" font-family="{FONT_UI}" font-size="28" font-weight="700">Getting started · three paths</text>
  {panel(40, 90, 360, 220, "A · Offline (no GPU)", ["python3 -m venv .venv", "pip install -e '.[dev]'", "bash infra/scripts/check.sh", "42 tests · ruff green"], "#00ff9d")}
  {panel(420, 90, 360, 220, "B · Mode B live", ["compose up vllm-worker", "cp .env.example .env", "metaharness models", "metaharness run \"…\""], "#00e5ff")}
  {panel(800, 90, 360, 220, "C · Knowledge base", ["compose up -d qdrant", "metaharness index prompts/", "search_knowledge in tasks", "CPU embeddings"], "#ffb800")}
"""
    path = EXAMPLES / "getting-started.svg"
    write_svg(path, canvas(1200, 360, body))
    svg_to_png(path, EXAMPLES / "getting-started.png", width=1600)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    EXAMPLES.mkdir(parents=True, exist_ok=True)
    logo_banner()
    architecture_overview()
    workflow_sum()
    getting_started_card()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
