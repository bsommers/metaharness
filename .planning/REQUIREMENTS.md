# Requirements: metaharness

**Defined:** 2026-09-13
**Core Value:** Zero-cloud, high-throughput local multi-agent code execution and synthesis without GPU memory contention or inter-card microarchitecture incompatibility crashes.

## v1 Requirements

### Infrastructure & Inference (INFRA)

- [x] **INFRA-01**: Host preflight verifies AMD ROCm devices, architecture strings (gfx1100, gfx1201), Docker daemon, and permissions.
- [ ] **INFRA-02**: vLLM worker container boots on GPU 0 (RX 7900 XTX) serving `ibm-granite/granite-4.2-3b` on port 8001 with `--enforce-eager`.
- [ ] **INFRA-03**: vLLM lead container boots on GPU 1 (Radeon AI PRO R9700) serving `Qwen/Qwen2.5-Coder-32B-Instruct-AWQ` on port 8000 with `--enforce-eager`.
- [ ] **INFRA-04**: Both vLLM instances expose OpenAI-compatible `/v1/models` and `/v1/chat/completions` endpoints with functional tool-call parsers.

### Knowledge Base & Embeddings (KB)

- [ ] **KB-01**: Qdrant container launches on port 6333 with persistent RAM-backed/filesystem volume storage.
- [ ] **KB-02**: CPU-based SentenceTransformer embedder (`BAAI/bge-m3`) encodes document chunks without allocating GPU memory.
- [ ] **KB-03**: Indexer splits files into chunks with configurable character overlap and writes vector points with source metadata into Qdrant.
- [ ] **KB-04**: Knowledge query function retrieves top-k semantic matches within 200 ms with cosine similarity scoring.

### Agent Orchestration & Graph (HARNESS)

- [x] **HARNESS-01**: `AgentState` schema tracks task description, plan steps, current step index, step results, execution iterations, and terminal status.
- [x] **HARNESS-02**: LangGraph `StateGraph` compiles with entrypoint `plan`, linear transition to `execute`, inspection step, and conditional routing.
- [ ] **HARNESS-03**: Lead agent node generates structured multi-step execution plans using system prompt instructions.
- [ ] **HARNESS-04**: Worker agent node executes single step actions using native tool calling and returns verbatim output.
- [ ] **HARNESS-05**: Inspect node evaluates worker output, emitting `DONE`, `NEXT`, `RETRY`, or `FAILED` decisions with cycle count enforcement (max 5).
- [x] **HARNESS-06**: Graph state persists to SQLite checkpointer (`state.db`) allowing interrupted run resumption via thread ID.

### Sandboxing & Tooling (TOOLS)

- [x] **TOOLS-01**: `run_shell_sandboxed` executes shell commands in isolated task directory using bubblewrap (`bwrap`) with network isolation.
- [x] **TOOLS-02**: Sandbox falls back gracefully to plain bash with explicit `[sandbox: DEGRADED]` banner when `bwrap` is unavailable.
- [x] **TOOLS-03**: File manipulation tools (`write_file`, `read_file`, `list_files`) restrict access strictly within task sandbox directory, blocking path escapes (`../`).
- [ ] **TOOLS-04**: Knowledge search tool integrates directly into agent execution loop for context augmentation.

### Command Line Interface (CLI)

- [x] **CLI-01**: `metaharness run "<task>"` executes multi-agent loop with configurable iteration budget, verbose streaming, and checkpoint thread options.
- [x] **CLI-02**: `metaharness models` performs live health check against both lead (`:8000`) and worker (`:8001`) endpoints.
- [x] **CLI-03**: `metaharness status` reports GPU memory usage, VRAM process ownership, endpoint health, and Qdrant collection status.
- [x] **CLI-04**: `metaharness index <path>` indexes a directory into the Qdrant knowledge base via CLI.

### Quality Assurance & Verification (QA)

- [x] **QA-01**: Unit tests verify graph routing logic, state transitions, inspection verdicts, and action parser with stubbed LLM invocations.
- [x] **QA-02**: Sandbox unit tests verify command execution and assert that directory traversal attacks raise `PermissionError`.
- [x] **QA-03**: Indexer unit tests verify text chunking boundaries and overlap handling.
- [x] **QA-04**: End-to-end integration test runs an offline coding task ("write python script to sum 1..10, execute it, report result") with zero external network egress.
- [x] **QA-05**: Failure injection test validates graceful degradation and state recovery when worker container is stopped mid-task.
- [x] **QA-06**: Codebase passes static linting (`ruff check`) and strict type checks (`mypy`).

## v2 Requirements

### Extensions & Dogfooding (EXT)

- **EXT-01**: Router node on worker GPU classifies task complexity to short-circuit trivial single-step tasks directly to the worker.
- **EXT-02**: Secondary worker model slot deployed for specialized code review or linting.
- **EXT-03**: Model Context Protocol (MCP) server exposing metaharness sandbox shell and agent tools to external clients.
- **EXT-04**: Batch harness runner supporting parallel execution of N independent benchmark tasks.
- **EXT-05**: Full dogfooding cutover via `provider-swap.sh` directing local coding assistant sessions to metaharness lead endpoint.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Cross-GPU Tensor Parallelism (`--tensor-parallel-size 2`) | Incompatible AMD GPU microarchitectures (gfx1201 vs gfx1100) crash ROCm compiler |
| External Cloud LLM Fallback APIs | Violates strict local-only, zero-data-leakage core requirement |
| Remote LangSmith / Cloud Telemetry | Metaharness requires air-gapped local execution; state lives in local SQLite |
| Windows / WSL2 Host Support | Development and hardware binding targeted exclusively at native Linux/Ubuntu ROCm |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01 | Phase 0 (Preflight) | Complete |
| INFRA-02 | Phase 1 (Inference Layer) | Pending |
| INFRA-03 | Phase 1 (Inference Layer) | Pending |
| INFRA-04 | Phase 1 (Inference Layer) | Pending |
| KB-01 | Phase 2 (Knowledge Tier) | Pending |
| KB-02 | Phase 2 (Knowledge Tier) | Pending |
| KB-03 | Phase 2 (Knowledge Tier) | Pending |
| KB-04 | Phase 2 (Knowledge Tier) | Pending |
| HARNESS-01 | Phase 3 (Harness Core) | Complete |
| HARNESS-02 | Phase 3 (Harness Core) | Complete |
| HARNESS-03 | Phase 3 (Harness Core) | In Progress |
| HARNESS-04 | Phase 3 (Harness Core) | In Progress |
| HARNESS-05 | Phase 3 (Harness Core) | In Progress |
| HARNESS-06 | Phase 3 (Harness Core) | Complete |
| TOOLS-01 | Phase 3 (Harness Core) | Complete |
| TOOLS-02 | Phase 3 (Harness Core) | Complete |
| TOOLS-03 | Phase 3 (Harness Core) | Complete |
| TOOLS-04 | Phase 3 (Harness Core) | In Progress |
| CLI-01 | Phase 3 (Harness Core) | Complete |
| CLI-02 | Phase 3 (Harness Core) | Complete |
| CLI-03 | Phase 3 (Harness Core) | Complete |
| CLI-04 | Phase 3 (Harness Core) | Complete |
| QA-01 | Phase 3 (Harness Core) | Complete |
| QA-02 | Phase 3 (Harness Core) | Complete |
| QA-03 | Phase 3 (Harness Core) | Complete |
| QA-04 | Phase 4 (E2E & Hardening) | Complete |
| QA-05 | Phase 4 (E2E & Hardening) | Complete |
| QA-06 | Phase 4 (E2E & Hardening) | Complete |

**Coverage:**
- v1 requirements: 26 total
- Mapped to phases: 26
- Unmapped: 0 ✓

---
*Requirements defined: 2026-09-13*
*Last updated: 2026-09-13 after initial openGSD scaffold*
