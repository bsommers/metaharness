#!/usr/bin/env bash
# Wait until a vLLM endpoint is serving. Usage: wait-for-vllm.sh <port> [timeout_s]
PORT="${1:?usage: wait-for-vllm.sh <port> [timeout_s]}"
TIMEOUT="${2:-900}"
START=$(date +%s)
while true; do
  if curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1; then
    echo "vLLM :${PORT} ready"
    exit 0
  fi
  NOW=$(date +%s)
  if (( NOW - START > TIMEOUT )); then
    echo "timed out waiting for vLLM :${PORT}" >&2
    exit 1
  fi
  sleep 5
done
