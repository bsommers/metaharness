---
status: All work pushed (784e093); working tree clean
next: `bash infra/scripts/check.sh`
depends: []
---

# Checkpoint — metaharness — 2026-12-21

**Status:** All roadmap phases and the worker follow-up are done and pushed. Nothing pending.  
**Branch:** `main` at `784e093` (= origin/main); working tree clean  
**Repo:** https://github.com/bsommers/metaharness (public)

## 1. Goal & Context (user words)

"resume from checkpoint" → verified 2026-12-20 claims (git, containers, gate 115 tests, models, mcp 2.4). Then user chose: "Two commits (05-01 ...; 05-02 ...), then push", LICENSE "Yes, include", next "Measure turning worker thinking off on the full path (speed vs tool-call quality)".

## 2. Done (with evidence)

- Pushed `26aa1ba` feat(05-01) lead parser + provider-swap, `362c3ac` feat(05-02) router + MCP + hardening + Apache-2.0 LICENSE. Scrubbed a local scratch path from CHECKPOINT before pushing.
- **Committed in `784e093`:**
  - `config.py`: `worker_thinking: bool = True` (`WORKER_THINKING`); `nodes.execute` passes `thinking=` explicitly (direct route always off).
  - `nodes.parse_action`: `raw_decode` (ignores trailing junk) and a fallback that rewrites `\\"` → `\"` only after strict parse fails.
  - `nodes.execute`: if the worker clearly attempted a tool call (`"tool":`, `<tool_call>`, `<function=`) but it cannot be parsed → `ERROR: the tool call could not be parsed ...` (previously the raw JSON became the step result and the lead accepted it).
  - Tests: `test_router.py` (+1, updated kwargs), `test_graph_dryrun.py` (+4). Gate: all passed.
  - `docs/running.md`: `WORKER_THINKING` row + measurement paragraph.
- **Measurements (live):**
  - Single steps, 10 step prompts × 2 reps: thinking on mean 2.44 s, right tool 80%; off mean 0.88 s, right tool 100%. Native `tool_calls` 0% both (known granite4 behaviour; XML/JSON text path).
  - Fib task end-to-end, router off: thinking on 4/4 done, ~11–14 s. Off before fixes 1/4; after explicit-ERROR fix 3/4; after `\\"` repair 4/4 at mean ~17 s (retries).
  - Decision: keep `WORKER_THINKING` on by default. The "~20 s per thinking step" claim in old notes is stale (steps are 1–10 s).

## 3. Failed / blocked / dead ends

- Thinking-off worker JSON for code content breaks in several shapes (double-escaped quotes, unescaped quotes, stray `]`/`"`); temperature 0 makes retries byte-identical. Not worth more heuristics.
- Could not stop Ollama (`sudo` password). Idle, no models.

## 4. Known rough edges

- Worker never produces native `tool_calls` through vLLM granite4; everything goes through the text parsers.
- Retries at temperature 0 can repeat the exact same broken output; a small temperature bump on retry is untested.

## 5. State that may have changed

- Docker: `mh-lead` (parser plugin), `mh-worker`, `mh-qdrant` up.
- pi defaults to the lead; rollback `bash infra/scripts/provider-swap.sh to-ollama`.
- Scratch probes (A/B script, fib repeat) live outside the repo; no background processes.

## 6. Explicit authorizations

- Both commits and the follow-up were authorized ("commit and push") and pushed.

## 7. Next steps (exact commands)

1. `bash infra/scripts/check.sh` and `.venv/bin/metaharness models`
2. Optional work only; nothing pending to commit.
3. Optional: temperature bump on retry; EXT-02 / EXT-04 are unplanned.

## 8. Open questions

- (none pending for commits)
- Keep pi on the lead? Stop/disable Ollama permanently?
