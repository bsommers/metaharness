from metaharness.tools import knowledge


def test_search_qdrant_down(monkeypatch):
    def boom(): raise ConnectionError("down")
    monkeypatch.setattr(knowledge, "_client", boom)
    out = knowledge.search("q")
    assert out.startswith("(knowledge base unavailable")


def test_search_empty_query():
    assert knowledge.search("  ").startswith("(error")


def test_search_caps_query_and_k(monkeypatch):
    seen = {}

    class P:  # no hits
        points = []

    class C:
        def query_points(self, name, query, limit):
            seen["limit"] = limit
            return P()

    monkeypatch.setattr(knowledge, "_client", lambda: C())
    monkeypatch.setattr(knowledge, "embed", lambda ts: seen.setdefault("q", ts[0]) and [[0.0] * 4])
    assert knowledge.search("a" * 10000, k=999) == "(knowledge base empty)"
    assert len(seen["q"]) == knowledge.MAX_QUERY_CHARS
    assert seen["limit"] == knowledge.MAX_K
