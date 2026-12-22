#!/usr/bin/env bash
# Quality gate for metaharness: ruff check, ruff format --check, mypy, pytest.
# Offline only (no vLLM / Qdrant). Exits non-zero on the first failing step.
# Usage: infra/scripts/check.sh [-v]   (-v shows full tool output)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

VERBOSE=0
[[ "${1:-}" == "-v" ]] && VERBOSE=1

# Prefer the project venv; fall back to PATH.
find_tool() {
  local name="$1"
  if [[ -x ".venv/bin/$name" ]]; then echo ".venv/bin/$name"
  elif command -v "$name" >/dev/null 2>&1; then command -v "$name"
  else echo "check.sh: '$name' not found (install dev extras: pip install -e '.[dev]')" >&2; exit 2
  fi
}
RUFF="$(find_tool ruff)"
MYPY="$(find_tool mypy)"
PYTEST="$(find_tool pytest)"

# Files the format gate covers. Pre-existing test files are not yet ruff-formatted
# and are left alone; add to this list as they are brought into line.
FORMAT_GATED=(
  tests/test_e2e_offline.py
  tests/test_resilience.py
  tests/test_config.py
  tests/test_lead_tool_parser.py
  tests/test_router.py
  tests/test_mcp_server.py
  infra/vllm/qwen25_coder_tool_parser.py
)

run_step() {
  local label="$1"; shift
  local log; log="$(mktemp)"
  if "$@" >"$log" 2>&1; then
    echo "[ok]   $label"
    [[ $VERBOSE -eq 1 ]] && cat "$log"
    rm -f "$log"
  else
    echo "[FAIL] $label" >&2
    cat "$log" >&2
    rm -f "$log"
    exit 1
  fi
}

run_step "ruff check (src, tests)"      "$RUFF" check src tests
run_step "ruff format --check (gated)"  "$RUFF" format --check "${FORMAT_GATED[@]}"
run_step "mypy (src/metaharness)"       "$MYPY" src/metaharness
run_step "pytest (offline)"             env PYTHONPATH=src "$PYTEST" -q

echo "check: all gates passed"
