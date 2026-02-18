#!/usr/bin/env bash
set -euo pipefail

MODEL_NAME="${1:-glm-ocr:q8_0}"
OLLAMA_API="${OLLAMA_API:-http://127.0.0.1:11434}"

echo "Bootstrapping model: ${MODEL_NAME}"
echo "Using Ollama API at: ${OLLAMA_API}"

curl --fail --show-error --silent "${OLLAMA_API}/api/pull" \
  -H "Content-Type: application/json" \
  -d "{\"model\":\"${MODEL_NAME}\",\"stream\":false}" >/dev/null

echo "Model pull request completed."
