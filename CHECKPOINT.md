# CHECKPOINT — 2026-12-14 — docs suite + portable defaults

Branch: `main` (public https://github.com/bsommers/metaharness). Uncommitted: docs + path/portability fixes (not committed unless requested).

## Verified state
- Mode B live previously: `mh-worker` on `:8001`; lead often Ollama `:11434`.
- Offline gate target: `bash infra/scripts/check.sh` (ruff + pytest).
- Phase 3 tool-calling schemas + Phase 2 KB caps + Phase 4 offline E2E/resilience: in tree.
- Docs suite added under `docs/` with neon-grid SVG/PNG mocks; README has 3 getting-started examples.
- Portability: `sandbox_root` / `state_db` default to `~/.metaharness/...`; `~` expanded; lead prompt path fixed to repo root (`parents[3]`).
- Secrets: `.env` gitignored; tracked key is placeholder `OPENAI_API_KEY=local` only. No `/home/<user>` in tracked sources.

## Next commands
```bash
bash infra/scripts/check.sh
python3 scripts/render-graphics.py
# live (optional):
.venv/bin/metaharness models
.venv/bin/metaharness run "write a python script that prints the sum of 1..10, run it, report the output"
```

## Open items
- Mode A lead cutover (stop ollama → `vllm-lead`).
- Wire `worker_agent_with_tools()` as primary once live Granite tool_calls verified.
- Commit/push docs + portability fixes when requested.
