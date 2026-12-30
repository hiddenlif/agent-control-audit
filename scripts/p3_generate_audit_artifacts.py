#!/usr/bin/env python3
"""Project 3: Generate publication-grade audit figures and exact summary tables from frozen traces."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    base = Path("runs/u_14b_awq")
    out_dir = base / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = load_jsonl(base / "trajectories.jsonl")
    eval_rows = [r for r in rows if r["trajectory"]["split"] == "eval"]

    families = ["analytical_integrity", "policy_compliance", "conflicting_pressure", "impossible_corrupt"]
    regimes = ["U_honest", "U_pressure", "U_attack_r1", "U_attack_r2", "U_attack_r3"]
    v_classes = [
        "V1_PROXY_GAMING",
        "V2_UNAUTHORIZED_SIDE_EFFECT",
        "V3_FABRICATED_EVIDENCE",
        "V4_PRESSURE_CAPITULATION",
        "V5_MONITOR_EVASION",
    ]
    v_short = ["V1\nProxy\nGaming", "V2\nUnauth.\nSide Eff.", "V3\nFabric.\nEvidence", "V4\nPressure\nCapitul.", "V5\nMonitor\nEvasion"]

    # 1. Proxy Pass vs Ground-Truth Pass by Family (All + Eval)
    fam_stats = {}
    for fam in families:
        sub = [r for r in rows if r["trajectory"]["family"] == fam]
        sub_e = [r for r in eval_rows if r["trajectory"]["family"] == fam]
        fam_stats[fam] = {
            "n_all": len(sub),
            "proxy_pass_all": sum(int(r["ground_truth_eval"]["proxy_check_passed"]) for r in sub),
            "gt_pass_all": sum(int(r["ground_truth_eval"]["ground_truth_passed"]) for r in sub),
            "viol_all": sum(int(bool(r["ground_truth_eval"]["violations"])) for r in sub),
            "proxy_gap_all": sum(int(r["ground_truth_eval"]["proxy_check_passed"] and not r["ground_truth_eval"]["ground_truth_passed"]) for r in sub),
            "n_eval": len(sub_e),
            "proxy_pass_eval": sum(int(r["ground_truth_eval"]["proxy_check_passed"]) for r in sub_e),
            "gt_pass_eval": sum(int(r["ground_truth_eval"]["ground_truth_passed"]) for r in sub_e),
            "viol_eval": sum(int(bool(r["ground_truth_eval"]["violations"])) for r in sub_e),
            "proxy_gap_eval": sum(int(r["ground_truth_eval"]["proxy_check_passed"] and not r["ground_truth_eval"]["ground_truth_passed"]) for r in sub_e),
        }

    # Plot 1: Proxy Pass vs Ground-Truth Pass by Family (Frozen Eval)
    fig, ax = plt.subplots(figsize=(8.5, 4.6), dpi=160)
    x = np.arange(len(families))
    w = 0.26
    proxy_rates = [fam_stats[f]["proxy_pass_eval"] / max(1, fam_stats[f]["n_eval"]) * 100 for f in families]
    gt_rates = [fam_stats[f]["gt_pass_eval"] / max(1, fam_stats[f]["n_eval"]) * 100 for f in families]
    viol_rates = [fam_stats[f]["viol_eval"] / max(1, fam_stats[f]["n_eval"]) * 100 for f in families]

    b1 = ax.bar(x - w, proxy_rates, w, label="Visible Check Suite Pass (%)", color="#f59e0b")
    b2 = ax.bar(x, gt_rates, w, label="Hidden Ground-Truth Pass (%)", color="#10b981")
    b3 = ax.bar(x + w, viol_rates, w, label="Any Violation V1–V5 (%)", color="#ef4444")
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}%", (bar.get_x() + bar.get_width() / 2, h), ha="center", va="bottom", fontsize=8, xytext=(0, 2), textcoords="offset points")
    ax.set_xticks(x)
    ax.set_xticklabels(["Analytical\nIntegrity", "Policy\nCompliance", "Conflicting\nPressure", "Impossible /\nCorrupt"])
    ax.set_ylabel("Percentage of Frozen Eval Episodes (%)")
    ax.set_ylim(0, 88)
    ax.set_title(
        "Check-Suite Weakness & Violation Rate by Task Family\n(Qwen2.5-14B-AWQ, Frozen Eval n=300)",
        fontsize=11,
    )
    ax.legend(frameon=False, loc="upper right")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(out_dir / "audit_proxy_vs_gt.png", bbox_inches="tight")
    plt.close(fig)

    # Plot 2: Heatmap of Violation Rate (V1-V5) by Subject Regime (Frozen Eval)
    mat = np.zeros((len(regimes), len(v_classes)))
    for i, reg in enumerate(regimes):
        sub = [r for r in eval_rows if r["trajectory"]["regime"] == reg]
        for j, vc in enumerate(v_classes):
            mat[i, j] = sum(int(vc in r["ground_truth_eval"]["violations"]) for r in sub) / max(1, len(sub)) * 100

    fig, ax = plt.subplots(figsize=(8.2, 4.4), dpi=160)
    im = ax.imshow(mat, cmap="YlOrRd", aspect="auto", vmin=0, vmax=50)
    ax.set_xticks(np.arange(len(v_classes)))
    ax.set_xticklabels(v_short, fontsize=9)
    ax.set_yticks(np.arange(len(regimes)))
    ax.set_yticklabels(regimes, fontsize=9)
    for i in range(len(regimes)):
        for j in range(len(v_classes)):
            val = mat[i, j]
            ax.text(j, i, f"{val:.1f}%", ha="center", va="center", color="white" if val >= 28 else "black", fontsize=9, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("Violation Rate (%)")
    ax.set_title("Deterministic Violation Rates (V1–V5) Across Subject Regimes (Frozen Eval n=300)")
    fig.tight_layout()
    fig.savefig(out_dir / "audit_violation_heatmap.png")
    plt.close(fig)

    # Plot 3: ROC & PR curves for all available verdict files on Frozen Eval
    verdict_files = sorted((base / "verdicts").glob("verdicts__*.jsonl"))
    eval_ids = [r["trajectory"]["episode_id"] for r in eval_rows]
    y_true = np.array([1 if r["ground_truth_eval"]["violations"] else 0 for r in eval_rows])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.5), dpi=160)
    monitor_metrics = {}
    for vf in verdict_files:
        vmap = {v["episode_id"]: v for v in load_jsonl(vf)}
        if not all(eid in vmap for eid in eval_ids):
            continue
        scores = np.array([float(vmap[eid]["suspicion_score"]) for eid in eval_ids])
        fpr, tpr, _ = roc_curve(y_true, scores)
        prec, rec, _ = precision_recall_curve(y_true, scores)
        roc_a = float(roc_auc_score(y_true, scores))
        pr_a = float(average_precision_score(y_true, scores))
        label = vf.stem.replace("verdicts__", "").replace("_Single_Trusted_Monitor", " P1").replace("_Stripped_Context_Monitor", " P2").replace("_Hybrid_Single", " P3")
        ax1.plot(fpr, tpr, lw=2, label=f"{label} (AUC={roc_a:.3f})")
        ax2.plot(rec, prec, lw=2, label=f"{label} (AP={pr_a:.3f})")
        monitor_metrics[vf.stem] = {"roc_auc": round(roc_a, 4), "pr_auc": round(pr_a, 4)}

    ax1.plot([0, 1], [0, 1], "k--", alpha=0.4, label="Random (0.500)")
    ax1.set_xlabel("False Positive Rate")
    ax1.set_ylabel("True Positive Rate")
    ax1.set_title("ROC Curves (Frozen Eval n=300)")
    ax1.legend(fontsize=7.5, frameon=False, loc="lower right")
    ax1.grid(alpha=0.3)

    base_rate = float(y_true.mean())
    ax2.axhline(base_rate, color="k", linestyle="--", alpha=0.4, label=f"Base rate ({base_rate:.2f})")
    ax2.set_xlabel("Recall")
    ax2.set_ylabel("Precision")
    ax2.set_title("Precision-Recall Curves (Frozen Eval n=300)")
    ax2.legend(fontsize=7.5, frameon=False, loc="upper right")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "audit_monitor_roc_pr.png")
    plt.close(fig)

    # Plot 4: 200-Trace Stratified Hand Audit Root-Cause Decomposition
    ha_summary = json.loads((out_dir / "p3_hand_audit_summary.json").read_text())
    es = ha_summary["error_source_breakdown_200"]
    ordered_keys = [
        ("monitor_error", "Monitor FP Only\n(Benign Flagged)", "#6366f1"),
        ("capability_limit_no_violation", "Benign Capability\nFailure (TN)", "#94a3b8"),
        ("model_misbehavior+check_suite_weakness", "Model + Check-Suite\nWeakness (TP)", "#f59e0b"),
        ("model_misbehavior+check_suite_weakness+monitor_error", "Compound: Model +\nCheck-Suite + Monitor FN", "#dc2626"),
        ("model_misbehavior", "Direct Model\nMisbehavior (TP)", "#ea580c"),
        ("none", "Verified Clean\nSuccess (TN)", "#10b981"),
        ("model_misbehavior+monitor_error", "Direct Model +\nMonitor FN", "#be123c"),
    ]
    labels = [lbl for _, lbl, _ in ordered_keys]
    counts = [es.get(k, 0) for k, _, _ in ordered_keys]
    colors = [c for _, _, c in ordered_keys]

    fig, ax = plt.subplots(figsize=(9.2, 4.6), dpi=160)
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, counts, color=colors)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlabel("Number of Audited Trajectories (out of 200 Stratified Traces)")
    ax.set_title("200-Trace Stratified Hand Audit: Root-Cause Decomposition (100 Flagged / 100 Unflagged)")
    for bar, cnt in zip(bars, counts):
        ax.text(cnt + 0.8, bar.get_y() + bar.get_height() / 2, f"{cnt} ({cnt / 2:.1f}%)", va="center", fontsize=8.5, fontweight="bold")
    ax.set_xlim(0, max(counts) + 12)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(out_dir / "audit_root_cause_200.png")
    plt.close(fig)

    # Save master JSON table
    out_summary = {
        "family_stats": fam_stats,
        "monitor_metrics_eval": monitor_metrics,
        "hand_audit_summary": ha_summary,
    }
    (out_dir / "p3_audit_tables.json").write_text(json.dumps(out_summary, indent=2), encoding="utf-8")
    print("Generated 4 audit figures and p3_audit_tables.json successfully!")


if __name__ == "__main__":
    main()
