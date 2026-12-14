"""CPU sentence-transformers embedder (keeps GPUs free for vLLM)."""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings

_MODEL = None
_KNOWN_DIMS = {"baai/bge-m3": 1024, "bge-m3": 1024,
               "sentence-transformers/all-minilm-l6-v2": 384, "all-minilm-l6-v2": 384}
_DEFAULT_DIM = 1024


def _model():
    global _MODEL
    if _MODEL is None:
        from sentence_transformers import SentenceTransformer
        _MODEL = SentenceTransformer(get_settings().embed_model, device="cpu")
    return _MODEL


def embed(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    return _model().encode(texts, batch_size=batch_size, normalize_embeddings=True).tolist()


def embedding_dim() -> int:
    """Embedding dimension: from loaded model if available, else known map, else 1024."""
    if _MODEL is not None:
        try:
            d = _MODEL.get_sentence_embedding_dimension()
            if d:
                return int(d)
        except Exception:
            pass
    name = str(get_settings().embed_model).lower()
    return _KNOWN_DIMS.get(name, _KNOWN_DIMS.get(name.rsplit("/", 1)[-1], _DEFAULT_DIM))
