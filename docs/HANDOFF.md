# HANDOFF — metaharness (2026-12-13 evening)

Not a git repo. Read `CHECKPOINT.md` first.

## Live state
- Mode B: `mh-worker` healthy on `:8001` (GPU 0). Lead not deployed.
- Offline: **42 tests pass**; `bash infra/scripts/check.sh` green.
- Parallel uplift integrated: tool-calling schemas, KB caps, E2E/resilience tests, docs/compose truth.

## Decisions
- Dedicated vLLM per card; no cross-GPU TP.
- `--enforce-eager` required on ROCm RDNA.
- Sqlite checkpointer uses a process-lifetime `sqlite3` connection (not `from_conn_string` CM as compile arg).
- Inspect RETRY/NEXT that hits `max_iterations` sets `status=failed`.

## Next
1. Optional: `docker compose -f infra/docker-compose.yml up -d qdrant` then `metaharness index prompts/`.
2. Live smoke: `metaharness run "…"`.
3. Mode A (when ready): stop ollama → `up -d vllm-lead`.
4. Init git if you want versioned history.

## Blockers
- None for Mode B.
- Mode A still needs ollama stopped before lead starts.
