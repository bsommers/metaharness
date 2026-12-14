# Getting Started

[← Back to Project README](../README.md)

## Prerequisites

| Need | Check |
|------|-------|
| Python 3.11+ | `python3 --version` |
| Docker (for vLLM / Qdrant) | `docker info` |
| ROCm + `rocm-smi` (live GPU modes) | `rocm-smi --showproductname` |
| Optional: `bwrap` for stronger sandbox | `command -v bwrap` |

Offline development and the quality gate need only Python 3.11+.

## Setup & Install

```bash
git clone https://github.com/bsommers/metaharness.git
cd metaharness
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
```

Edit `.env` only as needed. Defaults are loopback URLs and paths under `~/.metaharness`. For a repo-local sandbox:

```bash
# in .env
SANDBOX_ROOT=./data/sandbox
```

Never commit `.env` (it is gitignored). Keep real API keys out of this repo — local servers ignore `OPENAI_API_KEY`.

## Verify Installation

```bash
bash infra/scripts/check.sh
```

Expected summary:

```text
[ok]   ruff check (src, tests)
[ok]   ruff format --check (gated)
[ok]   pytest (offline)
check: all gates passed
```

## First Run

### Offline (no models)

The gate above is enough to confirm the package installs and the graph/tools work with stubs.

### Live Mode B (recommended first live path)

```bash
docker compose -f infra/docker-compose.yml up -d vllm-worker
./infra/scripts/wait-for-vllm.sh 8001

# If lead is Ollama on :11434, set LEAD_* in .env accordingly, then:
.venv/bin/metaharness models
.venv/bin/metaharness run "write a python script that prints the sum of 1..10, run it, report the output" \
  --thread sum-demo --budget 8
```

![Workflow mock](assets/examples/workflow-sum.svg)

### Optional knowledge base

```bash
docker compose -f infra/docker-compose.yml up -d qdrant
.venv/bin/metaharness index prompts/
```

## Next Steps & Troubleshooting

- Architecture: [architecture.md](architecture.md)
- CLI reference: [running.md](running.md)
- Recipes: [how-to.md](how-to.md)

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `Missing credentials` / api_key | Empty `OPENAI_API_KEY` | Set `OPENAI_API_KEY=local` in `.env` |
| `python: command not found` in sandbox | Host interpreter not on sandbox PATH | Prefer `python3` in tasks; PATH now includes host `which python3` |
| Worker health fail | Container not up | `docker compose -f infra/docker-compose.yml ps` + `wait-for-vllm.sh 8001` |
| Lead fail in Mode B | Wrong `LEAD_BASE_URL` | Point at Ollama `:11434/v1` or start Mode A lead |
