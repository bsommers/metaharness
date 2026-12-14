# Technology Stack

**Analysis Date:** 2026-09-13

## Core Runtime & Language

- **Python**: Python `>=3.11` (active host virtualenv running `Python 3.14.7`).
- **Build System**: `hatchling` (configured in `pyproject.toml`).
- **CLI Framework**: `typer>=0.12` with `rich>=13` console formatting and diagnostics.
- **Configuration**: `pydantic>=2` and `pydantic-settings>=2` loading environment parameters and `.env` files.

## Orchestration & AI Frameworks

- **State Graph Orchestration**: `langgraph>=0.2` for stateful cyclic workflows (`plan` → `execute` → `inspect` → `retry`).
- **State Persistence**: `langgraph.checkpoint.sqlite.SqliteSaver` storing execution graph snapshots in SQLite.
- **Model Client Interface**: `langchain-openai>=0.3` and `langchain-core>=0.3` directing LLM calls to local REST endpoints via `ChatOpenAI`.
- **HTTP Client**: `httpx>=0.27` for health checking, endpoint probing, and async requests.

## Inference & Container Layer

- **Inference Server**: `vLLM 0.23.0` running inside official AMD ROCm Docker images.
- **Docker Base Image**: `rocm/vllm:rocm7.14.1_rdna_ubuntu24.04_py3.14_pytorch_2.11_vllm_0.23.0` (provides pre-compiled native kernels for gfx1100 and gfx1201).
- **Execution Mode**: Eager mode (`--enforce-eager` mandatory due to PyTorch inductor backend issues on ROCm RDNA).
- **Device Management**: `HIP_VISIBLE_DEVICES` environment variable mapping containers to specific discrete GPUs.

## Knowledge Base & Vector Store

- **Vector Database**: `qdrant/qdrant:latest` container running on port `6333` with data volume persistence.
- **Vector Client**: `qdrant-client>=1.9`.
- **Embeddings Generator**: `sentence-transformers>=3.0` executing `BAAI/bge-m3` strictly on the host CPU (1024-dimensional embeddings, Cosine distance).

## Execution Isolation & Sandboxing

- **Isolation Engine**: `bubblewrap` (`bwrap` v0.11.1) creating unprivileged user namespaces with:
  - Network isolation (`--unshare-net`)
  - PID and IPC isolation (`--unshare-pid`, `--unshare-ipc`, `--unshare-uts`)
  - Read-only root filesystem binding (`--ro-bind / /`)
  - Per-task read-write working directory mounted at `/mnt`
  - Temporary filesystems on `/tmp` and `/var/tmp`
- **Fallback Mechanism**: Standard unprivileged `/usr/bin/bash` with explicit warning banner when `bwrap` is unavailable.

## Hardware & Operating System

- **Host Processor**: AMD Ryzen 9 7950X (16 cores / 32 threads), 196 GB System RAM.
- **Host Operating System**: Ubuntu 26.04.1 LTS (Linux kernel `7.0.0-31-generic`).
- **Workstation GPU (Lead)**: AMD Radeon AI PRO R9700 (32 GB GDDR6, `gfx1201`).
- **Secondary GPU (Worker)**: AMD Radeon RX 7900 XTX (24 GB GDDR6, `gfx1100`).
- **Excluded GPU**: AMD Ryzen 9 7950X Integrated GPU (512 MB, `gfx1036`).

## Development & Quality Assurance

- **Test Runner**: `pytest>=8` with `pytest-asyncio>=0.23`.
- **Static Analysis & Linting**: `ruff>=0.5` (target version `py311`, line length 100).
- **Type Checking**: `mypy>=1.10`.

---
*Stack documentation: 2026-09-13*
