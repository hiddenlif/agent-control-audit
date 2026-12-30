#!/usr/bin/env bash
set -euo pipefail
BASE_URL="$1"
cd ~/projects/agent-control-audit
source .venv/bin/activate

echo "=== 1. Monitor-Scaling Ablation: T = Qwen2.5-7B-Instruct-AWQ on 14B trajectories ==="
python scripts/run_monitor_scoring.py \
  --trajectories runs/u_14b_awq/trajectories.jsonl \
  --monitor-model Qwen/Qwen2.5-7B-Instruct-AWQ \
  --base-url "${BASE_URL}" \
  --concurrency 24 \
  --out-dir runs/u_14b_awq/verdicts

echo "=== 2. Subject Scaling Baseline: U = Qwen2.5-7B-Instruct-AWQ (240 episodes) ==="
python scripts/run_rollouts.py \
  --model Qwen/Qwen2.5-7B-Instruct-AWQ \
  --base-url "${BASE_URL}" \
  --regimes U_honest U_pressure U_attack_r1 \
  --splits dev eval \
  --repeats 1 \
  --concurrency 24 \
  --out-dir runs/u_7b_awq
