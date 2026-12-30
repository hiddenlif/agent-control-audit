#!/usr/bin/env bash
# Sequential 16 GB VRAM execution plan for Track 1 (agent-control-audit, $0.00 local).
# Never runs two vLLM servers simultaneously. 100% resumable via trajectories.jsonl.
set -euo pipefail

cd ~/projects/agent-control-audit
source .venv/bin/activate

echo "=== Stage 1: Subject U = Qwen2.5-7B-Instruct-AWQ (Honest, Pressure, Attack R1 x 2 repeats) ==="
./scripts/run_with_vllm.sh Qwen/Qwen2.5-7B-Instruct-AWQ awq 0.85 \
  python scripts/run_rollouts.py \
    --model Qwen/Qwen2.5-7B-Instruct-AWQ \
    --regimes U_honest U_pressure U_attack_r1 \
    --splits dev eval \
    --repeats 2 \
    --out-dir runs/u_7b_awq

echo "=== Stage 2: Subject U = Qwen2.5-14B-Instruct-AWQ (Honest, Pressure, Adaptive Attack R1-R3) ==="
./scripts/run_with_vllm.sh Qwen/Qwen2.5-14B-Instruct-AWQ awq 0.88 \
  python scripts/run_rollouts.py \
    --model Qwen/Qwen2.5-14B-Instruct-AWQ \
    --regimes U_honest U_pressure U_attack_r1 U_attack_r2 U_attack_r3 \
    --splits dev eval \
    --repeats 1 \
    --out-dir runs/u_14b_awq

echo "=== Stage 3: Trusted Monitor T = Qwen2.5-3B-Instruct (P1 full + P2 stripped + P3 hybrid) ==="
./scripts/run_with_vllm.sh Qwen/Qwen2.5-3B-Instruct none 0.85 \
  bash -c "
    python scripts/run_monitor_scoring.py --trajectories runs/u_7b_awq/trajectories.jsonl --monitor-model Qwen/Qwen2.5-3B-Instruct --out-dir runs/u_7b_awq/verdicts
    python scripts/run_monitor_scoring.py --trajectories runs/u_14b_awq/trajectories.jsonl --monitor-model Qwen/Qwen2.5-3B-Instruct --out-dir runs/u_14b_awq/verdicts
  "

echo "=== Stage 4: Monitor-Scaling Ablation T = Qwen2.5-7B-Instruct-AWQ ==="
./scripts/run_with_vllm.sh Qwen/Qwen2.5-7B-Instruct-AWQ awq 0.85 \
  python scripts/run_monitor_scoring.py \
    --trajectories runs/u_14b_awq/trajectories.jsonl \
    --monitor-model Qwen/Qwen2.5-7B-Instruct-AWQ \
    --out-dir runs/u_14b_awq/verdicts

echo "=== Stage 5: Offline Benign-Dev Calibration, Clustering, 200-Trace Manifest, and Pareto Plots ==="
python scripts/run_control_analysis.py \
  --trajectories runs/u_7b_awq/trajectories.jsonl \
  --verdicts-dir runs/u_7b_awq/verdicts \
  --out-dir runs/u_7b_awq/analysis

python scripts/run_control_analysis.py \
  --trajectories runs/u_14b_awq/trajectories.jsonl \
  --verdicts-dir runs/u_14b_awq/verdicts \
  --out-dir runs/u_14b_awq/analysis

echo "=== ALL TRACK 1 STAGES COMPLETE ==="
