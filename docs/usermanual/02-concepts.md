# 02 — Concepts

[← Back to Project README](../../README.md) · [Manual index](README.md)

## Lead vs worker

- **Lead** — plans steps and issues `DONE` / `NEXT` / `RETRY` / `FAILED` after each result.
- **Worker** — emits exactly one tool action per turn (native `tool_calls` or JSON).

## The loop

`plan → execute → inspect`, repeating until a terminal verdict or `--budget` exhaustion.

## Sandbox

Every `--thread` (default `adhoc`) gets `$SANDBOX_ROOT/<thread>/`. File tools refuse path escape. Shell prefers bubblewrap with network unshared.

## Knowledge base

Optional. Index directories with `metaharness index`; workers call `search_knowledge`. Soft-fails if Qdrant is down.

## Checkpoints

LangGraph state persists in `STATE_DB`. Reuse `--thread` to continue the same logical run.
