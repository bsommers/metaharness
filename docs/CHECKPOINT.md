---
status: Phase 5 complete (uncommitted) — all roadmap phases done
next: `bash infra/scripts/check.sh`
depends: []
---

# Checkpoint — metaharness — 2026-12-20

**Status:** Phases 0–5 complete. 05-01 and 05-02 are **uncommitted**.  
**Branch:** `main` at `b520ecd` (= origin/main); working tree dirty  
**Repo:** https://github.com/bsommers/metaharness (public)

## 1. Goal & Context (user words)

"Read docs/CHECKPOINT.md and verify its state claims, then continue" → all 2026-12-19 claims verified, then 05-01 and 05-02. User declined the follow-up questions (commit, LICENSE, pi, next), so: no commit, pi left on the lead, continued to 05-02.

## 2. Done (with evidence)

### 05-01 dogfooding
- Lead tool calls: vLLM plugin `infra/vllm/qwen25_coder_tool_parser.py` (`--tool-call-parser qwen25_coder`, mounted `/plugins`). Live: non-stream and stream return real `tool_calls`; plain code answers keep the closing fence.
- `infra/scripts/provider-swap.sh` fixed (MODE parse bug, Python env access); writes `lead`, contextWindow 32768, maxTokens 4096. pi → `metaharness-lead / lead`; fib task ran with write+bash in 51 s.

### 05-02 router + MCP
- Router (EXT-01): entry node `route` asks the worker SIMPLE/COMPLEX (thinking off, ~0.05 s, few-shot prompt; 15/16 on a probe set, the miss errs to COMPLEX). SIMPLE → one worker step (thinking off) → `direct_check` → done, or escalate to `plan` on ERROR/traceback/nonzero exit. Settings `ROUTER_ENABLED` (default on), `ROUTER_MAX_CHARS` 200; CLI `--router/--no-router`; result title shows route.
  - Live: "17 × 3" direct; date via shell direct 3.1 s (full path 6.4 s); sum 1..10 still full → 55.
- Granite thinking: without `chat_template_kwargs.enable_thinking=false` the worker writes ~1800 reasoning tokens (23 s) before answering. vLLM structured `choice` is ignored behind `--reasoning-parser granite`.
- MCP (EXT-03): `src/metaharness/mcp_server.py`, `metaharness mcp` (stdio), extra `.[mcp]` (mcp 2.4, `MCPServer`). Tools: run_shell, write_file, read_file, list_files, search_knowledge, run_task. Live stdio smoke: tools listed, shell in bwrap `/mnt`, `..` rejected, run_task done/direct.
- Security: `task_sandbox_dir` now rejects task ids that are not one safe path segment (was a traversal: `../x` created/bound dirs outside the sandbox); `list_files` rejects absolute or `..` patterns.
- Test helpers in `test_e2e_offline.py` / `test_resilience.py` now build the real topology via `graph.builder.add_nodes_and_edges` (router off in their fixtures).
- Gate: `bash infra/scripts/check.sh` → all passed, 115 tests.
- Docs: README (features + sketch), `docs/running.md` (router, MCP, env vars), `docs/architecture.md` (lead parser). ROADMAP Phase 5 ✓, STATE 100%.

## 3. Failed / blocked / dead ends

- Prompting cannot fix lead tool calls (template already asks for `<tool_call>`).
- Worker structured outputs (`choice`) do not apply with the granite reasoning parser; use `enable_thinking=false` + first-word parse.
- Without few-shot examples the router labelled "write a script, run it" SIMPLE.
- Could not stop Ollama (`sudo` password). Idle, no models.

## 4. Known rough edges

- Direct answers can include a JSON action line the worker wrote but never executed (worker text parser only reads fenced or whole-text JSON).
- Full-path worker steps still run with thinking on (~20 s each). Turning it off could speed every run; untested for tool-call quality.

## 5. State that may have changed

- Docker: `mh-lead` (parser plugin), `mh-worker`, `mh-qdrant` up.
- pi defaults to the lead; rollback `bash infra/scripts/provider-swap.sh to-ollama`.
- venv has `mcp` 2.4 installed (`pip install -e '.[mcp]'`).
- Scratch probes (lead tool probe, MCP smoke, pi dogfood) live outside the repo.

## 6. Explicit authorizations

- "continue" only. **No commit/push authorized.**

## 7. Next steps (exact commands)

1. `bash infra/scripts/check.sh` and `.venv/bin/metaharness models`
2. Ask the user to commit (suggest two commits: 05-01 parser+swap, 05-02 router+MCP+hardening) and whether to include `LICENSE`.
3. Optional: worker thinking off on the full path (measure tool-call quality first); EXT-02 / EXT-04 are unplanned.

## 8. Open questions

- Commit and push? Include `LICENSE`?
- Keep pi on the lead?
- Stop/disable Ollama permanently?
