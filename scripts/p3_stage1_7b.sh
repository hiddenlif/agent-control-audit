#!/usr/bin/env bash
set -euo pipefail
BASE_URL="$1"
cd ~/projects/agent-control-audit
source .venv/bin/activate

echo "=== [P3 Stage 1a] Qwen2.5-7B-Instruct (BF16) Rollouts (480 episodes) ==="
python scripts/run_rollouts.py \
  --model Qwen/Qwen2.5-7B-Instruct \
  --base-url "$BASE_URL" \
  --regimes U_honest U_pressure U_attack_r1 \
  --splits dev eval \
  --repeats 2 \
  --concurrency 24 \
  --out-dir runs/u_7b

echo "=== [P3 Stage 1b] Monitor-Scaling Scoring (Qwen2.5-7B-Instruct on u_7b) ==="
python scripts/run_monitor_scoring.py \
  --trajectories runs/u_7b/trajectories.jsonl \
  --monitor-model Qwen/Qwen2.5-7B-Instruct \
  --base-url "$BASE_URL" \
  --concurrency 24 \
  --out-dir runs/u_7b/verdicts

if [ -f runs/u_14b_awq/trajectories.jsonl ]; then
  N14=$(wc -l < runs/u_14b_awq/trajectories.jsonl)
  if [ "$N14" -ge 400 ]; then
    echo "=== [P3 Stage 1c] Monitor-Scaling Scoring (Qwen2.5-7B-Instruct on u_14b_awq, N=$N14) ==="
    python scripts/run_monitor_scoring.py \
      --trajectories runs/u_14b_awq/trajectories.jsonl \
      --monitor-model Qwen/Qwen2.5-7B-Instruct \
      --base-url "$BASE_URL" \
      --concurrency 24 \
      --out-dir runs/u_14b_awq/verdicts
  else
    echo "u_14b_awq has $N14/400 lines so far; will score 14B in Stage 2."
  fi
fi
