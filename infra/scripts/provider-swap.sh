#!/usr/bin/env bash
# infra/scripts/provider-swap.sh — switch pi's default LLM provider.
# Usage: provider-swap.sh {to-metaharness|to-ollama}
# Edits ~/.pi/agent/settings.json and ~/.pi/agent/models.json (backed up first).
set -euo pipefail

MODE="${1:?usage: provider-swap.sh {to-metaharness|to-ollama}}"
PI_AGENT="${HOME}/.pi/agent"
SETTINGS="$PI_AGENT/settings.json"
MODELS="$PI_AGENT/models.json"
STAMP="$(date +%s)"

cp "$SETTINGS" "$SETTINGS.bak-$STAMP"
cp "$MODELS" "$MODELS.bak-$STAMP"
echo "backed up -> *.bak-$STAMP"

case "$MODE" in
  to-ollama)
    PY='
import json
p=settings_path
d=json.load(open(p)); d["defaultProvider"]="ollama"; d["defaultModel"]="qwen38-deepcontext"
json.dump(d,open(p,"w"),indent=2)
m=json.load(open(models_path))
m.setdefault("providers",{}).setdefault("ollama",{
  "baseUrl":"http://localhost:11434/v1","api":"openai-completions","apiKey":"ollama",
  "models":[{"id":"qwen38-deepcontext"}]})
json.dump(m,open(models_path,"w"),indent=2)
print("pi -> ollama / qwen38-deepcontext")'
    ;;
  to-metaharness)
    PY='
import json
p=settings_path
d=json.load(open(p)); d["defaultProvider"]="metaharness-lead"; d["defaultModel"]=lead_model
json.dump(d,open(p,"w"),indent=2)
m=json.load(open(models_path))
m.setdefault("providers",{})["metaharness-lead"]={
  "baseUrl":"http://127.0.0.1:8000/v1","api":"openai-completions","apiKey":"metaharness",
  "models":[{"id":lead_model}]}
json.dump(m,open(models_path,"w"),indent=2)
print("pi -> metaharness-lead / %s"%lead_model)'
    ;;
esac

lead_model="${LEAD_MODEL:-Qwen/Qwen2.5-Coder-32B-Instruct-AWQ}" \
settings_path="$SETTINGS" models_path="$MODELS" \
python3 -c "$PY"

echo "NOTE: start a NEW pi session for the change to take effect."
