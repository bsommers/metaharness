# 06 — Operations

[← Back to Project README](../../README.md) · [Manual index](README.md)

## Compose services

| Service | Container | Port | Role |
|---------|-----------|------|------|
| `vllm-worker` | `mh-worker` | host `8001` | Fast worker |
| `vllm-lead` | `mh-lead` | host `8000` | Mode A lead |
| `qdrant` | `mh-qdrant` | `6333` | Optional KB |

```bash
docker compose -f infra/docker-compose.yml up -d vllm-worker
docker compose -f infra/docker-compose.yml up -d qdrant
# Mode A (after freeing GPU 1):
docker compose -f infra/docker-compose.yml up -d vllm-lead
```

## Quality gate

```bash
bash infra/scripts/check.sh
```

## Preflight

```bash
./infra/scripts/preflight.sh --report infra/preflight-report.txt
```

Reports are gitignored — keep them local.
