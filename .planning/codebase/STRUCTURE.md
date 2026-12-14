# Codebase Structure

**Analysis Date:** 2026-09-13

## Directory Layout

```
/home/bill/src/ai/metaharness/
├── .planning/                  # OpenGSD planning artifacts, state, and codebase intel
│   ├── codebase/               # Architectural and codebase documentation
│   │   ├── ARCHITECTURE.md
│   │   ├── CONCERNS.md
│   │   ├── CONVENTIONS.md
│   │   ├── INTEGRATIONS.md
│   │   ├── STACK.md
│   │   ├── STRUCTURE.md
│   │   └── TESTING.md
│   ├── config.json             # OpenGSD configuration
│   ├── PROJECT.md              # Project mission, requirements, context, and key decisions
│   ├── REQUIREMENTS.md         # Full requirement matrix and phase traceability
│   ├── ROADMAP.md              # Milestone phases and execution plan
│   └── STATE.md                # Living project state and velocity tracker
├── infra/                      # Container definitions, hardware scripts, and bench logs
│   ├── docker-compose.yml      # vLLM lead, worker, and Qdrant container topology
│   ├── preflight-report.txt    # Phase 0 hardware binding verification report
│   └── scripts/
│       ├── preflight.sh        # Hardware and environment verification script
│       ├── provider-swap.sh    # Script to re-point interactive assistant provider
│       └── wait-for-vllm.sh    # Polling utility for vLLM ready endpoints
├── prompts/                    # System prompt templates for agent personas
│   ├── lead-system.md          # Lead Engineer reasoning, planning, and inspection instructions
│   └── worker-system.md        # Worker execution and tool-calling instructions
├── src/
│   └── metaharness/            # Main Python application package
│       ├── __init__.py         # Package version and export definitions
│       ├── cli.py              # Typer CLI entrypoint (`run`, `models`, `status`, `index`)
│       ├── config.py           # Pydantic settings loading from env and `.env`
│       ├── agents/             # Agent model client factories and prompt bindings
│       │   ├── __init__.py
│       │   ├── lead.py         # Lead agent client targeted at :8000/v1
│       │   └── worker.py       # Worker agent client targeted at :8001/v1
│       ├── graph/              # LangGraph state machine assembly and node logic
│       │   ├── __init__.py     # Exports `build_graph` and `run_task`
│       │   ├── builder.py      # StateGraph compilation and SQLite checkpoint wiring
│       │   ├── nodes.py        # Plan, execute, inspect, and conditional routing logic
│       │   └── state.py        # AgentState TypedDict schema definition
│       ├── kb/                 # Knowledge base embedding and document indexing
│       │   ├── __init__.py     # Exports `index_path`
│       │   ├── embedder.py     # CPU-bound SentenceTransformer model singleton
│       │   └── indexer.py      # Text chunking, overlap, and Qdrant upsert logic
│       └── tools/              # Agent tooling implementations
│           ├── __init__.py
│           ├── files.py        # Safe sandbox filesystem tools (read, write, list)
│           ├── knowledge.py    # Qdrant client queries and additions
│           ├── sandbox.py      # Bubblewrap (`bwrap`) isolation wrapper
│           └── shell.py        # Host subshell runner (non-sandboxed; internal use only)
├── tests/                      # Pytest suite
│   ├── test_graph_dryrun.py    # Mocked LLM unit tests for graph state machine
│   ├── test_indexer.py         # Chunker split and boundary tests
│   └── test_sandbox.py         # Bubblewrap execution and path traversal tests
├── BUILD-SPEC.md               # Technical specification and architectural reference
├── CHECKPOINT.md               # Historical development state and resume notes
├── PLAN-A.md                   # Option A full dual-vLLM execution runbook
├── plan-raw.md                 # Initial raw research and decision notes
├── pyproject.toml              # Python project metadata, dependencies, and entrypoints
├── README.md                   # Project overview and quickstart guide
└── ROLLBACK-B.txt              # Emergency systemd rollback instructions for Option B
```

## Key Files & Responsibilities

| File Path | Description |
|-----------|-------------|
| `src/metaharness/cli.py` | Command line application entry points (`run`, `models`, `status`, `index`). |
| `src/metaharness/config.py` | Environment configuration schema via `pydantic-settings`. |
| `src/metaharness/graph/builder.py` | StateGraph builder compiling `plan → execute → inspect` loop with SQLite checkpointer. |
| `src/metaharness/graph/nodes.py` | Node definitions containing prompt injection, agent calling, and tool dispatch. |
| `src/metaharness/tools/sandbox.py` | Bubblewrap user-namespace isolation executor. |
| `src/metaharness/tools/files.py` | Filesystem tools constrained to per-task sandbox directory. |
| `src/metaharness/kb/embedder.py` | SentenceTransformer CPU embedding wrapper. |
| `src/metaharness/kb/indexer.py` | Document chunking and Qdrant collection population. |
| `infra/docker-compose.yml` | Multi-container configuration for dual vLLM servers and Qdrant. |

---
*Structure documentation: 2026-09-13*
