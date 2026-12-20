"""Qdrant-backed knowledge retrieval for agents."""
from __future__ import annotations

import json

from ..config import get_settings
from ..kb.embedder import embed, embedding_dim

MAX_QUERY_CHARS = 2000
MAX_K = 20
MAX_ADD_CHARS = 20_000


def _client():
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Distance, VectorParams

    s = get_settings()
    c = QdrantClient(url=s.qdrant_url, timeout=30)
    if not c.collection_exists(s.qdrant_collection):
        c.create_collection(
            s.qdrant_collection,
            vectors_config=VectorParams(size=embedding_dim(), distance=Distance.COSINE),
        )
    return c


def search(query: str, k: int = 5) -> str:
    """Never raises: returns JSON hits, or a short error/empty message string."""
    query = str(query or "").strip()[:MAX_QUERY_CHARS]
    if not query:
        return "(error: empty query)"
    try:
        k = max(1, min(int(k), MAX_K))
    except (TypeError, ValueError):
        k = 5
    try:
        c = _client()
        vec = embed([query])[0]
        hits = c.query_points(get_settings().qdrant_collection, query=vec, limit=k).points
    except Exception as e:  # Qdrant down, model missing, etc.
        return f"(knowledge base unavailable: {type(e).__name__}: {str(e)[:200]})"
    if not hits:
        return "(knowledge base empty)"
    return json.dumps(
        [{"text": (h.payload or {}).get("text", "")[:2000], "source": (h.payload or {}).get("source", ""),
          "score": round(h.score, 4)} for h in hits],
        ensure_ascii=False,
    )


def add(text: str, source: str = "agent") -> int:
    import uuid

    from qdrant_client.models import PointStruct

    c = _client()
    s = get_settings()
    text = text[:MAX_ADD_CHARS]
    vec = embed([text])[0]
    c.upsert(s.qdrant_collection, points=[PointStruct(id=str(uuid.uuid4()), vector=vec,
                                                       payload={"text": text, "source": source})])
    return 1


def embed_dim() -> int:
    return embedding_dim()
