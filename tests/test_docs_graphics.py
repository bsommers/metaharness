"""Docs graphics integrity: well-formed SVG + non-empty PNG companions."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"

REQUIRED = [
    ASSETS / "logo.svg",
    ASSETS / "logo.png",
    ASSETS / "examples" / "architecture-overview.svg",
    ASSETS / "examples" / "architecture-overview.png",
    ASSETS / "examples" / "workflow-sum.svg",
    ASSETS / "examples" / "workflow-sum.png",
    ASSETS / "examples" / "getting-started.svg",
    ASSETS / "examples" / "getting-started.png",
]


def test_docs_graphics_exist_and_are_valid() -> None:
    for path in REQUIRED:
        assert path.is_file(), f"missing {path.relative_to(ROOT)}"
        if path.suffix == ".svg":
            root = ET.fromstring(path.read_text(encoding="utf-8"))
            assert root.tag.endswith("svg"), path.name
            assert "viewBox" in root.attrib, path.name
        else:
            data = path.read_bytes()
            assert data.startswith(PNG_MAGIC) and len(data) > 512, path.name
