---
status: IN PROGRESS — Phase 4 complete; next Phase 5 or Mode A
next: `bash infra/scripts/check.sh`
depends: []
---

# HANDOFF — metaharness — 2026-12-16

Read and verify [CHECKPOINT.md](CHECKPOINT.md) first (zero-context).

## Resume in one minute

```bash
cd /path/to/metaharness
git status -sb
bash infra/scripts/check.sh
docker ps --filter name=mh-
.venv/bin/metaharness status
```

## Decisions (user words)

- Continue from checkpoint = do recommended next = Phase 4 quality/E2E/resiliency.

## Dead ends

- Do not rely on empty OpenAI `tool_calls` from this vLLM+granite4 setup; Granite XML in content is expected and parsed.
- Worker down mid-task must degrade (`ERROR: worker unavailable`), not crash; resume via same `--thread` / `run_task(resume=True)`.

## Background / live

- `mh-worker` `:8001`, `mh-qdrant` `:6333` + `metaharness_kb`, lead Ollama `:11434` (Mode B).

## Exact next command

```bash
bash infra/scripts/check.sh
```

Then: **Phase 5**, commit/push if asked, or Mode A.
