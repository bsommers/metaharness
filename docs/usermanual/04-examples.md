# 04 — Examples

[← Back to Project README](../../README.md) · [Manual index](README.md)

![Getting started paths](../assets/examples/getting-started.svg)

## Example 1 — Offline verify

```bash
bash infra/scripts/check.sh
```

Confirms ruff + 42 offline tests without any GPU or Docker dependency.

## Example 2 — Write, run, report

![Sum workflow](../assets/examples/workflow-sum.svg)

```bash
.venv/bin/metaharness run \
  "write a python script that prints the sum of 1..10, run it, report the output" \
  --thread sum-manual --budget 8
```

Expect `status · done` and a final answer containing `55`. Artifacts under `$SANDBOX_ROOT/sum-manual/`.

## Example 3 — Index prompts into Qdrant

```bash
docker compose -f infra/docker-compose.yml up -d qdrant
.venv/bin/metaharness index prompts/
.venv/bin/metaharness run \
  "search the knowledge base for 'Lead Engineer' responsibilities and summarize them" \
  --thread kb-manual --budget 5
```

Requires Qdrant healthy and (for live answer) working lead/worker endpoints.
