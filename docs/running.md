# Running & Using

[← Back to Project README](../README.md)

## Contents

- [Prerequisites](#prerequisites)
- [Install targets](#install-targets)
- [CLI reference](#cli-reference)
- [Environment variables](#environment-variables)
- [Deployment modes](#deployment-modes)
- [Exit codes](#exit-codes)

## Prerequisites

See [GETTING_STARTED.md](GETTING_STARTED.md). Live runs need a healthy worker endpoint; lead may be vLLM (Mode A) or Ollama (Mode B).

## Install targets

```bash
# Editable + tests/lint
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'

# Runtime only
.venv/bin/pip install -e .

# MCP server support (metaharness mcp)
.venv/bin/pip install -e '.[mcp]'
```

Console entry point: `metaharness` → `metaharness.cli:app`.

## CLI reference

| Command | Purpose |
|---------|---------|
| `metaharness run TASK` | Router, then worker-only answer or plan → execute → inspect loop |
| `metaharness models` | Health-check lead + worker `/models` |
| `metaharness status` | GPU (rocm-smi) + endpoints + Qdrant |
| `metaharness index PATH` | Embed directory into Qdrant |
| `metaharness mcp` | Serve sandbox tools and `run_task` over MCP (stdio); needs the `mcp` extra |

### `run` options

| Flag | Default | Meaning |
|------|---------|---------|
| `--budget N` | `5` | Sets `MAX_ITERATIONS` for this process |
| `--thread ID` | `adhoc` | Checkpoint + sandbox subdirectory (letters, digits, `.`, `_`, `-`) |
| `--router` / `--no-router` | `ROUTER_ENABLED` | Let the worker answer SIMPLE tasks without the lead |
| `--verbose` / `--no-verbose` | off | Stream graph state JSON |

Example:

```bash
.venv/bin/metaharness run "list files in the sandbox, then write hello.txt" \
  --thread demo-1 --budget 6 --verbose
```

## Environment variables

All are optional if defaults work. Values come from process env and `.env` (see `.env.example`).

| Variable | Default | Notes |
|----------|---------|-------|
| `LEAD_BASE_URL` | `http://127.0.0.1:8000/v1` | Mode B often `http://127.0.0.1:11434/v1` |
| `LEAD_MODEL` | `lead` | Served model name / Ollama tag |
| `WORKER_BASE_URL` | `http://127.0.0.1:8001/v1` | |
| `WORKER_MODEL` | `worker` | |
| `OPENAI_API_KEY` | `local` | Placeholder for langchain |
| `QDRANT_URL` | `http://127.0.0.1:6333` | |
| `QDRANT_COLLECTION` | `metaharness_kb` | |
| `EMBED_MODEL` | `BAAI/bge-m3` | CPU |
| `SANDBOX_ROOT` | `~/.metaharness/sandbox` | Expanded via `Path.expanduser` |
| `STATE_DB` | `~/.metaharness/state.db` | |
| `MAX_ITERATIONS` | `5` | Overridden by `--budget` |
| `ROUTER_ENABLED` | `1` / true | Worker classifies tasks; SIMPLE ones skip the lead |
| `ROUTER_MAX_CHARS` | `200` | Longer tasks always take the full lead path |
| `WORKER_THINKING` | `1` / true | Granite reasoning on full-path worker steps; keep on (see below) |
| `LLM_TIMEOUT_S` | `120` | |
| `LLM_RETRIES` | `3` | |
| `NETWORK_IN_SANDBOX` | `0` / false | |
| `LOG_LEVEL` | `INFO` | |

**Portability:** do not hard-code `/home/<user>/...` in committed files. Prefer `~/.metaharness/...` or relative `./data/sandbox`.

## Router

With `ROUTER_ENABLED` on, `run` first asks the worker (thinking off, about 0.05 s) whether the task is SIMPLE (an answer or one tool action) or COMPLEX. SIMPLE tasks run one worker step and end with `route: direct`. If that step fails (an `ERROR`, a traceback, or a nonzero exit), the task falls back to the lead's plan. COMPLEX, unclear, or classifier errors take the full path. The result panel title shows the route.

`WORKER_THINKING=0` turns reasoning off for full-path worker steps too. Single steps get about 2.8x faster, but the worker then often writes broken JSON for file contents (double-escaped or unescaped quotes, stray brackets). Each broken call costs a lead retry, so end-to-end runs got slower and less reliable (fib task: thinking on 4/4 at about 13 s; off 4/4 at about 17 s, and 1/4 before the parser repairs). Leave it on.

If the worker's tool call cannot be parsed, the step result is `ERROR: the tool call could not be parsed ...` and nothing runs, so the lead retries the step instead of accepting the raw text.

## MCP server

`metaharness mcp` speaks MCP over stdio. Tools: `run_shell`, `write_file`, `read_file`, `list_files`, `search_knowledge`, and `run_task` (the whole agent loop). File and shell tools take a `task_id` (default `mcp`) naming the sandbox subdirectory; paths that escape it return `ERROR: ...`. Example client entry:

```json
{"mcpServers": {"metaharness": {"command": "/path/to/metaharness/.venv/bin/metaharness", "args": ["mcp"]}}}
```

## Deployment modes

### Mode B — worker only (current default path)

```bash
docker compose -f infra/docker-compose.yml up -d vllm-worker
./infra/scripts/wait-for-vllm.sh 8001
```

Lead can remain on Ollama. Set `LEAD_BASE_URL` / `LEAD_MODEL` accordingly.

### Mode A — full stack

```bash
# Free GPU 1 first if ollama holds it (host-specific):
# systemctl stop ollama
docker compose -f infra/docker-compose.yml up -d vllm-lead vllm-worker
./infra/scripts/wait-for-vllm.sh 8000
./infra/scripts/wait-for-vllm.sh 8001
```

Then set `LEAD_BASE_URL=http://127.0.0.1:8000/v1` and `LEAD_MODEL=lead` in `.env`. The first start downloads about 19 GB of AWQ weights into the host HuggingFace cache (`HF_CACHE_DIR`, default `~/.cache/huggingface`); later starts load in about 25 s.

### Optional Qdrant

```bash
docker compose -f infra/docker-compose.yml up -d qdrant
```

Compose file: `infra/docker-compose.yml` (images and `HIP_VISIBLE_DEVICES` are operator-host oriented; retarget via env/compose overrides on other machines).

## Exit codes

| Code | When |
|------|------|
| `0` | Success (`run` completed without raised exception; `models` all healthy; `index` finished) |
| `1` | `run` raised / degraded; or `models` had failures |
| `2` | `check.sh` missing tools |

Note: a graph that ends with `status=failed` still exits `0` if no exception was raised — check the result panel.
