# metaharness

## What This Is

`metaharness` is a fully local, air-gapped multi-agent LLM orchestration harness executing on a dual AMD GPU Linux host. It isolates a Lead Engineer reasoning model on a dedicated workstation GPU from fast worker tool-executing agents on a secondary GPU, orchestrated via LangGraph with sandboxed shell/file execution and a RAM-resident vector knowledge base.

## Core Value

Zero-cloud, high-throughput local multi-agent code execution and synthesis without GPU memory contention or inter-card microarchitecture incompatibility crashes.

## Requirements

### Validated

- ✓ **Phase 0 (Preflight & Hardware Binding)**: GPU indices, microarchitecture strings (GPU 0 = RX 7900 XTX gfx1100, GPU 1 = AI PRO R9700 gfx1201, GPU 2 = iGPU gfx1036 excluded), Docker daemon access, `/dev/kfd` + `/dev/dri` permissions, and host RAM budget verified (`infra/preflight-report.txt`).
- ✓ **Phase 3 Skeleton (Core Components & Offline Test Harness)**: LangGraph state machine (`plan` → `execute` → `inspect`), mockable agent callers, bubblewrap sandboxing with fallback detection, path traversal protections, chunker logic, and Typer CLI (`metaharness run|models|status|index`) implemented and passing offline tests (7/7 unit tests green).
- ✓ **vLLM Image & gfx1100 Engine Proof**: Docker image `rocm/vllm:rocm7.14.1_rdna_ubuntu24.04_py3.14_pytorch_2.11_vllm_0.23.0` proven capable of booting `ibm-granite/granite-4.2-3b` under eager mode on gfx1100.

### Active

- [ ] **Phase 1 (Inference Layer & Service Deployment)**: Launch and validate pinned vLLM worker (`ibm-granite/granite-4.2-3b`) on GPU 0 and lead (`Qwen/Qwen2.5-Coder-32B-Instruct-AWQ` or `granite-4.2-8b`) on GPU 1 with `--enforce-eager` and tool-call parsers (`hermes`/`granite`).
- [ ] **Phase 2 (Knowledge Base Tier)**: Deploy RAM-resident Qdrant container (`:6333`), connect CPU `SentenceTransformer` embedder (`BAAI/bge-m3`), and verify top-1 recall sanity test via `metaharness index` and search.
- [ ] **Phase 3 Completion (Structured Output & Native Tool-Calling)**: Upgrade `nodes.py` from markdown regex JSON extraction to native LLM tool-calling format (`tools` parameter) and structured Pydantic schemas.
- [ ] **Phase 4 (Offline E2E Validation & Hardening)**: Complete end-to-end off-network task execution ("write python script summing 1..10, run it in sandbox, inspect result"), container failure injection resilience, and type checking (`mypy`/`ruff`).
- [ ] **Phase 5 (Dogfooding & Tooling Extensions)**: Switch development agent provider to metaharness lead endpoint via `provider-swap.sh`, test optional router node and MCP server interface.

### Out of Scope

- **Tensor Parallelism across GPUs**: Cards have different architectures (gfx1201 vs gfx1100); cross-card TP=2 crashes kernel compiler.
- **External Cloud LLM Fallbacks**: metaharness is strictly local-only and air-gapped.
- **Remote Telemetry / LangSmith**: Local telemetry and SQLite persistence only.
- **Multi-Node Cluster / Distributed Training**: Scope restricted to single-node dual-GPU workstation.
- **Windows / WSL2 Support**: Linux (Ubuntu 24.04/26.04) native target only.

## Context

- **Host Environment**: AMD Ryzen 9 7950X, 196 GB host RAM, Ubuntu 26.04 / Linux kernel 7.0.0.
- **GPU 1**: AMD Radeon AI PRO R9700 (32 GB GDDR6, gfx1201) → Lead thinker / reasoning model (`:8000`).
- **GPU 0**: AMD Radeon RX 7900 XTX (24 GB GDDR6, gfx1100) → Fast worker agents (`:8001`).
- **GPU 2**: Ryzen iGPU (512 MB, gfx1036) → Excluded.
- **Active Agent Hosting Context**: The development agent session may depend on local Ollama hosting `qwen38-deepcontext`. Option B allows running the worker vLLM on GPU 0 while preserving Ollama on GPU 1, followed by Option A for full dual-vLLM cutover.

## Constraints

- **Hardware Isolation**: Each GPU must run its own independent containerized vLLM process pinned via `HIP_VISIBLE_DEVICES`.
- **vLLM Engine Configuration**: Mandatory `--enforce-eager` flag (vLLM 0.23 PyTorch inductor path fails on ROCm RDNA kernels); do NOT set `HSA_OVERRIDE_GFX_VERSION` for the rdna image.
- **Inter-Agent Communication**: REST HTTP only (OpenAI-compatible endpoints at `:8000/v1` and `:8001/v1`).
- **Execution Sandboxing**: Shell and filesystem execution restricted to task sandbox directories (`/var/lib/metaharness/sandbox/<task_id>/`) using `bwrap` namespace isolation without network egress by default.
- **Iteration Limits**: LangGraph execution cycles bounded to max 5 iterations per task.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Two Independent vLLM Instances | R9700 (gfx1201) and RX 7900 XTX (gfx1100) have mismatched ISAs preventing TP=2 | ✓ Good |
| LangGraph for Orchestration | Cyclic state graphs natively support plan → execute → inspect → retry loops with SQLite checkpointing | ✓ Good |
| CPU-Based Vector Embeddings | Leaves full VRAM on both GPUs dedicated to model weights and KV context caches | ✓ Good |
| Bubblewrap (`bwrap`) Sandboxing | Lightweight user namespace isolation without overhead of docker-in-docker per task | ✓ Good |
| Mandatory `--enforce-eager` in vLLM | Avoids vLLM 0.23 inductor compilation crash on RDNA cards | ✓ Good |
| Option B Transitional Rollout | Prevents killing the active Ollama agent session before vLLM worker verification | ✓ Good |

---
*Last updated: 2026-09-13 after OpenGSD brownfield scaffolding initialization*
