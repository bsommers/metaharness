# How-To Guide

[← Back to Project README](../README.md)

## Contents

- [Set up development environment](#set-up-development-environment)
- [Run the quality gate](#run-the-quality-gate)
- [Run a live coding task](#run-a-live-coding-task)
- [Index and search knowledge](#index-and-search-knowledge)
- [Add a worker tool](#add-a-worker-tool)
- [Use a repo-local sandbox](#use-a-repo-local-sandbox)
- [Refresh documentation graphics](#refresh-documentation-graphics)
- [Debug common problems](#debug-common-problems)
- [Preflight a ROCm host](#preflight-a-rocm-host)

---

## Set up development environment

```bash
git clone https://github.com/bsommers/metaharness.git
cd metaharness
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
bash infra/scripts/check.sh
```

---

## Run the quality gate

```bash
bash infra/scripts/check.sh      # quiet
bash infra/scripts/check.sh -v   # show tool output
```

Covers `ruff check` on `src`/`tests`, gated `ruff format --check`, `mypy` on `src/metaharness`, and offline pytest (including sum-1..10 E2E and worker-down resume cases).

---

## Cold start (under 15 minutes)

Typical Mode B path on a machine that already has the ROCm vLLM image cached:

1. `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'` (~2–5 min first time)
2. `docker compose -f infra/docker-compose.yml up -d vllm-worker qdrant`
3. `./infra/scripts/wait-for-vllm.sh 8001` then `.venv/bin/metaharness models`
4. Optional: `.venv/bin/metaharness index prompts/`
5. `.venv/bin/metaharness run "…" --thread demo --budget 8`

Offline-only validation (no GPUs): `bash infra/scripts/check.sh`.

---

## Run a live coding task

![Sum workflow](assets/examples/workflow-sum.svg)

```bash
docker compose -f infra/docker-compose.yml up -d vllm-worker
./infra/scripts/wait-for-vllm.sh 8001
.venv/bin/metaharness models
.venv/bin/metaharness run \
  "write a python script that prints the sum of 1..10, run it, report the output" \
  --thread sum-howto --budget 8
```

Artifacts land under `$SANDBOX_ROOT/<thread>/` (default `~/.metaharness/sandbox/sum-howto/`).

---

## Index and search knowledge

```bash
docker compose -f infra/docker-compose.yml up -d qdrant
.venv/bin/metaharness index prompts/
```

During a run, the worker (or lead guidance) can call `search_knowledge` with a query string. If Qdrant is down, the tool returns a diagnostic string and the graph continues.

---

## Add a worker tool

**1. Add an args model and enum member** in `src/metaharness/graph/actions.py`:

```python
class ToolName(str, Enum):
    # ...
    my_tool = "my_tool"

class MyToolArgs(BaseModel):
    query: str

ARG_MODELS[ToolName.my_tool] = MyToolArgs
```

**2. Implement the function** under `src/metaharness/tools/` and call it from `execute` in `nodes.py` (same pattern as `run_shell` / `write_file`).

**3. Document** the tool in `_tool_specs()` (JSON fallback prompt) — native schemas come from `ARG_MODELS` via `worker_tools()`.

**4. Test** with a stubbed worker in `tests/test_e2e_offline.py` or a focused unit test — keep offline.

---

## Use a repo-local sandbox

```bash
# .env
SANDBOX_ROOT=./data/sandbox
STATE_DB=./data/state.db
```

`data/` is gitignored. Do not commit sandbox contents or state databases.

---

## Refresh documentation graphics

```bash
python3 scripts/render-graphics.py
```

Writes SVG + PNG under `docs/assets/` and `docs/assets/examples/`.

---

## Debug common problems

### `FAILED: Missing credentials`

**Cause**: langchain `ChatOpenAI` requires a non-empty key.  
**Fix**: `OPENAI_API_KEY=local` in `.env` (already in `.env.example`).

### Worker output `python: command not found`

**Cause**: sandbox PATH lacked the host interpreter.  
**Fix**: prefer `python3` in prompts/tasks; `_sandbox_path()` prepends `dirname(which python3)`.

### Graph ends `running` or loops forever

**Cause**: older builds did not fail on budget exhaustion.  
**Fix**: current `inspect` marks `failed` when `next_iter >= max_iterations` on RETRY/NEXT. Raise `--budget` if the task needs more steps.

### `path escapes sandbox`

**Cause**: tool path resolved outside `SANDBOX_ROOT/<task_id>/`.  
**Fix**: use relative paths only; never `../` out of the thread dir.

### Lead prompt falls back to short default

**Cause**: `prompts/lead-system.md` not found relative to the installed package layout.  
**Fix**: run from a editable install of this repo (`pip install -e .`) so `agents/lead.py` can resolve the repo root via `Path(__file__).parents[3]`.

---

## Preflight a ROCm host

```bash
./infra/scripts/preflight.sh --report infra/preflight-report.txt
```

Checks `rocm-smi` / `rocminfo`, `/dev/kfd`, docker, and RAM. Report path is gitignored — do not commit host-specific reports.
