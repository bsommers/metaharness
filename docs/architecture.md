# Architecture

[← Back to Project README](../README.md)

## System Overview

metaharness is a **local multi-agent control loop**: a lead model plans and reviews; a worker model emits tool actions; tools run inside a sandbox; optional retrieval comes from Qdrant. The control plane is LangGraph; the data plane is loopback HTTP to OpenAI-compatible servers.

![Architecture overview](assets/examples/architecture-overview.svg)

### Top-level

```
          ┌──────────────────────── metaharness ────────────────────────┐
  task    │  ┌────────┐   ┌─────────────┐   ┌────────────────────┐     │  answer
 ────────►│  │  CLI   │──►│  LangGraph  │──►│  Tools + sandbox   │─────│────────►
          │  └────────┘   │ plan/exec/  │   │  files · shell · KB│     │
          │               │ inspect     │   └─────────┬──────────┘     │
          │               └──────┬──────┘             │                │
          └──────────────────────┼────────────────────┼────────────────┘
                                 │                    │
                    ╔════════════▼══════╗   ╔═════════▼═════════╗
                    ║ Lead endpoint     ║   ║ Worker endpoint   ║
                    ║ :8000 or :11434   ║   ║ :8001             ║
                    ╚═══════════════════╝   ╚═══════════════════╝
                                 │
                    ╔════════════▼══════╗
                    ║ Qdrant (optional) ║
                    ║ :6333             ║
                    ╚═══════════════════╝
```

---

## Component Map

### CLI (`src/metaharness/cli.py`)

**Responsibility**: Typer surface for `run`, `models`, `status`, `index`.  
**Interfaces**: `metaharness run TASK [--budget N] [--thread ID] [--verbose]`  
**Dependencies**: `config`, `graph.run_task`, `kb.index_path`, httpx, rocm-smi (status only)

### Config (`src/metaharness/config.py`)

**Responsibility**: Env-driven `Settings` with portable path defaults under `~/.metaharness`.  
**Interfaces**: `get_settings()` (process cache); `~` expansion on `sandbox_root` / `state_db`.

### Agents (`src/metaharness/agents/`)

| Module | Role |
|--------|------|
| `lead.py` | `ChatOpenAI` to lead base URL; loads `prompts/lead-system.md` from repo root |
| `worker.py` | `ChatOpenAI` + `bind_tools`; `worker_agent_with_tools()` is the execute primary |

### Graph (`src/metaharness/graph/`)

| Module | Role |
|--------|------|
| `state.py` | `AgentState` TypedDict (task, plan, step_result, artifacts, status, …) |
| `actions.py` | Pydantic `ToolName`, arg models, `Action`, verdict literals |
| `nodes.py` | `plan`, `execute`, `inspect`, `resolve_action`, routing |
| `builder.py` | StateGraph compile + process-lifetime SQLite checkpointer |

### Tools (`src/metaharness/tools/`)

| Module | Role |
|--------|------|
| `sandbox.py` | `bwrap` when possible; PATH injects host `python3`; per-task dir |
| `files.py` | Read/write/list confined to `SANDBOX_ROOT/<task_id>/` |
| `knowledge.py` | Qdrant search; soft-fail string on connection errors |
| `shell.py` | Non-sandboxed helper — **not** exposed to agents |

### KB (`src/metaharness/kb/`)

Embedder dimension follows the loaded model; indexer applies file/char/byte caps and skips binaries/symlinks.

---

## Data Flow

### Primary: `metaharness run`

```mermaid
sequenceDiagram
    participant U as User CLI
    participant G as LangGraph
    participant L as Lead endpoint
    participant W as Worker endpoint
    participant S as Sandbox tools
    U->>G: run(task, thread_id)
    G->>L: plan(task)
    L-->>G: steps[]
    loop until DONE/FAILED or budget
        G->>W: execute(current step)
        W-->>G: tool action
        G->>S: run_shell / files / KB
        S-->>G: step_result
        G->>L: inspect(result)
        L-->>G: DONE / NEXT / RETRY / FAILED
    end
    G-->>U: final_answer + status
```

1. **plan** — lead returns ordered steps (JSON list or numbered markdown sections).
2. **execute** — worker emits native `tool_calls` or a fenced JSON action; node dispatches tools with `task_id` from `thread_id`.
3. **inspect** — lead returns a verdict; `RETRY`/`NEXT` that would exceed `max_iterations` become `failed`.

### State machine

```mermaid
stateDiagram-v2
    [*] --> running: run_task
    running --> running: NEXT / RETRY (budget left)
    running --> done: DONE
    running --> failed: FAILED or budget exhausted
    done --> [*]
    failed --> [*]
```

---

## Dependency Graph

```mermaid
graph TD
    CLI[cli.py] --> CFG[config.Settings]
    CLI --> GR[graph.builder]
    GR --> ND[graph.nodes]
    ND --> LEAD[agents.lead]
    ND --> WORK[agents.worker]
    ND --> TOOLS[tools.*]
    TOOLS --> CFG
    LEAD --> CFG
    WORK --> CFG
    CLI --> KB[kb.indexer]
    KB --> QD[(Qdrant)]
    LEAD --> HTTP1[[Lead HTTP]]
    WORK --> HTTP2[[Worker HTTP]]
```

---

## Key Design Decisions

### One server per GPU (no cross-GPU TP)

**Context**: GPUs differ in ISA (e.g. gfx1100 vs gfx1201).  
**Decision**: Separate containers/processes; map via `HIP_VISIBLE_DEVICES`.  
**Consequence**: Simpler ops; cannot shard one giant model across both cards.

### Persistent SQLite checkpointer

**Context**: `SqliteSaver.from_conn_string` yields a context manager; exiting closes the DB.  
**Decision**: Process-lifetime `sqlite3.connect` map in `builder.py`.  
**Consequence**: `--thread` resume works within a process; connections are not closed eagerly.

### Portable runtime paths

**Context**: Absolute `/var/lib/...` defaults need root and leak host layout assumptions.  
**Decision**: Defaults under `~/.metaharness`; env may override (including `./data/sandbox`).  
**Consequence**: Fresh clones work without sudo; operators can still choose a system path.

### Soft KB failures

**Context**: Qdrant may be down during Mode B smoke tests.  
**Decision**: `search_knowledge` returns an error string instead of raising.  
**Consequence**: Graph continues; lead can adapt.

### Soft worker / endpoint failures

**Context**: Stopping `mh-worker` mid-task must not tear down the LangGraph process.  
**Decision**: `execute` catches worker invoke errors, sets `status=degraded` and an `ERROR: worker unavailable…` `step_result`; lead may `RETRY`. `run_task(..., resume=True)` continues from the SQLite checkpoint (`None` input).  
**Consequence**: Offline QA-05 covers bounce + interrupt/resume; live ops use the same thread id after bringing the container back.

---

## Security Boundaries

| Boundary | Control |
|----------|---------|
| Model traffic | Loopback URLs by default; no vendor telemetry in app code |
| Secrets | `.env` gitignored; `OPENAI_API_KEY=local` placeholder only |
| Tool FS | Resolve under sandbox root; escape → error string |
| Tool network | `bwrap --unshare-net` when available; `NETWORK_IN_SANDBOX=0` |
| Prompt path | Resolved from package location → repo `prompts/`, not absolute home paths |

---

## Known Limitations

- Mode A lead (Qwen2.5-Coder-32B-AWQ, eager, `--gpu-memory-utilization 0.90`) needs GPU 1 free of other VRAM users; an idle Ollama with no loaded model is fine, a loaded one is not. Measured single-stream decode is about 14 tok/s (worker about 100 tok/s).
- Qwen2.5-Coder often writes tool calls as bare or fenced JSON instead of `<tool_call>` tags, which vLLM's `hermes` parser misses. The lead loads the `qwen25_coder` parser plugin (`infra/vllm/qwen25_coder_tool_parser.py`) instead, so OpenAI clients such as pi get real `tool_calls`. When streaming, each call arrives whole in one chunk. If a stream is cut off by `max_tokens`, text that might have been the start of a tool call is not sent.
- `execute` invokes `worker_agent_with_tools()` (native `tool_calls` primary); JSON action blocks remain a text fallback via `resolve_action`.
- Sandbox degrades to plain bash if `bwrap` / unprivileged namespaces are unavailable.
- Hardware table in older README/spec text describes one verified host; treat `.env` as authoritative.
