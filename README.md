# metaharness

Local multi-agent LLM harness: vLLM servers on dual AMD GPUs (lead thinker +
fast worker), **LangGraph** orchestration, sandboxed tool execution, and a
Qdrant knowledge base. No external model APIs.

See [BUILD-SPEC.md](BUILD-SPEC.md) for the full specification.

## Hardware binding (verified)

| rocm-smi index | Card | gfx | Role |
|---|---|---|---|
| **1** | Radeon AI PRO R9700 (32 GB) | gfx1201 | Lead (`:8000`), Mode A only |
| **0** | RX 7900 XTX (24 GB) | gfx1100 | Worker (`:8001`) |
| 2 | iGPU 512 MB | gfx1036 | excluded |

## Deployment modes

- **Mode B (current, live):** worker only. `mh-worker` serves
  `ibm-granite/granite-4.2-3b` on GPU 0 at `:8001`. The lead is **not required**.
  ollama may keep running on GPU 1.
- **Mode A (full stack):** lead (`mh-lead`, `:8000`) + worker. Requires stopping
  ollama first so the R9700 is free for the lead.

## Quickstart

```bash
# 1. Preflight (Phase 0)
./infra/scripts/preflight.sh

# 2a. Mode B: worker only (current setup)
docker compose -f infra/docker-compose.yml up -d vllm-worker
./infra/scripts/wait-for-vllm.sh 8001

# 2b. Mode A: full stack (after: systemctl stop ollama)
docker compose -f infra/docker-compose.yml up -d vllm-lead vllm-worker
./infra/scripts/wait-for-vllm.sh 8000 && ./infra/scripts/wait-for-vllm.sh 8001

# Optional: knowledge base (Qdrant, pinned to v1.13.2)
docker compose -f infra/docker-compose.yml up -d qdrant

# 3. Use the harness
pip install -e .
metaharness models          # health check endpoints
metaharness run "write a python script that sums 1..10, run it, report the output"

# Offline tests (no GPU needed)
PYTHONPATH=src .venv/bin/pytest -q
```

## Status

Last updated 2026-12-13.

- [x] Phase 0 — preflight (PASS, see `infra/preflight-report.txt`)
- [x] Phase 1, plan 01-01 — worker vLLM live on GPU 0 (`:8001`, healthy)
- [ ] Phase 1, plan 01-02 — lead vLLM on GPU 1 (`:8000`) — pending, Mode A
- [~] Phase 2 — Qdrant KB: compose service defined (pinned `v1.13.2`); container not necessarily running
- [x] Phase 3 — skeleton done (graph, tools, sandbox, CLI)
- [~] Phase 3 — native tool-calling: **in progress** (another agent); not done
- [~] Phase 4 — offline suite passing (7+ tests); E2E and failure injection not done

Prerequisite (Mode A only): ollama holds ~29 GB VRAM on the R9700; run
`systemctl stop ollama` before starting `vllm-lead`. This does not block Mode B.
