# Build Specification: Local Multi-Agent LLM Harness ("metaharness")

**Version:** 1.0
**Date:** 2026-07-11
**Source:** `plan-raw.md` (resolved decisions: native Ubuntu, LangGraph)

> **Portability (2026-12):** Runtime defaults are `~/.metaharness/sandbox` and
> `~/.metaharness/state.db` (see `.env.example`). Historical `/var/lib/metaharness/...`
> paths below remain valid **only** as an optional operator override via `SANDBOX_ROOT` —
> they are not committed defaults and must not appear as hard-coded host homes.

---

## 1. Purpose

Build a **fully local multi-agent orchestration system** on a dual-AMD-GPU Ubuntu host, where:

- A **Lead Engineer agent** (big GPU, thinking model) plans, writes code, and reviews results.
- One or more **Fast Worker agents** (smaller GPU, non-thinking model) execute terminal commands, run syntax checks, parse files, and extract structured data.
- A **RAM-resident knowledge base** (vector store + file cache) gives agents fast memory retrieval.
- **LangGraph** is the orchestration framework, wiring agents into a stateful, cyclic graph (draft → execute → inspect → iterate).

Everything runs locally. No external model API calls.

---

## 2. Hardware & Platform Constraints

| Resource | Value | Role |
|---|---|---|
| GPU **[1]** | AMD Radeon AI PRO R9700, 32 GB GDDR6, **gfx1201 (RDNA 4.1)** | Lead agent (thinking/long-context coder) |
| GPU **[0]** | AMD Radeon RX 7900 XTX, 24 GB GDDR6, **gfx1100 (RDNA 3)** | Worker agents (fast tool-calling, non-thinking) |
| GPU [2] | iGPU (512 MB, gfx1036) | **Excluded** — never expose to containers |
| RAM | 183 GB usable | Vector DB, embeddings, file caches, agent state |
| OS | Ubuntu 26.04 LTS, kernel 7.0.0 | Host |
| Disk | ~168 GB free under /var/lib/docker | vLLM images (~10–20 GB each) |

### Hard architectural rules (non-negotiable)

1. **No tensor parallelism across the two GPUs.** The cards have different microarchitectures (gfx1200 vs gfx1100); vLLM TP=2 will crash or fail kernel compilation.
2. **Each GPU runs its own independent vLLM server**, pinned via `ROCR_VISIBLE_DEVICES`.
3. All inter-agent communication goes over **local HTTP (OpenAI-compatible API)** — no shared memory, no NCCL between cards.
4. RDNA is consumer/prosumer silicon: expect **bf16 not universally supported** on RDNA 3 kernels. Prefer **AWQ or FP8 quantization** for larger models; bf16 is acceptable for ≤8B.

---

## 3. System Architecture

```
                         ┌─────────────────────────────────────┐
                         │   LangGraph Orchestrator (host)     │
                         │   State: task, code, tool results   │
                         └───────┬─────────────────────┬───────┘
                 :8000 REST      │                     │      REST :8001
              ┌──────────────────▼───┐        ┌────────▼────────────────┐
              │  GPU 1 · R9700 32GB  │        │  GPU 0 · 7900 XTX 24GB  │
              │  vLLM Server (lead)  │        │  vLLM Server (workers)  │
              │  thinking + 128k ctx │        │  non-thinking, fast TC  │
              │  Qwen2.5-Coder 32B   │        │  Granite 4.2 3B/8B      │
              │  (AWQ)  or 14B (bf)  │        │  (AWQ/bf16)             │
              └──────────────────────┘        └─────────────────────────┘
                                          ┌─────────────────────────┐
             ┌────────────────────────────┤  RAM tier (196 GB)      │
             │                            │  • Qdrant (vector DB)   │
             └──── knowledge retrieval    │  • Embeddings cache     │
                                          │  • Sandbox file cache   │
                                          └─────────────────────────┘
```

### Agent roles

| Agent | Server | Model (primary) | Model (fallback) | Mode |
|---|---|---|---|---|
| **Lead Engineer** | `:8000` (GPU 0) | Qwen2.5-Coder-32B-AWQ | Qwen2.5-Coder-14B (bf16) | Thinking, 128k context |
| **Worker (exec/parse)** | `:8001` (GPU 1) | Granite 4.2 8B AWQ (non-thinking) | Granite 4.2 3B | Non-thinking, low-latency tool calls |
| *(optional) Router* | `:8001` | Granite 4.2 3B | — | Classification/routing only, if 8B not resident |

> Note: model names in `plan-raw.md` (e.g. "Granite 4.2") must be replaced with **real HF repo IDs** during spike phase (§6.1). The *pattern* (lead = big thinking coder, workers = small fast tool-caller) is the requirement; exact repos are implementation details to be verified at build time.

### Graph topology (LangGraph)

Nodes:
- `plan` (lead) — decompose task into steps, decide which tools to use.
- `execute` (worker) — run shell commands, read/write files in sandbox, validate syntax.
- `inspect` (lead) — review worker output/errors, decide: done / retry / replan.
- `extract` (worker) — JSON/structured data extraction from logs or files.
- `remember` (any) — write durable facts/summaries into vector store.

Edges: `plan → execute → inspect → (retry→execute | replan→plan | finish→END)`.
Max cycle limit: **5 iterations per task** (configurable) to bound runaway loops.

---

## 4. Component Specifications

### 4.1 Host preparation

- Ubuntu 22.04/24.04, kernel ≥ 6.8 (RDNA 4 support), `amdgpu` driver, ROCm userspace **not** required on host (containers ship it).
- Host packages: `docker.io` (or docker-ce), `python3.12`, `uv` or `poetry`, `git`.
- Permissions: user in `video` group for `/dev/dri` (or per-container `--device`).

### 4.2 vLLM server A — Lead (`:8000`, **GPU 1**)

```yaml
container: vllm-lead
image: rocm/vllm:<pinned-tag>           # pin version, never :latest in prod
devices: ["/dev/kfd", "/dev/dri"]
env:
  ROCR_VISIBLE_DEVICES: "1"             # R9700 is rocm-smi index 1 (verified)
  HSA_OVERRIDE_GFX_VERSION: "12.0.1"    # gfx1201; override if image only ships gfx1200 kernels
ports: ["8000:8000"]
ipc: host
command:
  vllm serve <coder-model-repo>
    --served-model-name lead
    --max-model-len 131072                # 128k context (budget: see §8.1)
    --gpu-memory-utilization 0.85
    --enable-auto-tool-choice
    --tool-call-parser <parser-for-model> # e.g. hermes / qwen25 for Qwen2.5-Coder
    --reasoning-parser granite_thinking_parser   # only if model emits thinking tags
    --port 8000
notes:
  - 32B-AWQ ≈ 20 GB weights + KV cache at 128k fits 32 GB; if OOM,
    drop to --max-model-len 65536 or switch to 14B bf16.
```

### 4.3 vLLM server B — Workers (`:8001`, **GPU 0**)

```yaml
container: vllm-worker
image: rocm/vllm:<same-pinned-tag>
devices: ["/dev/kfd", "/dev/dri"]
env:
  ROCR_VISIBLE_DEVICES: "0"             # 7900 XTX is rocm-smi index 0 (verified)
  HSA_OVERRIDE_GFX_VERSION: "11.0.0"     # target gfx1100 precompiled kernels
ports: ["8001:8001"]
ipc: host
command:
  vllm serve <worker-model-repo>
    --served-model-name worker
    --max-model-len 32768
    --gpu-memory-utilization 0.85
    --enable-auto-tool-choice
    --tool-call-parser <parser-for-model>
    --port 8001
notes:
  - Non-thinking mode: force via model chat template / extra
   _body={"chat_template_kwargs": {"enable_thinking": false}} (model-specific).
```

### 4.4 Knowledge base (RAM tier)

| Item | Tech | Config |
|---|---|---|
| Vector DB | **Qdrant** (container, `--memory-limit` set, data dir on `tmpfs`/zram-backed volume for RAM residency) | 8 GB cap, HNSW |
| Embeddings | `bge-m3` or `nomic-embed-text-v1.5` via sentence-transformers **on CPU** (keeps GPUs free), cached to RAM | 1024-d |
| Chunking | 512 tokens, 64 overlap, metadata: `source, mtime, sha256` | — |
| File cache | `/var/lib/metaharness/cache` on `tmpfs` (≤ 32 GB) for sandbox working dirs & LSP outputs | — |

### 4.5 LangGraph harness (host process)

- Python 3.12, package layout (see §7).
- Dependencies: `langgraph`, `langchain-openai` (chat model client pointed at local URLs), `pydantic>=2`, `httpx`, `qdrant-client`, `rich` (CLI UX), `typer` (CLI), `pytest`, `ruff`.
- **All model calls via `ChatOpenAI(base_url=...)`** — `lead → http://127.0.0.1:8000/v1`, `worker → http://127.0.0.1:8001/v1`.
- Toolset exposed to agents:
  - `run_shell(cmd, cwd, timeout)` — **sandboxed**: run inside a disposable `tmux`/`bubblewrap`-isolated shell with `cwd` under `/var/lib/metaharness/sandbox/<task-id>/`; no `sudo`; network optional per-task flag.
  - `read_file`, `write_file`, `list_files` — restricted to sandbox root.
  - `search_knowledge(query, k)` — Qdrant query.
  - `remember(text)` — upsert into Qdrant.
  - `extract_json(text, schema)` — structured extraction via Pydantic.
- Retry/backoff: 3 retries per LLM call, exponential backoff, timeout 120 s.
- State persistence: LangGraph checkpointer (SQLite at `~/.metaharness/state.db`) so a crashed run can resume.
- Observability: LangSmith **disabled** (local-only default); structured JSON logs to `~/.metaharness/logs/`.

### 4.6 CLI

```
metaharness run "task description" [--budget 5] [--verbose] [--no-sandbox]
metaharness serve            # keeps graph state warm / API mode
metaharness models           # health check on both endpoints
metaharness index <path>     # add directory to knowledge base
metaharness status           # GPU / container / RAM-tier status
```

---

## 5. Directory & Repo Layout

```
metaharness/
├── BUILD-SPEC.md                 # this file
├── plan-raw.md
├── README.md
├── pyproject.toml
├── .env.example                  # LEAD_BASE_URL, WORKER_BASE_URL, MODEL names
├── infra/
│   ├── docker-compose.yml        # vLLM lead + worker + qdrant
│   ├── vllm-lead.env
│   ├── vllm-worker.env
│   └── scripts/
│       ├── preflight.sh          # rocm-smi, device perms, disk space
│       └── wait-for-vllm.sh      # poll /v1/models until ready
├── src/metaharness/
│   ├── __init__.py
│   ├── cli.py                    # typer CLI
│   ├── config.py                 # pydantic settings from env
│   ├── graph/
│   │   ├── builder.py            # LangGraph StateGraph assembly
│   │   ├── state.py              # AgentState TypedDict
│   │   └── nodes/
│   │       ├── plan.py
│   │       ├── execute.py
│   │       ├── inspect.py
│   │       ├── extract.py
│   │       └── remember.py
│   ├── agents/
│   │   ├── lead.py               # ChatOpenAI @ :8000, system prompt, thinking knobs
│   │   └── worker.py             # ChatOpenAI @ :8001, non-thinking knobs
│   ├── tools/
│   │   ├── sandbox.py            # bubblewrap/shell isolation
│   │   ├── shell.py
│   │   ├── files.py
│   │   └── knowledge.py          # Qdrant client wrapper
│   └── kb/
│       ├── embedder.py           # CPU sentence-transformers
│       └── indexer.py
├── prompts/
│   ├── lead-system.md
│   ├── worker-system.md
│   └── inspect-system.md
└── tests/
    ├── test_graph_dryrun.py      # fake model endpoints
    ├── test_sandbox.py
    └── test_indexer.py
```

---

## 6. Build Phases & Tasks

### Phase 0 — Preflight ✅ DONE (2026-09-11)
- [x] `rocm-smi`: 3 devices. **GPU[0]=RX 7900 XTX 24 GB (gfx1100), GPU[1]=AI PRO R9700 32 GB (gfx1201), GPU[2]=iGPU (exclude)** — card order is opposite to plan-raw.md assumption; all pinning updated.
- [x] `rocminfo`: gfx1100, gfx1201, gfx1036 (iGPU). Note: R9700 reports **gfx1201**, not gfx1200.
- [x] Permissions: user in `video` + `docker` groups; /dev/kfd, /dev/dri present.
- [x] Docker 29.1.3, daemon running; 168 GB free for images.
- [x] RAM: 151 GB available.
- [x] Report: `infra/preflight-report.txt` — **RESULT: PASS**
- [ ] ⚠ BLOCKER before Phase 1: **ollama/llama-server (PID 286524) holds ~29 GB VRAM across both GPUs** — stop or unload the loaded model before launching vLLM.

### Phase 1 — Inference layer (1–2 days)
1. Pick pinned `rocm/vllm` image tag known-good for gfx1200 + gfx1100 (verify gfx1200 support matrix!).
2. Spike-model selection (CRITICAL): verify final HF repo IDs + tool-calling parsers + thinking toggles for:
   - Lead: Qwen2.5-Coder-32B-AWQ vs 14B-bf16 on R9700 (gfx1201); confirm 128k KV fits.
   - Worker: IBM Granite small (3B/8B) AWQ/bf16 on 7900 XTX (gfx1100); confirm non-thinking flag.
3. Write `infra/docker-compose.yml` with §4.2/§4.3 configs.
4. `curl` health + one `chat/completions` with a **tool-call** request against each endpoint.
5. Bench: tokens/sec per server; record in `infra/bench.txt`.

### Phase 2 — Knowledge tier (½ day)
- [ ] Qdrant container; create collection `metaharness_kb`; index a sample corpus.
- [ ] CPU embedder + indexer; `metaharness index <path>` works; recall sanity check (top-1 hit for a known phrase).

### Phase 3 — Harness core (2–3 days)
- [ ] `config.py`, agents (`lead.py`, `worker.py`) with retries/timeouts.
- [ ] Tools: sandbox (bubblewrap), shell, files, knowledge.
- [ ] Graph: `plan → execute → inspect` with cycle bound 5; checkpointer.
- [ ] CLI `run`, `models`, `status`.

### Phase 4 — Quality & hardening (1–2 days)
- [ ] Unit tests (dry-run graph with stub OpenAI server; sandbox escape checks; indexer).
- [ ] E2E scenario test: "write a Python script that sums 1..10, run it, report output" — must pass fully off-network.
- [ ] Failure injection: kill worker container mid-task → lead must report degraded mode gracefully; resume via checkpoint.
- [ ] `ruff` clean; type-checked (`pyright` or `mypy`).
- [ ] Write `README.md` (quickstart = 3 commands).

### Phase 5 — Optional extensions (backlog)
- [ ] Router node (3B classification) to short-circuit trivial tasks to worker only.
- [ ] Second worker model slot (e.g., dedicated code-review model) if GPU 1 has headroom.
- [ ] MCP server exposing sandbox shell for external clients.
- [ ] Batch "harness mode": run N independent tasks, lead arbitrates.

---

## 7. Configuration Surface (`.env.example`)

```dotenv
LEAD_BASE_URL=http://127.0.0.1:8000/v1
LEAD_MODEL=lead
WORKER_BASE_URL=http://127.0.0.1:8001/v1
WORKER_MODEL=worker
QDRANT_URL=http://127.0.0.1:6333
SANDBOX_ROOT=~/.metaharness/sandbox
# Optional system path: SANDBOX_ROOT=/var/lib/metaharness/sandbox
MAX_ITERATIONS=5
LLM_TIMEOUT_S=120
LLM_RETRIES=3
NETWORK_IN_SANDBOX=0        # 0 = no egress by default
LOG_LEVEL=INFO
```

---

## 8. Acceptance Criteria (Definition of Done)

| # | Criterion | Verified by |
|---|---|---|
| 1 | Both vLLM servers serve on pinned GPUs; `rocm-smi` shows 80/80 % isolation (one card near-idle while other serves) | `metaharness status` |
| 2 | Lead endpoint returns valid **tool calls** and **thinking traces** for a coding prompt | Phase 1 curl test |
| 3 | Worker endpoint returns valid tool calls in **< 500 ms** to first token (p50), non-thinking | bench.txt |
| 4 | E2E coding task (§6 Phase 4) completes with zero external network calls | pytest E2E |
| 5 | Knowledge search: known planted fact retrieved at top-1 within 200 ms | recall test |
| 6 | Crash a container mid-run; next `metaharness run` resumes from checkpoint | failure injection |
| 7 | Full cold start (docker compose up → first successful task) < 15 min, documented in README | timed run |
| 8 | Memory tier (Qdrant + tmpfs caches) ≤ 16 GB of RAM at idle | `metaharness status` |

---

## 9. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| **gfx1201 not fully supported** by stock `rocm/vllm` image (R9700 reports gfx1201, not gfx1200) | Lead server won't start / wrong kernels | `HSA_OVERRIDE_GFX_VERSION=12.0.1` fallback; alternatively run lead model on 7900 XTX and worker on R9700 (swapped roles still work); worst case ollama/SGLang ROCm image |
| 32B-AWQ + 128k KV OOM on 32 GB | OOM crash | 14B-bf16 fallback; or 32B @ 64k ctx; or `--enable-prefix-caching` + lower `gpu-memory-utilization` |
| RDNA 3 bf16 kernel gaps | Worker server slow/fails | Use AWQ int4 worker model; `HSA_OVERRIDE_GFX_VERSION=11.0.0` already set |
| Model names in plan are aspirational/possibly nonexistent | Build blocked on wrong repo | Phase 1 spike treats "exact repos" as TBD requirements; pin verified IDs in `vllm-*.env` |
| Tool-call format mismatch (parser vs model) | Agents silently fail tools | Phase 1 mandatory: tool-call round-trip test per endpoint before graph work |
| Sandboxed shell escape / host damage | Security | bubblewrap ns isolation, no CAPs, read-only host mounts, per-task tmpfs cwd, timeout + OOM kill |
| Runaway agent loops burn GPU | Cost/time | Hard iteration cap (5), per-task token budget, CLI `--budget` |
| Image drift (`:latest`) | Non-reproducible | Pin digest; document in `docker-compose.yml` |

---

## 10. Out of Scope

- Cloud LLM fallbacks, LangSmith/telemetry upload, multi-node cluster, fine-tuning/LoRA, Windows/WSL2 support, training or RLHF.

---

## 11. Open Questions (rolling status, 2026-09-11)

1. **RESOLVED-PARTIAL** — gfx1201 (R9700): no per-chip gfx1201 tag, but an explicit `rocm7.13.0_gfx120X-all` and a generic `rocm7.14.1_rdna` (covers RDNA) both exist. `HSA_OVERRIDE_GFX_VERSION=12.0.1` set defensively; the Option A swap day confirms which actually loads on the R9700.
2. **RESOLVED** — Lead model: `Qwen/Qwen2.5-Coder-32B-Instruct-AWQ` (~19 GB, fits 32 GB R9700). Fallbacks pre-identified (GPTQ-Int4, then `ibm-granite/granite-4.2-8b` bf16). Worker: `ibm-granite/granite-4.2-3b` bf16 on 7900 XTX (24 GB, ample headroom).
3. **OPEN** — Sandboxing: bubblewrap confirmed *working* (`tools/sandbox.py`), but final choice (bwrap vs container-per-task) pending after E2E run.
4. **CRITICAL NEW CONSTRAINT** — The interactive agent (pi) itself runs on local ollama (model `qwen38-deepcontext`, ~29 GB, split across both GPUs). **Stopping ollama disables the agent doing the build.** Hence the sequenced plan:
   - **Option B (now):** ollama pinned to the R9700, worker vLLM on the freed 7900 XTX, lead temporarily served from ollama's OpenAI-compatible `/v1` (:11434). No agent downtime.
   - **Option A (later, `PLAN-A.md`):** ollama stopped, full 2-card vLLM stack up, then re-point pi at the new lead (dogfooding). Needs an explicit maintenance window.

   See `ROLLBACK-B.txt` for safe ollama re-pin rollback, `PLAN-A.md` for the full Option A runbook.
