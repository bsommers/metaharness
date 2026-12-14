# Codebase Concerns & Technical Debt

**Analysis Date:** 2026-09-13

## Critical Hardware & Runtime Concerns

### 1. Active Ollama VRAM Contention
- **Context**: The active development agent (`pi`) may be running on a local Ollama instance serving `qwen38-deepcontext` (29.3 GB model) spread across both GPUs.
- **Risk**: Launching both vLLM containers simultaneously without re-pinning or stopping Ollama will cause Out-Of-Memory (OOM) allocation failures and abort active assistant sessions.
- **Mitigation**: Execute Option B (run worker with low VRAM allocation on GPU 0 while preserving Ollama on GPU 1) until an explicit maintenance window permits full cutover via `PLAN-A.md`.

### 2. vLLM ROCm Eager Execution Requirement
- **Context**: vLLM 0.23 inductor compilation on ROCm RDNA kernels fails during engine core initialization with `EngineCore: No CUDA GPUs`.
- **Risk**: Omitting `--enforce-eager` in container startup flags results in immediate container crashes.
- **Mitigation**: `--enforce-eager` is hard-coded in `infra/docker-compose.yml` for all services.

### 3. GPU Microarchitecture Disparity
- **Context**: GPU 1 is `gfx1201` (RDNA 4.1) and GPU 0 is `gfx1100` (RDNA 3).
- **Risk**: Attempting cross-GPU tensor parallelism (`TP=2`) or shared NCCL memory will cause kernel synchronization crashes.
- **Mitigation**: Architectural invariant: strictly independent containers communicating over local HTTP REST.

## Codebase & Architectural Debt

### 1. Action Block Regex Parsing in Graph Nodes
- **Context**: `src/metaharness/graph/nodes.py` uses `parse_action()` with regular expressions searching for ```` ```json ```` blocks.
- **Risk**: Models may output malformed JSON, conversational preambles, or unescaped characters, leading to unhandled parsing failures.
- **Mitigation**: Phase 3 Plan 03-02 upgrades the worker node to use native OpenAI function/tool calling (`tools` parameter) and Pydantic schemas.

### 2. Heuristic Step Splitting in Plan Node
- **Context**: `plan()` in `src/metaharness/graph/nodes.py` splits plan steps by newline and bullet characters (`ln.strip("- •\t ")`).
- **Risk**: Explanatory paragraphs or code snippets in the Lead's response can be mistakenly parsed as execution steps.
- **Mitigation**: Refactor `plan()` to use Pydantic structured output specifying `class Plan(BaseModel): steps: list[str]`.

### 3. Sandboxing Fallback Mode
- **Context**: If `bwrap` is missing or fails unprivileged user namespace creation, `tools/sandbox.py` falls back to host bash in the sandbox directory.
- **Risk**: Degraded mode runs without filesystem or network sandboxing.
- **Mitigation**: Ensure `bwrap` is verified in preflight and add CI/CD containerized sandbox tests.

---
*Concerns documented: 2026-09-13*
