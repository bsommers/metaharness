# Option A — Execution Plan (provider-swap window)

**Goal:** free both GPUs, stand up the full 2-tier vLLM architecture
(lead on R9700/32 GB, worker on 7900 XTX/24 GB), validate end-to-end,
then re-point pi at the new lead endpoint (dogfooding).

**Prerequisite:** pi's provider is switched OFF ollama (Claude refresh),
and this pi session is not actively driving traffic to ollama.

---

## Verified inventory (collected 2026-09-12, pre-swap)

### vLLM Docker images (`rocm/vllm`) — RDNA-capable
| Tag (full) | vLLM | torch | Size |
|---|---|---|---|
| `rocm7.14.1_rdna_ubuntu24.04_py3.14_pytorch_2.11_vllm_0.23.0` | 0.23.0 | 2.11 | 24.9 GB ← **primary** |
| `rocm7.13.0_gfx120X-all_ubuntu24.04_py3.13_pytorch_2.10.0_vllm_0.19.1` | 0.19.1 | 2.10 | 10.8 GB ← lead fallback |
| `rocm7.13.0_gfx110X-all_ubuntu24.04_py3.13_pytorch_2.10.0_vllm_0.19.1` | 0.19.1 | 2.10 | 11.4 GB ← worker fallback |

### Models (exact HF IDs verified)
| Role | First choice | Fallback | Why |
|---|---|---|---|
| **Lead (R9700, 32 GB)** | `Qwen/Qwen2.5-Coder-32B-Instruct-AWQ` (≈19 GB) | `Qwen/Qwen2.5-Coder-32B-Instruct-GPTQ-Int4`; then `ibm-granite/granite-4.2-8b` (bf16 ≈18 GB) | 32B class thinker; mature `Qwen2ForCausalLM` arch; AWQ→GPTQ kernel fallback on ROCm |
| **Worker (XTX, 24 GB)** | `ibm-granite/granite-4.2-3b` (bf16 ≈6.5 GB) | `ibm-granite/granite-4.2-8b` (bf16 ≈18 GB) | `GraniteForCausalLM` (vLLM-native, long-standing support), 131k ctx, 3b keeps a headroom buffer |
| KB embeddings | `sentence-transformers/all-MiniLM-L6-v2` (CPU) | `BAAI/bge-small-en-v1.5` | CPU-only, GPUs stay free |

### pi provider config (swap target)
- `~/.pi/agent/settings.json` → `defaultProvider`, `defaultModel`
- `~/.pi/agent/models.json` → `providers.<name>.{baseUrl, api, apiKey, models[]}`
- Script: `infra/scripts/provider-swap.sh {to-metaharness|to-ollama}`
- Current ollama model: `qwen38-deepcontext` (Qwen 27.3B Q4, 29.3 GB, ctx 64k),
  loaded across both cards by llama-server PID (ROCm0=XTX, ROCm1=R9700).

### GPU index map (authoritative)
- **ROCm/DRM idx 0 = RX 7900 XTX (gfx1100, 24 GB)** → worker
- **ROCm/DRM idx 1 = AI PRO R9700 (gfx1201, 32 GB)** → lead
- idx 2 = 512 MB iGPU (excluded)
- Ollama's env uses `ROCR_VISIBLE_DEVICES=1` for R9700-standalone (Option B pinning)

---

## The swap (target: 90–180 min)

### A0 — Pre-flight (10 min)
```bash
# 1. Confirm pi is NOT on ollama (this session's provider = something else)
# 2. Image already pulled (during Option B) — verify:
docker images | grep -i "rocm/vllm"
# 3. Model caches warm from Option B (granite-4.2-3b); lead model still to fetch
# 4. Snapshot state for rollback:
sudo systemctl status ollama >> /tmp/pre-swap-state.txt
rocm-smi >> /tmp/pre-swap-state.txt
```

### A1 — Free the GPUs (5 min)
```bash
sudo systemctl stop ollama
# ensure no orphaned runner holds VRAM:
sudo pgrep -a llama-server && sudo pkill -9 -f llama-server
# verify both cards at 0 used:
rocm-smi
```
**Rollback if anything is wrong:** `sudo systemctl start ollama` (model is on disk; ~30 s reload).

### A2 — Bring up both vLLM servers (10–20 min incl. weight download)
`infra/docker-compose.yml` (final A-config — models no longer TODO):
- **lead**: `rocm/vllm:rocm7.14.1_rdna_...vllm_0.23.0`, `ROCR_VISIBLE_DEVICES=1`,
  model `Qwen/Qwen2.5-Coder-32B-Instruct-AWQ`,
  `--enable-auto-tool-choice --tool-call-parser hermes`,
  `--max-model-len 32768 --gpu-memory-utilization 0.85 --enforce-eager`, port 8000.
  - If AWQ kernels fail on ROCm → swap model to GPTQ-Int4 tag (same size class),
    parser stays `hermes`. If GPTQ has issues → `ibm-granite/granite-4.2-8b` bf16
    with `--tool-call-parser granite`.
- **worker**: same image, `ROCR_VISIBLE_DEVICES=0`,
  model `ibm-granite/granite-4.2-3b` (bf16),
  `--enable-auto-tool-choice --tool-call-parser granite`,
  `--max-model-len 16384 --gpu-memory-utilization 0.85 --enforce-eager`, port 8001.

> **Verified tonight on XTX via manual runs:** image boots, torch sees gfx1100, model loads.
> **`--enforce-eager` is mandatory** (vLLM 0.23 inductor path crashes: "EngineCore … No CUDA GPUs").
> Do NOT set `HSA_OVERRIDE_GFX_VERSION` on this image (breaks engine init); it ships
> native gfx1100 **and** gfx1201 kernels (confirmed via in-container rocminfo).
- **qdrant**: `qdrant/qdrant:latest`, port 6333.
```bash
cd infra && docker compose up -d
./scripts/wait-for-vllm.sh http://127.0.0.1:8000
./scripts/wait-for-vllm.sh http://127.0.0.1:8001
```

### A3 — Endpoint validation (10 min)
```bash
metaharness models                       # both must report their models
# tool-call smoke test (worker):
curl -s http://127.0.0.1:8001/v1/chat/completions -H 'content-type: application/json' -d '{
  "model": "ibm-granite/granite-4.2-3b",
  "messages": [{"role":"user","content":"What is today's date? Use the date tool."}],
  "tools": [{"type":"function","function":{"name":"date","description":"Get current date","parameters":{"type":"object","properties":{}}}}]
}' | .venv/bin/python -c "import json,sys; d=json.load(sys.stdin); print(d['choices'][0]['message'].get('tool_calls'))"
```

### A4 — Harness E2E (20 min)
```bash
metaharness run "write a python script that prints the sum of 1..10, then run it and report the output"
```
Expect: `plan` (lead, :8000) → `execute` (worker, :8001, tool → sandbox) → `inspect` (lead)
→ finish. Checkpoint at `data/metaharness.sqlite`.
Failure triage:
- plan node JSON errors → bump `LEAD_TEMPERATURE` down / verify heredoc prompt format
- tool_calls absent → parser mismatch (hermes vs granite vs llama3_json)
- sandbox output DEGRADED → bwrap issue (worked in Option B; check bwrap still present)

### A5 — Benchmarks (20 min)
- Lead: `vllm bench throughput` (in container) or a 64-prompt openai client burst:
  record tokens/s, TTFT at p50/p95.
- Worker: same, 32 prompts, 512 out tokens. Write results to `docs/benchmarks.md`.

### A6 — Dogfood pi on the lead (10 min)
```bash
infra/scripts/provider-swap.sh to-metaharness   # points pi at http://127.0.0.1:8000/v1
# start a NEW pi session; run one real task; if model quality is weak →
infra/scripts/provider-swap.sh to-ollama        # (after systemctl start ollama)
```

### A7 — Hardening (as time allows)
- `metaharness index docs/` + rerun query tests
- `pytest -q` full suite
- Commit pinned image tags + model IDs to `infra/docker-compose.yml` and `pyproject.toml`
- Mark Phase 3–4 complete in BUILD-SPEC.md

## Rollback ladder (any step → within 5 min)
1. `docker compose down` (frees GPUs)
2. `sudo systemctl start ollama` + `provider-swap.sh to-ollama`
3. pi resumes on ollama exactly as before; all local code (src/, tests/) unaffected

## Open risks & mitigations
| Risk | Probability | Mitigation |
|---|---|---|
| `rocm7.14.1_rdna` image doesn't boot on gfx1201 (R9700) | med | Fall back to `rocm7.13.0_gfx120X-all_...` (explicit gfx120X build) |
| AWQ kernel untested on this ROCm build | med | GPTQ-Int4 fallback model pre-identified; or granite-4.2-8b bf16 |
| Qwen 32B slow at 32k ctx on RDNA (attention perf) | med | Reduce `--max-model-len` to 16384 if needed |
| 32B lead quality weaker than 27B Qwen-on-ollama (me!) | low | Acceptance criterion A4 covers harness mechanics; human judges quality |
| pi provider swap loses session context | low | pi session files persist in `~/.pi/agent/sessions/`; resume by path |

## Explicitly NOT doing in A
- Multi-GPU tensor parallelism (gfx mismatch — architecture forbids)
- LoRA / quant experiments beyond AWQ/GPTQ/fp8-stock
- Any cloud model calls (local-only constraint)
