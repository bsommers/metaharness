"""Chunk + index a directory into Qdrant."""
from __future__ import annotations

from pathlib import Path

import uuid

from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams
from qdrant_client.models import PointStruct

from ..config import get_settings
from . import embedder
from .embedder import embed, embedding_dim

CHUNK_CHARS = 1500
OVERLAP_CHARS = 200
MAX_FILES = 500
MAX_CHARS_PER_FILE = 200_000
MAX_FILE_BYTES = 2_000_000
TEXT_EXTS = {".md", ".py", ".txt", ".rst", ".toml", ".sh", ".json", ".yaml", ".yml", ".csv"}


def _readable_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for p in sorted(root.rglob("*")):
        try:
            if p.is_symlink() or not p.is_file() or p.suffix.lower() not in TEXT_EXTS:
                continue
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        out.append(p)
        if len(out) >= MAX_FILES:
            break
    return out


def _read_text(f: Path) -> str | None:
    """Read capped text; None for unreadable or binary files."""
    try:
        with open(f, "rb") as fh:
            raw = fh.read(MAX_CHARS_PER_FILE * 4 + 1)
    except OSError:
        return None
    if b"\x00" in raw[:8192]:
        return None
    return raw.decode("utf-8", errors="replace")[:MAX_CHARS_PER_FILE]


def _chunk(text: str) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        end = start + CHUNK_CHARS
        if end < len(text):
            cut = text.rfind("\n", start, end)
            if cut > start:
                end = cut
        chunks.append(text[start:end].strip())
        start = max(end, start + CHUNK_CHARS - OVERLAP_CHARS)
        if end == len(text):
            break
    return [c for c in chunks if c]


def index_path(path: str | Path) -> int:
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)

    s = get_settings()
    client = QdrantClient(url=s.qdrant_url, timeout=60)
    if not client.collection_exists(s.qdrant_collection):
        client.create_collection(
            s.qdrant_collection,
            vectors_config=VectorParams(size=embedding_dim(), distance=Distance.COSINE),
        )

    files = _readable_files(root)
    n_points = 0
    for f in files:
        text = _read_text(f)
        if text is None:
            continue
        chunks = _chunk(text)
        if not chunks:
            continue
        vectors = embed(chunks)
        client.upsert(
            s.qdrant_collection,
            points=[
                PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{f}#{i}")),
                    vector=v,
                    payload={"text": c, "source": str(f), "chunk": i},
                )
                for i, (c, v) in enumerate(zip(chunks, vectors))
            ],
        )
        n_points += len(chunks)
    return n_points
