---
status: IN PROGRESS — Mode A live (Phase 1 complete); next Phase 5
next: `bash infra/scripts/check.sh`
depends: []
---

# Checkpoint — metaharness — 2026-12-19

**Status:** IN PROGRESS — Phases 0–4 complete; Mode A lead live on GPU 1  
**Branch:** `main`, pushed to origin  
**Repo:** https://github.com/bsommers/metaharness (public)

## 1. Goal & Context (user words)

"commit and push; then Phase 4 Mode A" — Phase 2–4 slice pushed as `5cc19a2`, then Plan 01-02 (Mode A lead cutover).

## 2. Done (with evidence)

- `mh-lead` on `:8000` serves `lead` (Qwen2.5-Coder-32B-Instruct-AWQ, GPU 1 R9700): model 18.1 GiB, KV 9.6 GiB (39k tokens).
- `.env` (gitignored) switched to Mode A: `LEAD_BASE_URL=http://127.0.0.1:8000/v1`, `LEAD_MODEL=lead`.
- `metaharness models` → lead and worker both ✓.
- Live sum 1..10 task: 3/3 runs `done`, 2 iterations, ~13 s each, final answer reports 55.
- Benchmark (batch 1, 512 tokens): lead TTFT 132 ms, ~13.9 tok/s; worker TTFT 50 ms, ~101 tok/s.
- Loop fixes: RETRY text passed to the worker as `feedback`; inspect sees accepted-step history; plan prompt asks for relative paths.
- Gate: `bash infra/scripts/check.sh` → all gates passed.

## 3. Failed / blocked / dead ends

- `--gpu-memory-utilization 0.85` failed: KV 7.98 GiB vs 8.0 GiB needed for 32k. Now 0.90.
- Lead `hermes` parser leaves `tool_calls` empty (Qwen2.5-Coder emits `<tools>`). Harmless: the lead is text-only in the graph.
- Before the loop fixes, live runs exhausted the budget: the plan used `/sum_script.py`, and inspect judged each step against the whole task with no history.
- Could not stop Ollama (`sudo` needs a password). It is idle with no VRAM; loading a model there would contend with mh-lead.

## 4. Bugs fixed this session

- RETRY guidance never reached the worker.
- Inspect lacked step history and never answered NEXT for partial progress.
- Lead container re-downloaded weights on recreate (HF cache now mounted).

## 5. State that may have changed

- Docker: `mh-lead` (:8000), `mh-worker` (:8001), `mh-qdrant` (:6333) all up.
- Ollama service active, no models loaded.
- Live-run artifacts in `data/sandbox/modea-*` (gitignored).

## 6. Explicit authorizations

- User: "commit and push; then Phase 4 Mode A".

## 7. Next steps (exact commands)

1. Baseline: `bash infra/scripts/check.sh` and `.venv/bin/metaharness models`
2. Product next: **Phase 5** (`05-01` dogfood provider swap, `05-02` router + MCP).
3. Optional: `sudo systemctl stop ollama` (or disable) to keep GPU 1 exclusive for mh-lead.
4. Optional: a faster lead kernel or model (decode ~14 tok/s is the bottleneck).

## 8. Open questions / deferred

- Stop or disable Ollama permanently?
- Start Phase 5?
