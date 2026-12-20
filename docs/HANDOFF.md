---
status: IN PROGRESS — Mode A live (Phase 1 complete); next Phase 5
next: `bash infra/scripts/check.sh`
depends: []
---

# HANDOFF — metaharness — 2026-12-19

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

## Dead ends

- Do not rely on empty OpenAI `tool_calls` from vLLM (worker granite4 or lead hermes); the worker path parses Granite XML in content.
- `--gpu-memory-utilization 0.85` is too low for a 32k lead context; use 0.90.

## Background / live

- `mh-lead` `:8000` (GPU 1), `mh-worker` `:8001` (GPU 0), `mh-qdrant` `:6333` + `metaharness_kb`.
- `.env` points LEAD_* at `:8000` / `lead` (Mode A). Ollama is idle but still running.

## Exact next command

```bash
bash infra/scripts/check.sh
```

Then: **Phase 5**.
