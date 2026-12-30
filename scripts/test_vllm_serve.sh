#!/usr/bin/env bash
set -euo pipefail

MODEL="${1:-Qwen/Qwen2.5-7B-Instruct-AWQ}"
QUANT="${2:-awq}"
UTIL="${3:-0.85}"
PORT="${4:-8000}"

cd ~/projects/agent-control-audit
source .venv/bin/activate

LOG_FILE="/tmp/vllm_smoke_${PORT}.log"
echo "Starting vLLM for ${MODEL} (quant=${QUANT}, util=${UTIL}, port=${PORT})..."
vllm serve "${MODEL}" \
  --quantization "${QUANT}" \
  --max-model-len 12288 \
  --gpu-memory-utilization "${UTIL}" \
  --port "${PORT}" > "${LOG_FILE}" 2>&1 &
PID=$!

cleanup() {
  if kill -0 "${PID}" 2>/dev/null; then
    kill "${PID}" 2>/dev/null || true
    wait "${PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

for i in $(seq 1 180); do
  if ! kill -0 "${PID}" 2>/dev/null; then
    echo "vLLM exited prematurely! Last 40 lines of ${LOG_FILE}:"
    tail -n 40 "${LOG_FILE}"
    exit 1
  fi
  if curl -sf "http://localhost:${PORT}/v1/models" > /tmp/vllm_models.json 2>/dev/null; then
    echo "vLLM ready after $((i * 2))s!"
    cat /tmp/vllm_models.json
    echo ""
    curl -sf "http://localhost:${PORT}/v1/chat/completions" \
      -H "Content-Type: application/json" \
      -d "{\"model\":\"${MODEL}\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with OK.\"}],\"max_tokens\":8,\"temperature\":0}"
    echo ""
    echo "vLLM smoke test PASSED for ${MODEL}."
    exit 0
  fi
  sleep 2
done

echo "Timed out waiting for vLLM after 360s. Last 40 lines of ${LOG_FILE}:"
tail -n 40 "${LOG_FILE}"
exit 1
