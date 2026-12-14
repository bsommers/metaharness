# Code Conventions

**Analysis Date:** 2026-09-13

## Python & Code Style

- **Python Version**: `>=3.11` modern Python conventions (using `from __future__ import annotations` across all source modules).
- **Line Length**: Max 100 characters (enforced via `ruff`).
- **Imports**: Standard library first, followed by third-party packages, followed by relative package imports. Group imports cleanly.
- **Type Annotations**: Strict typing on all public functions, TypedDicts for state dictionaries, and Pydantic models for configuration and extraction schemas.

```python
from __future__ import annotations

from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
```

## Architecture & Design Patterns

### 1. Zero-Cloud Local Invariant
- **Rule**: No module or agent may issue requests to external commercial AI APIs (OpenAI, Anthropic, Google, etc.).
- **Rule**: All model interactions must flow through local `ChatOpenAI(base_url="http://127.0.0.1:...")` instances pointing to local vLLM or Ollama endpoints.

### 2. GPU Isolation & Compute Decoupling
- **Rule**: Never attempt cross-GPU tensor parallelism (`TP > 1`).
- **Rule**: Never share CUDA/HIP runtime pointers across processes. Inter-agent communication is strictly network HTTP over localhost.
- **Rule**: GPU 1 (R9700, 32GB) is reserved for the Lead Engineer; GPU 0 (RX 7900 XTX, 24GB) is reserved for Worker agents.
- **Rule**: CPU only for vector embeddings (`SentenceTransformer(..., device="cpu")`) to prevent VRAM competition.

### 3. Agent & Node Implementation
- **Node Contract**: Every LangGraph node is an explicit function mapping `(AgentState) -> dict` returning only state delta updates.
- **Error Propagation**: Tools must catch execution exceptions and return formatted error messages to the node rather than crashing the state machine.
- **Loop Bounds**: All loops must be bounded by `MAX_ITERATIONS` (default 5) to prevent infinite cycles.

### 4. Sandboxing & Security
- **Sandbox Confinement**: All file reads, writes, and listings must resolve within `task_sandbox_dir(task_id)`.
- **Path Traversal Protection**: Any path resolving outside the sandbox root must raise `PermissionError`.
- **Command Isolation**: Shell operations run under `bwrap` with `--unshare-net`, `--ro-bind / /`, and working directory bound to `/mnt`.
- **Explicit Shell Separation**: `tools/shell.py` (non-sandboxed host runner) must NEVER be exposed directly to agent toolkits; only `tools/sandbox.py` is agent-accessible.

## Testing Conventions

- **Offline-First**: Unit tests in `tests/` must run completely offline without GPU or live inference requirements using mocks/stubs (`FakeResp`, `monkeypatch`).
- **Integration Tests**: Live GPU and container integration tests must be clearly tagged and gated behind environment checks.
- **Test Locations**: All tests live in `tests/test_*.py`.

---
*Conventions documentation: 2026-09-13*
