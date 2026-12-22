---
status: Phases 0–5 pushed; WORKER_THINKING experiment + parser hardening uncommitted
next: `bash infra/scripts/check.sh`
depends: []
---

# HANDOFF — metaharness — 2026-12-21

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
- Commit choice "Two commits ... then push", LICENSE "Yes" → `26aa1ba` (05-01) and `362c3ac` (05-02 + Apache-2.0 LICENSE) pushed.
- Next choice "Measure turning worker thinking off on the full path" → measured; keep thinking on.

## Dead ends

- Worker: do not rely on empty `tool_calls` from the granite4 parser; the worker path parses Granite XML in content.
- Worker: vLLM structured `choice` is ignored behind `--reasoning-parser granite`; disable thinking via `chat_template_kwargs.enable_thinking=false`.
- Worker thinking off on the full path: broken JSON for file contents in many shapes (double-escaped quotes, unescaped quotes, stray `]`/`"`). Two repairs added; chasing more shapes is not worth it.
- Lead: `hermes` misses Qwen2.5-Coder's bare-JSON calls, and prompting does not help; use the `qwen25_coder` plugin.
- `--gpu-memory-utilization 0.85` is too low for a 32k lead context; use 0.90.

## Background / live

- `mh-lead` `:8000` (GPU 1, `qwen25_coder` parser), `mh-worker` `:8001` (GPU 0), `mh-qdrant` `:6333` + `metaharness_kb`.
- `.env` Mode A. Ollama idle but running. pi defaults to `metaharness-lead / lead`.
- No background processes from this session.

## Exact next command

```bash
bash infra/scripts/check.sh
```

Then ask whether to commit the thinking setting + parser hardening (not authorized yet).
