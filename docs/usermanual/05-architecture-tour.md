# 05 — Architecture tour

[← Back to Project README](../../README.md) · [Manual index](README.md)

Deep dive: [../architecture.md](../architecture.md).

```
cli → graph.builder → nodes.plan/execute/inspect
                         ├─ agents.lead / agents.worker
                         └─ tools.sandbox / files / knowledge
kb.indexer ← cli index
config.Settings ← env / .env
```

Key invariant: **no committed host home directories and no real API secrets** in the tree. Endpoints default to `127.0.0.1`.
