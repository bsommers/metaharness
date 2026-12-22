#!/usr/bin/env bash
# infra/scripts/provider-swap.sh — switch pi's default LLM provider.
# Usage: provider-swap.sh {to-metaharness|to-ollama}
# Edits ~/.pi/agent/settings.json and ~/.pi/agent/models.json (backed up first).
set -euo pipefail

USAGE="usage: provider-swap.sh {to-metaharness|to-ollama}"
MODE="${1:-}"
PI_AGENT="${HOME}/.pi/agent"
SETTINGS="$PI_AGENT/settings.json"
MODELS="$PI_AGENT/models.json"
STAMP="$(date +%s)"

case "$MODE" in
  to-ollama)
    PY='
import json, os
p=os.environ["settings_path"]; mp=os.environ["models_path"]
d=json.load(open(p)); d["defaultProvider"]="ollama"; d["defaultModel"]="qwen38-deepcontext"
json.dump(d,open(p,"w"),indent=2)
m=json.load(open(mp))
m.setdefault("providers",{}).setdefault("ollama",{
  "baseUrl":"http://localhost:11434/v1","api":"openai-completions","apiKey":"ollama",
  "models":[{"id":"qwen38-deepcontext"}]})
json.dump(m,open(mp,"w"),indent=2)
print("pi -> ollama / qwen38-deepcontext")'
    ;;
  to-metaharness)
    PY='
import json, os
p=os.environ["settings_path"]; mp=os.environ["models_path"]; lead_model=os.environ["lead_model"]
d=json.load(open(p)); d["defaultProvider"]="metaharness-lead"; d["defaultModel"]=lead_model
json.dump(d,open(p,"w"),indent=2)
m=json.load(open(mp))
# vLLM rejects prompt + max_tokens > --max-model-len (32768), so cap both.
m.setdefault("providers",{})["metaharness-lead"]={
  "baseUrl":"http://127.0.0.1:8000/v1","api":"openai-completions","apiKey":"metaharness",
  "compat":{"supportsDeveloperRole":False,"maxTokensField":"max_tokens"},
  "models":[{"id":lead_model,"contextWindow":32768,"maxTokens":4096}]}
json.dump(m,open(mp,"w"),indent=2)
print("pi -> metaharness-lead / %s"%lead_model)'
    ;;
  *)
    echo "$USAGE" >&2
    exit 2
    ;;
esac

cp "$SETTINGS" "$SETTINGS.bak-$STAMP"
cp "$MODELS" "$MODELS.bak-$STAMP"
echo "backed up -> *.bak-$STAMP"

lead_model="${LEAD_MODEL:-lead}" \
settings_path="$SETTINGS" models_path="$MODELS" \
python3 -c "$PY"

echo "NOTE: start a NEW pi session for the change to take effect."
