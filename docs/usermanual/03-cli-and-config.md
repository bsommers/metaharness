# 03 — CLI and configuration

[← Back to Project README](../../README.md) · [Manual index](README.md)

Full reference: [../running.md](../running.md).

| Command | Use |
|---------|-----|
| `run` | Execute a natural-language task |
| `models` | Ping lead + worker |
| `status` | GPU + endpoints + Qdrant |
| `index` | Ingest a directory into the KB |

Configuration is entirely env / `.env`. Defaults never embed `/home/<username>` paths; they use `Path.home() / ".metaharness" / ...` with `~` expansion for string overrides.
