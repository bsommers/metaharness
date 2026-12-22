---
status: Phase 5 complete (uncommitted) — all roadmap phases done
next: `bash infra/scripts/check.sh`
depends: []
---

# HANDOFF — metaharness — 2026-12-20

Read and verify [CHECKPOINT.md](CHECKPOINT.md) first (zero-context).

## Resume in one minute

```bash
cd /path/to/metaharness
git status -sb
bash infra/scripts/check.sh
docker ps --filter name=mh-
.venv/bin/metaharness models
```

## Decisions (user words)

- "commit and push; then Phase 4 Mode A" → slice pushed, Mode A lead cut over and verified.
- "verify its state claims, then continue" → 05-01 and 05-02 done, not committed (no commit authorization).

## Dead ends

- Worker: do not rely on empty `tool_calls` from the granite4 parser; the worker path parses Granite XML in content.
- Worker: vLLM structured `choice` is ignored behind `--reasoning-parser granite`; disable thinking via `chat_template_kwargs.enable_thinking=false`.
- Lead: `hermes` misses Qwen2.5-Coder's bare-JSON calls, and prompting does not help; use the `qwen25_coder` plugin.
- `--gpu-memory-utilization 0.85` is too low for a 32k lead context; use 0.90.

## Background / live

- `mh-lead` `:8000` (GPU 1, `qwen25_coder` parser), `mh-worker` `:8001` (GPU 0), `mh-qdrant` `:6333` + `metaharness_kb`.
- `.env` Mode A. Ollama idle but running. pi defaults to `metaharness-lead / lead`.

## Exact next command

```bash
bash infra/scripts/check.sh
```

Then ask about committing (two commits suggested) and `LICENSE`.
