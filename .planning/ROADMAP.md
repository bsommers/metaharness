# Roadmap: metaharness

## Overview

Build a production-grade, air-gapped local multi-agent LLM harness on dual AMD GPUs (Radeon AI PRO R9700 32GB + RX 7900 XTX 24GB). The development follows a phased progression: hardware preflight → vLLM inference container deployment → Qdrant vector knowledge tier → LangGraph core agent orchestration & native tool-calling → offline E2E verification & failure injection → dogfooding and optional extensions.

## Phases

- [x] **Phase 0: Preflight & Hardware Binding** - Confirm ROCm devices, microarchitecture IDs, permissions, docker daemon, and RAM budget.
- [x] **Phase 1: Inference Layer Deployment** - Launch pinned vLLM containers on dual GPUs with `--enforce-eager` and tool-call parsers.
- [x] **Phase 2: Knowledge Base Tier** - Stand up Qdrant container, CPU SentenceTransformer embedder, and directory indexer.
- [x] **Phase 3: Agent Tooling & Structured Output** - Upgrade agent nodes to native tool calling, Pydantic schemas, and knowledge retrieval.
- [x] **Phase 4: Quality, E2E Verification & Resiliency** - Execute full offline coding task test, container failure injection, and static typing/linting.
- [x] **Phase 5: Dogfooding & System Extensions** - Switch interactive coding assistant to local lead endpoint; add router node and MCP server.

## Phase Details

### Phase 0: Preflight & Hardware Binding
**Goal**: Verify all physical and container infrastructure prerequisites on the host machine.
**Depends on**: Nothing
**Requirements**: [INFRA-01]
**Success Criteria**:
  1. `rocm-smi` and `rocminfo` identify GPU 0 (RX 7900 XTX, gfx1100) and GPU 1 (AI PRO R9700, gfx1201).
  2. User has access to `/dev/kfd` and `/dev/dri` via `video` group.
  3. Docker daemon is active and storage space exceeds 150 GB for vLLM images.
  4. System RAM has ≥ 16 GB available for knowledge base tier.
**Plans**: 1 plan

Plans:
- [x] 00-01: Run `preflight.sh` and output verified `infra/preflight-report.txt` (PASS).

---

### Phase 1: Inference Layer Deployment
**Goal**: Deploy and validate independent vLLM servers pinned to each discrete GPU.
**Depends on**: Phase 0
**Requirements**: [INFRA-02, INFRA-03, INFRA-04]
**Success Criteria**:
  1. Worker container (`mh-worker`) serves `ibm-granite/granite-4.2-3b` on `:8001` pinned to GPU 0 (`HIP_VISIBLE_DEVICES=0`).
  2. Lead container (`mh-lead`) serves `Qwen/Qwen2.5-Coder-32B-Instruct-AWQ` on `:8000` pinned to GPU 1 (`HIP_VISIBLE_DEVICES=1`).
  3. Both endpoints pass health checks via `metaharness models` and respond to curl tool-call queries in < 500 ms (TTFT worker).
  4. `rocm-smi` confirms VRAM isolation between cards during load tests.
**Plans**: 2 plans

Plans:
- [x] 01-01: Deploy worker vLLM container on GPU 0 and verify health and tool-calling (Option B phase).
- [x] 01-02: Deploy lead vLLM container on GPU 1 and benchmark inference throughput on dual cards (Option A swap).

---

### Phase 2: Knowledge Base Tier
**Goal**: Provide fast, local, RAM-resident vector storage and retrieval for agent context.
**Depends on**: Phase 0
**Requirements**: [KB-01, KB-02, KB-03, KB-04]
**Success Criteria**:
  1. Qdrant container runs on `:6333` with data volume persistence.
  2. CPU SentenceTransformer embedder (`BAAI/bge-m3`) runs offline without touching GPU memory.
  3. `metaharness index <path>` successfully indexes markdown/code files into `metaharness_kb`.
  4. Known query retrieves top-1 planted fact within 200 ms.
**Plans**: 1 plan

Plans:
- [x] 02-01: Stand up Qdrant container, test CPU embedding pipeline, and verify indexing/search recall.

---

### Phase 3: Agent Tooling & Structured Output
**Goal**: Harden LangGraph orchestration nodes with native tool-calling and robust state management.
**Depends on**: Phase 1, Phase 2
**Requirements**: [HARNESS-01, HARNESS-02, HARNESS-03, HARNESS-04, HARNESS-05, HARNESS-06, TOOLS-01, TOOLS-02, TOOLS-03, TOOLS-04, CLI-01, CLI-02, CLI-03, CLI-04, QA-01, QA-02, QA-03]
**Success Criteria**:
  1. Lead agent emits structured, valid execution steps parsed without brittle markdown regex.
  2. Worker agent uses model-native tool calling parameters for `run_shell`, `write_file`, `read_file`, `list_files`, and `search_knowledge`.
  3. Inspect node reliably handles `DONE`, `NEXT`, `RETRY`, and `FAILED` verdicts with max 5 loop iterations.
  4. Interrupted agent runs resume cleanly from SQLite checkpoint via `--thread <id>`.
**Plans**: 2 plans

Plans:
- [x] 03-01: Build core LangGraph graph, sandbox tools, CLI commands, and dryrun test suite.
- [x] 03-02: Upgrade node handlers to native tool-calling protocol, Pydantic action schemas, and knowledge retrieval integration.

---

### Phase 4: Quality, E2E Verification & Resiliency
**Goal**: Validate full system functionality off-network, under failure conditions, and with strict code quality gates.
**Depends on**: Phase 3
**Requirements**: [QA-04, QA-05, QA-06]
**Success Criteria**:
  1. Offline E2E task ("calculate sum of 1..10 in python") executes through plan → execute → inspect loop without external network access.
  2. Stopping a worker container mid-task triggers graceful degradation and resume capability from checkpoint.
  3. All code passes `ruff check`, `ruff format --check`, and `mypy` static type checking.
  4. Full cold start documented and repeatable in under 15 minutes.
**Plans**: 2 plans

Plans:
- [x] 04-01: Implement offline E2E integration test and failure injection test suite.
- [x] 04-02: Run full codebase linting, type-checking pass, and update developer documentation.

---

### Phase 5: Dogfooding & System Extensions
**Goal**: Expand harness capabilities with routing, MCP tooling, and interactive assistant cutover.
**Depends on**: Phase 4
**Requirements**: [v2 Requirements: EXT-01, EXT-02, EXT-03, EXT-04, EXT-05]
**Success Criteria**:
  1. Interactive agent config switched to metaharness lead endpoint via `provider-swap.sh`.
  2. Fast router node operational on worker GPU for single-turn task bypass.
  3. Metaharness tools exposed over standard MCP server protocol.
**Plans**: 2 plans

Plans:
- [x] 05-01: Execute Option A dogfooding provider swap and verify interactive assistant performance. (2026-12-20: lead `qwen25_coder` tool parser; pi on lead, fib task ran with write+bash tools in 51 s)
- [x] 05-02: Implement router node classification and MCP tool server interface. (2026-12-20: worker router 15/16 on probe set, direct path ~3 s; `metaharness mcp` stdio server with 6 tools)

## Progress

**Execution Order:**
Phases execute in numeric order: 0 → 1 → 2 → 3 → 4 → 5

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 0. Preflight & Hardware Binding | 1/1 | Complete | 2026-09-11 |
| 1. Inference Layer Deployment | 2/2 | Complete (Mode A live) | 2026-12-19 |
| 2. Knowledge Base Tier | 1/1 | Complete | 2026-12-15 |
| 3. Agent Tooling & Structured Output | 2/2 | Complete | 2026-12-16 |
| 4. Quality, E2E Verification & Resiliency | 2/2 | Complete | 2026-12-16 |
| 5. Dogfooding & System Extensions | 2/2 | Complete | 2026-12-20 |
