# Testing Strategy & Guidelines

**Analysis Date:** 2026-09-13

## Test Execution

### Running the Test Suite
```bash
# Execute full offline test suite
PYTHONPATH=src .venv/bin/pytest -v

# Run a specific test module
PYTHONPATH=src .venv/bin/pytest tests/test_sandbox.py

# Run static quality checks
.venv/bin/ruff check src tests
.venv/bin/mypy src
```

## Current Test Inventory

| Module | Test Function | Purpose & Assertion |
|--------|---------------|---------------------|
| `tests/test_graph_dryrun.py` | `test_parse_action` | Asserts extraction of JSON action blocks from markdown LLM responses. |
| `tests/test_graph_dryrun.py` | `test_route_end_conditions` | Asserts graph termination on "done", loop continuation on "running", and termination on iteration exhaustion. |
| `tests/test_graph_dryrun.py` | `test_inspect_verdicts` | Stubs `lead_agent` to verify state updates upon "DONE" inspect verdict. |
| `tests/test_sandbox.py` | `test_sandbox_roundtrip` | Verifies `bwrap` execution without degradation banner, file creation, reading, and listing. |
| `tests/test_sandbox.py` | `test_path_escape_blocked` | Asserts that accessing `../secret.txt` raises `PermissionError`. |
| `tests/test_indexer.py` | `test_chunk_split` | Validates that character chunking respects max size (1500 chars) and overlap. |
| `tests/test_indexer.py` | `test_chunk_empty` | Validates edge case handling for empty text input. |

## Testing Categories & Standards

### 1. Offline Unit Tests (`tests/`)
- **Requirement**: Must run in < 2 seconds without external network access or GPU allocation.
- **Mocking**: Use `monkeypatch` to replace `ChatOpenAI` and `QdrantClient` calls.
- **Fixtures**: Use pytest `tmp_path` for ephemeral filesystem operations.

### 2. Integration & E2E Testing (Phase 4 Plan)
- **Offline E2E Script**: Test multi-agent loop against live local vLLM endpoints executing a deterministic arithmetic task.
- **Failure Injection**: Simulate sudden worker container termination (`docker kill mh-worker`) to assert state preservation in SQLite and graceful error surfacing.
- **Memory Leak & Resource Audit**: Ensure `bwrap` mounts and tmpfs namespaces are unmounted and cleaned up after task completion.

---
*Testing documentation: 2026-09-13*
