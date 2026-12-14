# Architecture

**Analysis Date:** 2026-09-13

## Pattern Overview

**Overall:** Air-gapped Heterogeneous Multi-Agent Orchestrator with Stateful Cyclic Graph Execution.

**Key Characteristics:**
- **Heterogeneous Dual-Compute Binding**: Asymmetrical GPU allocation mapping large reasoning models to high-capacity workstation silicon (`gfx1201`) and fast tool callers to secondary gaming silicon (`gfx1100`).
- **REST-Decoupled Inference**: Zero shared CUDA/HIP memory or tensor parallelism between GPUs; all inter-model coordination occurs via standard OpenAI-compatible HTTP endpoints.
- **Stateful Cyclic Graph**: LangGraph `StateGraph` executing a plan → execute → inspect feedback loop with SQLite state checkpointing.
- **Defense-in-Depth Sandboxing**: Disposable subshell execution restricted to dedicated per-task directories via bubblewrap user namespaces (`bwrap`) with network isolation.
- **RAM-Offloaded Knowledge Base**: CPU-bound sentence embedding model and RAM-resident Qdrant vector database preserving 100% of GPU VRAM for model weights and KV caches.

## Layers

```
┌─────────────────────────────────────────────────────────────┐
│                       CLI Layer                             │
│       `metaharness run | models | status | index`           │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                  Orchestration Graph Layer                  │
│       `StateGraph` (plan → execute → inspect → retry)       │
│       Checkpointer: `SqliteSaver` (~/.metaharness/state.db) │
└──────────────┬───────────────────────────────┬──────────────┘
               │                               │
┌──────────────▼──────────────┐ ┌──────────────▼──────────────┐
│         Agent Layer         │ │          Tool Layer         │
│  - `lead_agent` (:8000/v1)  │ │  - `sandbox.py` (bwrap)     │
│  - `worker_agent` (:8001/v1)│ │  - `files.py` (path bounds) │
└──────────────┬──────────────┘ │  - `knowledge.py` (Qdrant)  │
               │                └──────────────┬──────────────┘
┌──────────────▼──────────────┐                │
│       Inference Layer       │ ┌──────────────▼──────────────┐
│  - mh-lead (GPU 1 / R9700)  │ │      Knowledge Base Tier    │
│  - mh-worker (GPU 0 / XTX)  │ │  - `embedder.py` (CPU BGE)  │
└─────────────────────────────┘ │  - `indexer.py` (Chunker)   │
                                │  - Qdrant container (:6333) │
                                └─────────────────────────────┘
```

### 1. CLI Layer (`src/metaharness/cli.py`)
- **Purpose**: Expose user commands for task execution, service diagnostics, hardware monitoring, and document indexing.
- **Dependencies**: `typer`, `rich`, `metaharness.config`, `metaharness.graph`, `metaharness.kb`.
- **Key Commands**: `run`, `models`, `status`, `index`.

### 2. Graph & Orchestration Layer (`src/metaharness/graph/`)
- **Purpose**: Manage task workflow, step routing, iteration budgets, and checkpoint resumption.
- **Modules**:
  - `builder.py`: Compiles `StateGraph(AgentState)` with entrypoint `plan`, links to `execute`, routes via `inspect`, and attaches `SqliteSaver`.
  - `nodes.py`: Core node step functions: `plan(state)`, `execute(state)`, `inspect(state)`, and `route_after_inspect(state)`.
  - `state.py`: `AgentState` TypedDict definition.

### 3. Agent Layer (`src/metaharness/agents/`)
- **Purpose**: Provide configured `ChatOpenAI` client instances targeted at specific GPU endpoints with dedicated system prompts and generation parameters.
- **Modules**:
  - `lead.py`: Instantiates client for `:8000/v1` (`lead_model`, temp 0.2, max 8192 tokens) using `prompts/lead-system.md`.
  - `worker.py`: Instantiates client for `:8001/v1` (`worker_model`, temp 0.0, max 2048 tokens) using `prompts/worker-system.md`.

### 4. Tool & Sandboxing Layer (`src/metaharness/tools/`)
- **Purpose**: Safe tool execution preventing host damage or path escape.
- **Modules**:
  - `sandbox.py`: Enforces bubblewrap (`bwrap`) isolation with `--unshare-net`, `--unshare-pid`, `--ro-bind / /`, and per-task directory mounting. Detects absence/unprivileged environments and falls back to plain bash with a `DEGRADED` status indicator.
  - `files.py`: Provides `write_file`, `read_file`, and `list_files` with strict sandbox root resolution and path escape checking (`PermissionError` on traversal).
  - `knowledge.py`: Qdrant vector retrieval interface querying the `metaharness_kb` collection.

### 5. Knowledge Base Tier (`src/metaharness/kb/`)
- **Purpose**: Local document indexing and semantic embeddings without consuming GPU VRAM.
- **Modules**:
  - `embedder.py`: Singleton wrapper around CPU-bound `SentenceTransformer("BAAI/bge-m3")`.
  - `indexer.py`: Sliding-window text chunker (1500 characters, 200 character overlap) and deterministic UUID point upsert to Qdrant.

## Data Flow

### Task Execution Lifecycle (`metaharness run "<task>"`)

1. **Invocation**: User invokes CLI `run()`; `Settings` are loaded from environment / `.env`.
2. **Graph Assembly**: `build_graph()` constructs the state machine and connects SQLite checkpointer at `~/.metaharness/state.db`.
3. **Plan Node (`plan`)**:
   - `lead_agent` (:8000) receives task description and `lead-system.md`.
   - Generates 1–5 ordered execution steps.
   - State initialized with `{"plan": steps, "current_step": 0, "iterations": 0}`.
4. **Execute Node (`execute`)**:
   - `worker_agent` (:8001) receives the step description and tool schema instructions.
   - Worker returns action block (e.g. `run_shell`, `write_file`, `search_knowledge`).
   - Action parsed and executed in sandbox (`/var/lib/metaharness/sandbox/<task_id>/`).
   - Result captured in state `step_result`.
5. **Inspect Node (`inspect`)**:
   - `lead_agent` (:8000) reviews worker output against task requirements.
   - Issues verdict: `DONE`, `NEXT`, `RETRY`, or `FAILED`.
   - Increments iteration counter.
6. **Routing (`route_after_inspect`)**:
   - If `DONE` or max iterations reached → transition to `END`.
   - If `NEXT` or `RETRY` → transition back to `execute`.
7. **Finalization**: Final output and created sandbox artifacts printed to console.

## Key Abstractions

- **`AgentState`**: Central dictionary schema flowing through all LangGraph nodes tracking task metadata, messages, plan steps, and iteration counters.
- **`Settings`**: Pydantic BaseSettings singleton loading configuration from environment variables and `.env`.
- **`run_shell_sandboxed`**: bwrap wrapper ensuring hermetic, network-isolated shell operations.

## Entry Points

- **CLI (`src/metaharness/cli.py`)**: Entry point registered via `pyproject.toml` console script `metaharness = "metaharness.cli:app"`.
- **Library API (`src/metaharness/graph/builder.py`)**: `run_task(task, thread_id, verbose)` for programmatic orchestration.

## Error Handling & Resiliency

- **Tool Execution Exceptions**: Caught inside `execute()` node and formatted as structured error messages to the Lead rather than terminating the LangGraph process.
- **Inference Timeouts & Retries**: `ChatOpenAI` configured with 120s timeout and 3 exponential backoff retries.
- **Degraded Sandbox Detection**: Non-functional `bwrap` environments log a prominent `[sandbox: DEGRADED]` banner.
- **Runaway Loop Mitigation**: Hard cap on execution cycles enforced by `MAX_ITERATIONS` (default 5).

---
*Architecture analysis: 2026-09-13*
