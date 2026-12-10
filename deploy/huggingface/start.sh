#!/usr/bin/env bash
# Starts Ollama, waits for it, then runs the API + Angular app on port 7860.
set -euo pipefail

mkdir -p /tmp/crag
ollama serve > /tmp/crag/ollama.log 2>&1 &

for _ in $(seq 1 90); do
  curl -sf "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}/api/tags" > /dev/null && break
  sleep 1
done

# load the model into memory in the background so the first question is faster
curl -s "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}/api/generate" \
  -d "{\"model\":\"${LLM_MODEL}\",\"prompt\":\"hi\",\"stream\":false,\"options\":{\"num_predict\":1}}" \
  > /dev/null 2>&1 &

# one worker: embedded Qdrant holds a file lock, and the CPU is shared with the LLM anyway
exec uvicorn app.serve:app --host 0.0.0.0 --port "${PORT:-7860}" --workers 1 --proxy-headers
