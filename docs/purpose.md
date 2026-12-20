# Purpose

[← Back to Project README](../README.md)

## Problem Statement

Running useful coding agents against frontier APIs means sending prompts, code, and tool traces off-box. On a dual-AMD workstation you already have enough VRAM for a planner and a fast worker — but different GPU ISAs block naive tensor-parallel serving, and most agent frameworks assume a single OpenAI-compatible cloud endpoint.

## Solution

**metaharness** binds one OpenAI-compatible server per GPU (vLLM and/or Ollama), orchestrates a lead/worker loop in LangGraph, and confines tool execution to a per-thread sandbox. Knowledge stays optional and local (Qdrant + CPU embeddings). Nothing in the default path calls an external model API.

## Goals

1. **Local-first agent loop** — plan / execute / inspect with checkpoints and hard iteration budgets
2. **Hardware-honest serving** — one model process per card; no cross-GPU TP across mismatched gfx
3. **Safe-enough tools** — sandbox root escape checks, no network by default, bubblewrap when available
4. **Offline verifiability** — quality gate and stubbed E2E tests without GPUs

## Non-Goals

- **Not** a hosted multi-tenant SaaS — single-operator workstation / lab
- **Not** a general GPU cluster orchestrator — compose + env, not Kubernetes
- **Not** a replacement for interactive IDEs — CLI-driven task runs
- **Not** cloud model routing — endpoints are loopback by default

## Users and Stakeholders

| Audience | Interaction | Need |
|----------|-------------|------|
| Operator on AMD ROCm host | CLI + docker compose | Reliable Mode B/A runs |
| Contributor | pytest / check.sh | Offline green without GPUs |
| Agent session | CHECKPOINT / HANDOFF | Resume without rediscovering state |

## Success Criteria

- [x] Offline gate (`infra/scripts/check.sh`) passes
- [x] Live Mode B can write, run, and report a trivial Python task
- [x] Config defaults avoid host-specific absolute paths and committed secrets
- [x] Mode A lead container cutover documented and verified on the operator host
- [x] Native Granite `tool_calls` wired as the primary worker path (`worker_agent_with_tools`)

## Trade-offs Made

- **Eager ROCm serving** (`--enforce-eager`) over inductor compile — compile path broken on this image; cost is throughput.
- **SQLite process-lifetime connections** over `SqliteSaver.from_conn_string` context managers — resumes stay valid.
- **JSON / markdown action fallback** as secondary path when the model cannot emit native tool_calls.

- **Portable `~/.metaharness` defaults** over `/var/lib/...` — no root required for clones; operators can still set a system path via env.
