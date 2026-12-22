---
status: Phases 0–5 pushed; WORKER_THINKING experiment + parser hardening uncommitted
next: `bash infra/scripts/check.sh`
depends: []
---

# Checkpoint — metaharness — 2026-12-21

**Status:** All roadmap phases done and pushed. One small uncommitted follow-up (below).  
**Branch:** `main` at `362c3ac` (= origin/main); working tree dirty  
**Repo:** https://github.com/bsommers/metaharness (public)

## 1. Goal & Context (user words)

"resume from checkpoint" → verified 2026-12-20 claims (git, containers, gate 115 tests, models, mcp 2.4). Then user chose: "Two commits (05-01 ...; 05-02 ...), then push", LICENSE "Yes, include", next "Measure turning worker thinking off on the full path (speed vs tool-call quality)".

## 2. Done (with evidence)

- Pushed `26aa1ba` feat(05-01) lead parser + provider-swap, `362c3ac` feat(05-02) router + MCP + hardening + Apache-2.0 LICENSE. Scrubbed a local scratch path from CHECKPOINT before pushing.
- **Uncommitted:**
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

- The 05-01/05-02 commit+push was authorized and done. **The follow-up above is not authorized to commit.**

## 7. Next steps (exact commands)

1. `bash infra/scripts/check.sh` and `.venv/bin/metaharness models`
2. Ask to commit the follow-up (suggest: `fix(worker): explicit error for unparseable tool calls; WORKER_THINKING setting`).
3. Optional: temperature bump on retry; EXT-02 / EXT-04 are unplanned.

## 8. Open questions

- Commit and push the follow-up?
- Keep pi on the lead? Stop/disable Ollama permanently?
