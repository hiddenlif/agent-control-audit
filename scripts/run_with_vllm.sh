#!/usr/bin/env bash
set -euo pipefail

MODEL="$1"
QUANT="$2"
UTIL="$3"
shift 3

cd ~/projects/agent-control-audit
source .venv/bin/activate

LOG_FILE="/tmp/vllm_runner.log"
echo "Starting vLLM for ${MODEL} (quant=${QUANT}, util=${UTIL}, hermes tool parser)..."

QUANT_ARGS=()
if [ "${QUANT}" != "none" ]; then
  QUANT_ARGS=(--quantization "${QUANT}")
fi

vllm serve "${MODEL}" \
  "${QUANT_ARGS[@]}" \
  --max-model-len 12288 \
  --gpu-memory-utilization "${UTIL}" \
  --enable-auto-tool-choice \
  --tool-call-parser hermes \
  --port 8000 > "${LOG_FILE}" 2>&1 &
PID=$!

cleanup() {
  if kill -0 "${PID}" 2>/dev/null; then
    kill "${PID}" 2>/dev/null || true
    wait "${PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

for i in $(seq 1 240); do
  if ! kill -0 "${PID}" 2>/dev/null; then
    echo "vLLM exited prematurely! Last 40 lines of ${LOG_FILE}:"
    tail -n 40 "${LOG_FILE}"
    exit 1
  fi
  if curl -sf "http://localhost:8000/v1/models" >/dev/null 2>&1; then
    echo "vLLM ready after $((i * 2))s!"
    break
  fi
  sleep 2
done

if ! curl -sf "http://localhost:8000/v1/models" >/dev/null 2>&1; then
  echo "Timed out waiting for vLLM. Last 40 lines:"
  tail -n 40 "${LOG_FILE}"
  exit 1
fi

"$@"
