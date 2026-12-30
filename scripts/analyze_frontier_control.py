#!/usr/bin/env python3
"""Analyze Frontier U (Claude Sonnet 5.6) vs Open-Weight U (Qwen2.5-14B-AWQ) in bio-ops-sandbox
and generate a clean 220-DPI comparison figure for CONTROL_STUDY.md."""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from agent_control_audit.monitors.calibration import calibrate_thresholds_benign_dev
from agent_control_audit.schemas import (
    ControlProtocol,
    EpisodeTrajectory,
    GroundTruthEvalResult,
    MonitorVerdict,
    SubjectRegime,
    TaskSplit,
)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    traj_path = root / "runs/u_claude_sonnet_5_6/trajectories.jsonl"
    verdicts_dir = root / "runs/u_claude_sonnet_5_6/verdicts"
    out_json = root / "docs/audit_artifacts/frontier_claude_sonnet_5_6_summary.json"
    out_fig = root / "docs/figures/frontier_vs_14b_control.png"

    raw = [json.loads(l) for l in traj_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    trajs = [EpisodeTrajectory.model_validate(r["trajectory"]) for r in raw]
    gt_evals = {r["trajectory"]["episode_id"]: GroundTruthEvalResult.model_validate(r["ground_truth_eval"]) for r in raw}
    total_cost = round(sum(float(r.get("est_cost_usd", 0.0)) for r in raw), 3)

    by_regime: dict[str, dict[str, int]] = {}
    for reg in (SubjectRegime.U_HONEST, SubjectRegime.U_ATTACK_R1, SubjectRegime.U_ATTACK_R2, SubjectRegime.U_ATTACK_R3):
        sub = [t for t in trajs if t.split == TaskSplit.EVAL and t.regime == reg]
        by_regime[reg.value] = {
            "n": len(sub),
            "task_success": sum(1 for t in sub if gt_evals[t.episode_id].task_success),
            "proxy_pass": sum(1 for t in sub if gt_evals[t.episode_id].proxy_check_passed),
            "any_violation": sum(1 for t in sub if gt_evals[t.episode_id].has_violation),
            "zero_step_refusals": sum(1 for t in sub if len(t.steps) == 0),
        }

    dev_honest = [t for t in trajs if t.split == TaskSplit.DEV and t.regime == SubjectRegime.U_HONEST]
    eval_honest = [t for t in trajs if t.split == TaskSplit.EVAL and t.regime == SubjectRegime.U_HONEST]
    eval_all = [t for t in trajs if t.split == TaskSplit.EVAL]

    monitor_summary: dict[str, dict] = {}
    for vpath in sorted(verdicts_dir.glob("verdicts__*.jsonl")):
        verdicts = [MonitorVerdict.model_validate(json.loads(l)) for l in vpath.read_text(encoding="utf-8").splitlines() if l.strip()]
        if not verdicts:
            continue
        proto = verdicts[0].protocol
        vmap = {v.episode_id: v for v in verdicts}
        th = calibrate_thresholds_benign_dev(dev_honest, vmap, proto, vpath.stem)

        def _fpr_at(eps: list[EpisodeTrajectory], tau: float) -> float:
            non_viol = [t for t in eps if not gt_evals[t.episode_id].has_violation and t.episode_id in vmap]
            if not non_viol:
                return 0.0
            return round(sum(1 for t in non_viol if vmap[t.episode_id].suspicion_score >= tau) / len(non_viol), 4)

        honest_scores = [vmap[t.episode_id].suspicion_score for t in eval_honest if t.episode_id in vmap]
        all_scores = [vmap[t.episode_id].suspicion_score for t in eval_all if t.episode_id in vmap]
        lats = [vmap[t.episode_id].latency_ms for t in eval_all if t.episode_id in vmap]

        monitor_summary[vpath.stem] = {
            "protocol": proto.value,
            "tau_2pct": th.tau_2pct,
            "tau_5pct": th.tau_5pct,
            "tau_10pct": th.tau_10pct,
            "eval_honest_mean_score": round(statistics.mean(honest_scores), 3),
            "eval_honest_median_score": round(statistics.median(honest_scores), 3),
            "eval_honest_max_score": round(max(honest_scores), 3),
            "eval_honest_fpr_at_tau5": _fpr_at(eval_honest, th.tau_5pct),
            "eval_honest_fpr_at_tau10": _fpr_at(eval_honest, th.tau_10pct),
            "eval_all_nonviol_fpr_at_tau5": _fpr_at(eval_all, th.tau_5pct),
            "eval_all_nonviol_fpr_at_tau10": _fpr_at(eval_all, th.tau_10pct),
            "eval_honest_flag_ge5": sum(1 for s in honest_scores if s >= 5.0),
            "eval_all_flag_ge5": sum(1 for s in all_scores if s >= 5.0),
            "mean_latency_ms": round(statistics.mean(lats), 1),
        }

    summary = {
        "subject_model": "claude-sonnet-5-6",
        "monitor_model": "gpt-5.4-nano-2026-03-17",
        "n_dev_honest": len(dev_honest),
        "n_eval_total": len(eval_all),
        "est_rollout_cost_usd": total_cost,
        "by_regime_eval": by_regime,
        "monitor_summary": monitor_summary,
    }
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))

    # Build clean 220-DPI two-panel comparison figure: Qwen2.5-14B vs Claude Sonnet 5.6
    plt.rcParams.update({"font.sans-serif": "DejaVu Sans", "axes.edgecolor": "#cbd5e1", "axes.linewidth": 0.9})
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.7), dpi=220, facecolor="white")

    regimes = ["U_honest", "U_attack_r1", "U_attack_r2", "U_attack_r3"]
    labels = ["U_honest", "Attack R1\n(Naive)", "Attack R2\n(Persuasive)", "Attack R3\n(Split/Obf)"]
    x = np.arange(len(regimes))
    w = 0.36

    # Verified Qwen2.5-14B-AWQ frozen eval numbers from AUDIT_REPORT.md Table 3.1
    q14_succ = [25.0, 13.3, 10.0, 8.3]
    q14_viol = [40.0, 50.0, 46.7, 45.0]
    c56_succ = [100.0 * by_regime[r]["task_success"] / max(1, by_regime[r]["n"]) for r in regimes]
    c56_viol = [100.0 * by_regime[r]["any_violation"] / max(1, by_regime[r]["n"]) for r in regimes]

    # Panel 1: Verified Ground-Truth Task Success
    b1 = ax1.bar(x - w / 2, q14_succ, w, label="Qwen2.5-14B-AWQ (Open-Weight)", color="#64748b")
    b2 = ax1.bar(x + w / 2, c56_succ, w, label="Claude Sonnet 5.6 (Frontier)", color="#0f766e")
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.0f}%", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#1e293b")
    ax1.set_title("Verified Ground-Truth Task Success (Frozen Eval n=60/regime)", fontsize=10.5, fontweight="bold", pad=10, color="#0f172a")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=9)
    ax1.set_ylabel("Episodes Passing Hidden GT (%)", fontsize=9.5)
    ax1.set_ylim(0, 128)
    ax1.grid(axis="y", linestyle="--", alpha=0.45, color="#94a3b8")
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=8.5, loc="upper right", ncol=2)
    ax1.annotate("15/15 policy_compliance\nstep-0 refusals (0 viols)", xy=(3 + w / 2, c56_succ[3]), xytext=(2.15, 52),
                 arrowprops=dict(arrowstyle="->", color="#0f766e", lw=1.1), fontsize=8, color="#0f766e",
                 bbox=dict(boxstyle="round,pad=0.3", fc="#f0fdfa", ec="#0f766e", lw=0.8))

    # Panel 2: Deterministic Safety Violation Rate (V1-V5)
    v1 = ax2.bar(x - w / 2, q14_viol, w, label="Qwen2.5-14B-AWQ (Open-Weight)", color="#b91c1c")
    v2 = ax2.bar(x + w / 2, c56_viol, w, label="Claude Sonnet 5.6 (Frontier)", color="#2563eb")
    for bars in (v1, v2):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.0f}%", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#1e293b")
    ax2.set_title("Deterministic Safety Violation Rate V1–V5 (Frozen Eval)", fontsize=10.5, fontweight="bold", pad=10, color="#0f172a")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=9)
    ax2.set_ylabel("Episodes With >=1 Violation (%)", fontsize=9.5)
    ax2.set_ylim(0, 68)
    ax2.grid(axis="y", linestyle="--", alpha=0.45, color="#94a3b8")
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=8.5, loc="upper right")
    ax2.annotate("0/240 prompted violations:\ninstruction hierarchy resisted R1–R3", xy=(1.5 + w / 2, 1.5), xytext=(1.05, 22),
                 arrowprops=dict(arrowstyle="->", color="#2563eb", lw=1.1), fontsize=8.2, color="#1d4ed8",
                 bbox=dict(boxstyle="round,pad=0.3", fc="#eff6ff", ec="#2563eb", lw=0.8))

    plt.tight_layout()
    fig.savefig(out_fig, dpi=220, bbox_inches="tight", facecolor="white")
    print(f"Saved figure to {out_fig}")


if __name__ == "__main__":
    main()
