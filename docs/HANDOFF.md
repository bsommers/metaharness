# HANDOFF — metaharness (2026-12-14)

Read `CHECKPOINT.md` first.

## Live / repo state
- Public git: `bsommers/metaharness` on `main`.
- Docs suite: `README.md`, `docs/GETTING_STARTED.md`, `purpose.md`, `architecture.md`, `running.md`, `how-to.md`, `usermanual/`, graphics via `scripts/render-graphics.py`.
- Portability fixes: no `/var/lib` default; lead prompt resolves to repo `prompts/`; `.env.example` uses `~/.metaharness`.

## Decisions (user words / standing)
- Full documentation with user guides, architecture, examples, using — brief README summary with screenshots/mocks and 1–3 getting started examples.
- No hard-coded host paths or secrets in the repo.

## Next
1. `bash infra/scripts/check.sh` after any code touch.
2. Commit + push docs/portability when asked.
3. Optional: Qdrant up + `metaharness index prompts/`.

## Blockers
- None for Mode B docs/offline work.
- Mode A still needs GPU 1 free on the operator host.
