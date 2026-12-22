# metaharness

![metaharness banner](docs/assets/logo.svg)

> Local multi-agent LLM harness: dual AMD GPUs, LangGraph orchestration, sandboxed tools, optional Qdrant knowledge base — **no cloud model APIs**.

Lead thinks; worker acts. A cyclic `plan → execute → inspect` graph runs entirely against OpenAI-compatible loopback endpoints (vLLM and/or Ollama). File and shell tools stay inside a per-thread sandbox; network egress is off by default.

![Architecture overview](docs/assets/examples/architecture-overview.svg)

![Getting started paths](docs/assets/examples/getting-started.svg)

---

## Getting Started (3 examples)

### 1 · Offline gate (no GPU)

```bash
git clone https://github.com/bsommers/metaharness.git
cd metaharness
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
bash infra/scripts/check.sh
# expected: [ok] ruff check · [ok] ruff format · [ok] pytest · check: all gates passed
```

### 2 · Live task (Mode B — worker GPU + optional Ollama lead)

```bash
cp .env.example .env
# Mode B: point lead at Ollama if you keep it on GPU 1
# LEAD_BASE_URL=http://127.0.0.1:11434/v1
# LEAD_MODEL=qwen38-deepcontext

docker compose -f infra/docker-compose.yml up -d vllm-worker
./infra/scripts/wait-for-vllm.sh 8001
.venv/bin/metaharness models
.venv/bin/metaharness run "write a python script that prints the sum of 1..10, run it, report the output" \
  --thread sum-smoke --budget 8
```

![Sum workflow](docs/assets/examples/workflow-sum.svg)

### 3 · Knowledge index (optional Qdrant)

```bash
docker compose -f infra/docker-compose.yml up -d qdrant
.venv/bin/metaharness index prompts/
```

Full onboarding: [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md) · Docs index: [docs/README.md](docs/README.md)

---

## What it does

- **Lead / worker split** — long-context planner + fast tool-calling worker on separate GPUs (no cross-GPU TP)
- **LangGraph loop** — `plan → execute → inspect` with SQLite checkpointing and `--budget` caps
- **Router** — the worker answers SIMPLE tasks directly (no lead call); failures escalate to the lead
- **MCP server** — `metaharness mcp` exposes the sandboxed tools and `run_task` to MCP clients (stdio)
- **Sandboxed tools** — `run_shell`, `write_file`, `read_file`, `list_files`, `search_knowledge` under `SANDBOX_ROOT/<thread>/`
- **KB tier** — Qdrant + CPU embeddings (`BAAI/bge-m3`), indexed via `metaharness index`
- **Offline CI gate** — `infra/scripts/check.sh` (ruff + pytest) runs without GPUs

---

## Architecture (sketch)

```
  task ──► route (worker) ──SIMPLE──► execute (worker) ──► direct_check ──ok──► end
               │ COMPLEX                                       │ failed
               ▼                                               │
           plan (lead) ◄───────────────────────────────────────┘
               │
               ▼
           execute (worker+tools) ──► inspect (lead) ── DONE / FAILED ──► end
               ▲                          │
               └──── NEXT / RETRY ◄───────┘
```

Details: [docs/architecture.md](docs/architecture.md)

---

## Project structure

```
metaharness/
├── src/metaharness/
│   ├── cli.py           — Typer entry (`run`, `models`, `status`, `index`)
│   ├── config.py        — env-driven Settings (portable paths)
│   ├── agents/          — lead + worker ChatOpenAI clients
│   ├── graph/           — LangGraph nodes, actions, checkpointer
│   ├── tools/           — sandbox, files, knowledge, shell
│   └── kb/              — embedder + indexer
├── prompts/             — lead / worker system prompts
├── infra/               — docker-compose + scripts
├── tests/               — offline unit / E2E / resilience
├── scripts/             — docs graphics renderer
└── docs/                — user guides + assets
```

---

## Configuration

Copy `.env.example` → `.env`. No secrets are required for local vLLM/Ollama; `OPENAI_API_KEY=local` is a langchain placeholder.

| Variable | Default | Description |
|----------|---------|-------------|
| `LEAD_BASE_URL` | `http://127.0.0.1:8000/v1` | Lead OpenAI-compatible base |
| `WORKER_BASE_URL` | `http://127.0.0.1:8001/v1` | Worker base |
| `OPENAI_API_KEY` | `local` | Required by langchain; ignored by local servers |
| `SANDBOX_ROOT` | `~/.metaharness/sandbox` | Per-thread workdirs |
| `STATE_DB` | `~/.metaharness/state.db` | LangGraph SQLite checkpoints |
| `QDRANT_URL` | `http://127.0.0.1:6333` | Optional KB |
| `MAX_ITERATIONS` | `5` | Inspect loop budget (CLI `--budget` overrides) |
| `NETWORK_IN_SANDBOX` | `0` | Keep sandboxed shells offline |

---

## Deployment modes

| Mode | Lead | Worker | Notes |
|------|------|--------|-------|
| **B (default)** | Ollama `:11434` (optional) | `mh-worker` `:8001` GPU 0 | Ollama may keep GPU 1 |
| **A (full)** | `mh-lead` `:8000` GPU 1 | `mh-worker` `:8001` | Stop ollama first |

Hardware map is host-specific; override endpoints via `.env`. Do not commit machine paths or keys.

---

## Documentation

| Document | Description |
|----------|-------------|
| [Getting Started](docs/GETTING_STARTED.md) | Prerequisites, install, verify, first run |
| [Purpose](docs/purpose.md) | Why it exists, goals, non-goals |
| [Architecture](docs/architecture.md) | Components, data flow, decisions |
| [Running & using](docs/running.md) | CLI, env, modes, exit codes |
| [How-to](docs/how-to.md) | Recipes: extend tools, debug, deploy |
| [User manual](docs/usermanual/) | Chaptered guide |
| [BUILD-SPEC](BUILD-SPEC.md) | Original build specification |

---

## Development

```bash
.venv/bin/pip install -e '.[dev]'
bash infra/scripts/check.sh
python3 scripts/render-graphics.py   # refresh docs/assets
```

---

## License

See repository license / owner terms. Public repo: https://github.com/bsommers/metaharness
