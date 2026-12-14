# External & System Integrations

**Analysis Date:** 2026-09-13

## System & Service Endpoints

```
┌─────────────────────────────────────────────────────────────┐
│                    Host Process: metaharness                │
└───────┬─────────────────────┬─────────────────────┬─────────┘
        │                     │                     │
        ▼                     ▼                     ▼
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│  vLLM Lead   │      │ vLLM Worker  │      │ Qdrant DB    │
│  Port 8000   │      │  Port 8001   │      │  Port 6333   │
│  (GPU 1)     │      │  (GPU 0)     │      │  (Host RAM)  │
└──────────────┘      └──────────────┘      └──────────────┘
```

### 1. vLLM Lead Inference Server
- **URL**: `http://127.0.0.1:8000/v1`
- **Protocol**: OpenAI-compatible HTTP REST API (`/v1/chat/completions`, `/v1/models`, `/health`).
- **Hardware Binding**: Dedicated to GPU 1 (`AMD Radeon AI PRO R9700`, 32GB GDDR6, `gfx1201`).
- **Target Model**: `Qwen/Qwen2.5-Coder-32B-Instruct-AWQ` (fallback: `ibm-granite/granite-4.2-8b`).
- **Role**: Long-context reasoning, multi-step planning, code generation, and result verification.

### 2. vLLM Worker Inference Server
- **URL**: `http://127.0.0.1:8001/v1`
- **Protocol**: OpenAI-compatible HTTP REST API (`/v1/chat/completions`, `/v1/models`, `/health`).
- **Hardware Binding**: Dedicated to GPU 0 (`AMD Radeon RX 7900 XTX`, 24GB GDDR6, `gfx1100`).
- **Target Model**: `ibm-granite/granite-4.2-3b` (fallback: `ibm-granite/granite-4.2-8b`).
- **Role**: High-speed, non-thinking tool execution, CLI running, and syntax parsing.

### 3. Qdrant Vector Engine
- **URL**: `http://127.0.0.1:6333`
- **Protocol**: Qdrant REST / gRPC API (`/collections`, `/points`).
- **Default Collection**: `metaharness_kb` (1024-dimensional vectors, Cosine distance).
- **Storage**: RAM-backed / mapped filesystem volume under `data/qdrant`.

### 4. Hardware & Device Interfaces
- **Device Nodes**: `/dev/kfd` (Kernel Fusion Driver for ROCm compute) and `/dev/dri` (Direct Rendering Infrastructure).
- **Monitoring Tools**: `rocm-smi` and `rocminfo` used by `metaharness status` and preflight checks.

### 5. Local Agent Assistant Integration (`pi`)
- **Configuration Target**: `~/.pi/agent/settings.json` and `~/.pi/agent/models.json`.
- **Switch Utility**: `infra/scripts/provider-swap.sh {to-metaharness|to-ollama}` enables dogfooding the metaharness lead endpoint as the coding assistant's backend.

---
*Integrations documentation: 2026-09-13*
