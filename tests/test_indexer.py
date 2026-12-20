"""Chunker + indexer tests (chunker offline; indexer needs Qdrant)."""
from __future__ import annotations

import pytest

from metaharness.kb.indexer import _chunk


def test_chunk_split():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(100))
    chunks = _chunk(text)
    assert all(len(c) <= 1500 for c in chunks)
    assert len(chunks) > 1
    assert "".join(chunks)  # sanity: non-empty


def test_chunk_empty():
    assert _chunk("") == []


from metaharness.kb import indexer
from metaharness.kb.embedder import embedding_dim


def test_readable_files_filter(tmp_path):
    (tmp_path / "a.md").write_text("hi")
    (tmp_path / "b.bin").write_bytes(b"\x00\x01")
    (tmp_path / "c.PY").write_text("x=1")
    names = {p.name for p in indexer._readable_files(tmp_path)}
    assert names == {"a.md", "c.PY"}


def test_file_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "MAX_FILES", 3)
    for i in range(10):
        (tmp_path / f"f{i}.txt").write_text("x")
    assert len(indexer._readable_files(tmp_path)) == 3


def test_huge_file_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "MAX_FILE_BYTES", 10)
    (tmp_path / "big.txt").write_text("x" * 100)
    assert indexer._readable_files(tmp_path) == []


def test_read_text_caps_and_binary(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "MAX_CHARS_PER_FILE", 50)
    f = tmp_path / "a.txt"
    f.write_text("y" * 500)
    assert len(indexer._read_text(f)) == 50
    b = tmp_path / "b.txt"
    b.write_bytes(b"ab\x00cd")
    assert indexer._read_text(b) is None


def test_embedding_dim_known(monkeypatch):
    from metaharness.kb import embedder
    monkeypatch.setattr(embedder, "_MODEL", None)
    assert embedding_dim() in (384, 768, 1024)


def test_index_path_mocked(tmp_path, monkeypatch):
    (tmp_path / "a.md").write_text("hello\nworld")
    (tmp_path / "empty.md").write_text("")
    calls = {}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def collection_exists(self, n): return False
        def create_collection(self, n, vectors_config): calls["cfg"] = vectors_config
        def upsert(self, n, points): calls.setdefault("pts", []).extend(points)

    monkeypatch.setattr(indexer, "QdrantClient", FakeClient)
    monkeypatch.setattr(indexer, "embedding_dim", lambda: 8)
    monkeypatch.setattr(indexer, "embed", lambda ts: [[0.1] * 8 for _ in ts])
    assert indexer.index_path(tmp_path) == 1
    cfg = calls["cfg"]
    size = cfg["size"] if isinstance(cfg, dict) else cfg.size
    assert size == 8
    assert len(calls["pts"]) == 1


def test_index_empty_dir(tmp_path, monkeypatch):
    class FakeClient:
        def __init__(self, *a, **k): pass
        def collection_exists(self, n): return True
    monkeypatch.setattr(indexer, "QdrantClient", FakeClient)
    assert indexer.index_path(tmp_path) == 0


def test_index_not_dir(tmp_path):
    with pytest.raises(NotADirectoryError):
        indexer.index_path(tmp_path / "nope")
