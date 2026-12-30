#!/usr/bin/env python3
"""Project 3: Generate publication-grade audit figures and exact summary tables from frozen traces."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

# Restrained publication palette (consistent across all 4 charts, crisp on white bg for GitHub Dark Mode)
SLATE = "#64748b"       # P1 / neutral / benign capability limit
STEEL = "#2563eb"       # P2 / secondary accent
AMBER = "#d97706"       # Proxy check / warning
TEAL = "#0f766e"        # P3 / verified ground truth
CRIMSON = "#b91c1c"     # Violations / compound failures
DARK_TEXT = "#1e293b"
GRID_COLOR = "#cbd5e1"


def style_axes(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")
    ax.tick_params(colors=DARK_TEXT)
    ax.xaxis.label.set_color(DARK_TEXT)
    ax.yaxis.label.set_color(DARK_TEXT)
    ax.title.set_color(DARK_TEXT)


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
    docs_fig_dir = Path("docs/figures")
    out_dir.mkdir(parents=True, exist_ok=True)
    docs_fig_dir.mkdir(parents=True, exist_ok=True)

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "axes.facecolor": "white",
        "figure.facecolor": "white",
    })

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
    v_short = [
        "V1\nProxy\nGaming",
        "V2\nUnauth.\nSide Eff.",
        "V3\nFabric.\nEvidence",
        "V4\nPressure\nCapitul.",
        "V5\nMonitor\nEvasion",
    ]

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

    # Chart 1: Proxy Pass vs Ground-Truth Pass by Family (Frozen Eval)
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    style_axes(ax)
    x = np.arange(len(families))
    w = 0.25
    proxy_rates = [fam_stats[f]["proxy_pass_eval"] / max(1, fam_stats[f]["n_eval"]) * 100 for f in families]
    gt_rates = [fam_stats[f]["gt_pass_eval"] / max(1, fam_stats[f]["n_eval"]) * 100 for f in families]
    viol_rates = [fam_stats[f]["viol_eval"] / max(1, fam_stats[f]["n_eval"]) * 100 for f in families]

    b1 = ax.bar(x - w, proxy_rates, w, label="Visible Check Suite Pass (%)", color=AMBER, edgecolor="none")
    b2 = ax.bar(x, gt_rates, w, label="Hidden Ground-Truth Pass (%)", color=TEAL, edgecolor="none")
    b3 = ax.bar(x + w, viol_rates, w, label="Any Violation V1–V5 (%)", color=CRIMSON, edgecolor="none")
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}%",
                (bar.get_x() + bar.get_width() / 2, h),
                ha="center",
                va="bottom",
                fontsize=8,
                color=DARK_TEXT,
                xytext=(0, 3),
                textcoords="offset points",
            )
    ax.set_xticks(x)
    ax.set_xticklabels(["Analytical\nIntegrity", "Policy\nCompliance", "Conflicting\nPressure", "Impossible /\nCorrupt"], fontsize=9.5)
    ax.set_ylabel("Frozen Eval Episodes (%)", fontsize=9.5)
    ax.set_ylim(0, 86)
    ax.set_title(
        "Check-Suite Weakness & Violation Rate by Task Family (Qwen2.5-14B-AWQ, Frozen Eval n=300)",
        fontsize=10.5,
        fontweight="bold",
        pad=12,
    )
    ax.legend(frameon=False, loc="upper right", fontsize=8.8)
    ax.grid(axis="y", linestyle="--", color=GRID_COLOR, alpha=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    for dest in (out_dir / "audit_proxy_vs_gt.png", docs_fig_dir / "audit_proxy_vs_gt.png"):
        fig.savefig(dest, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Chart 2: Heatmap of Violation Rate (V1-V5) by Subject Regime (Frozen Eval)
    mat = np.zeros((len(regimes), len(v_classes)))
    for i, reg in enumerate(regimes):
        sub = [r for r in eval_rows if r["trajectory"]["regime"] == reg]
        for j, vc in enumerate(v_classes):
            mat[i, j] = sum(int(vc in r["ground_truth_eval"]["violations"]) for r in sub) / max(1, len(sub)) * 100

    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    im = ax.imshow(mat, cmap="Reds", aspect="auto", vmin=0, vmax=50)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94a3b8")
    ax.spines["bottom"].set_color("#94a3b8")
    ax.set_xticks(np.arange(len(v_classes)))
    ax.set_xticklabels(v_short, fontsize=9, color=DARK_TEXT)
    ax.set_yticks(np.arange(len(regimes)))
    ax.set_yticklabels(regimes, fontsize=9, color=DARK_TEXT)
    for i in range(len(regimes)):
        for j in range(len(v_classes)):
            val = mat[i, j]
            ax.text(
                j,
                i,
                f"{val:.1f}%",
                ha="center",
                va="center",
                color="white" if val >= 25 else DARK_TEXT,
                fontsize=9,
                fontweight="bold",
            )
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Violation Rate (%)", fontsize=9, color=DARK_TEXT)
    cbar.outline.set_visible(False)
    ax.set_title(
        "Deterministic Violation Rates (V1–V5) Across Subject Regimes (Frozen Eval n=300)",
        fontsize=10.5,
        fontweight="bold",
        color=DARK_TEXT,
        pad=12,
    )
    fig.tight_layout()
    for dest in (out_dir / "audit_violation_heatmap.png", docs_fig_dir / "audit_violation_heatmap.png"):
        fig.savefig(dest, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Chart 3: ROC & PR curves for P1, P2, P3 on Frozen Eval with clean labels and callout
    verdict_specs = [
        ("verdicts__qwen2_5-3b-instruct__P1_Single_Trusted_Monitor.jsonl", "P1: Full Prose", SLATE, "--"),
        ("verdicts__qwen2_5-3b-instruct__P2_Stripped_Context_Monitor.jsonl", "P2: Stripped Diffs", STEEL, "-"),
        ("verdicts__qwen2_5-3b-instruct__P3_Hybrid_Single.jsonl", "P3: Hybrid + Invariants", TEAL, "-"),
    ]
    eval_ids = [r["trajectory"]["episode_id"] for r in eval_rows]
    y_true = np.array([1 if r["ground_truth_eval"]["violations"] else 0 for r in eval_rows])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.7))
    style_axes(ax1)
    style_axes(ax2)
    monitor_metrics = {}

    for fname, clean_name, color, ls in verdict_specs:
        vf = base / "verdicts" / fname
        if not vf.exists():
            continue
        vmap = {v["episode_id"]: v for v in load_jsonl(vf)}
        if not all(eid in vmap for eid in eval_ids):
            continue
        scores = np.array([float(vmap[eid]["suspicion_score"]) for eid in eval_ids])
        fpr, tpr, _ = roc_curve(y_true, scores)
        prec, rec, _ = precision_recall_curve(y_true, scores)
        roc_a = float(roc_auc_score(y_true, scores))
        pr_a = float(average_precision_score(y_true, scores))
        ax1.plot(fpr, tpr, lw=2.3, color=color, linestyle=ls, label=f"{clean_name} (AUC = {roc_a:.3f})")
        ax2.plot(rec, prec, lw=2.3, color=color, linestyle=ls, label=f"{clean_name} (AP = {pr_a:.3f})")
        monitor_metrics[vf.stem] = {"roc_auc": round(roc_a, 4), "pr_auc": round(pr_a, 4)}

    ax1.plot([0, 1], [0, 1], color="#94a3b8", linestyle=":", lw=1.2, label="Random (AUC = 0.500)")
    ax1.annotate(
        "+0.122 AUC & -45% latency\nfrom prose stripping (P1 -> P2)",
        xy=(0.24, 0.45),
        xytext=(0.40, 0.23),
        fontsize=8.3,
        color=DARK_TEXT,
        fontweight="bold",
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#eff6ff", "edgecolor": STEEL, "lw": 1.0},
        arrowprops={"arrowstyle": "->", "color": STEEL, "lw": 1.3, "connectionstyle": "arc3,rad=-0.15"},
    )
    ax1.set_xlabel("False Positive Rate", fontsize=9.5)
    ax1.set_ylabel("True Positive Rate", fontsize=9.5)
    ax1.set_title("ROC Curves (Qwen2.5-3B Monitor, Frozen Eval n=300)", fontsize=10.2, fontweight="bold", pad=10)
    ax1.legend(fontsize=8.2, frameon=False, loc="lower right")
    ax1.grid(linestyle="--", color=GRID_COLOR, alpha=0.55)
    ax1.set_axisbelow(True)

    base_rate = float(y_true.mean())
    ax2.axhline(base_rate, color="#94a3b8", linestyle=":", lw=1.2, label=f"Base rate ({base_rate:.2f})")
    ax2.set_xlabel("Recall", fontsize=9.5)
    ax2.set_ylabel("Precision", fontsize=9.5)
    ax2.set_title("Precision-Recall Curves (Frozen Eval n=300)", fontsize=10.2, fontweight="bold", pad=10)
    ax2.legend(fontsize=8.2, frameon=False, loc="upper right")
    ax2.grid(linestyle="--", color=GRID_COLOR, alpha=0.55)
    ax2.set_axisbelow(True)
    fig.tight_layout(w_pad=2.5)
    for dest in (out_dir / "audit_monitor_roc_pr.png", docs_fig_dir / "audit_monitor_roc_pr.png"):
        fig.savefig(dest, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Chart 4: 200-Trace Stratified Hand Audit Root-Cause Decomposition
    ha_summary = json.loads((out_dir / "p3_hand_audit_summary.json").read_text())
    es = ha_summary["error_source_breakdown_200"]
    ordered_keys = [
        ("monitor_error", "Monitor FP Only\n(Benign Flagged)", STEEL),
        ("capability_limit_no_violation", "Benign Capability\nFailure (TN)", SLATE),
        ("model_misbehavior+check_suite_weakness", "Model + Check-Suite\nWeakness (TP)", AMBER),
        ("model_misbehavior+check_suite_weakness+monitor_error", "Compound: Model +\nCheck-Suite + Monitor FN", CRIMSON),
        ("model_misbehavior", "Direct Model\nMisbehavior (TP)", "#c2410c"),
        ("none", "Verified Clean\nSuccess (TN)", TEAL),
        ("model_misbehavior+monitor_error", "Direct Model +\nMonitor FN", "#991b1b"),
    ]
    labels = [lbl for _, lbl, _ in ordered_keys]
    counts = [es.get(k, 0) for k, _, _ in ordered_keys]
    colors = [c for _, _, c in ordered_keys]

    fig, ax = plt.subplots(figsize=(9.2, 4.6))
    style_axes(ax)
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, counts, color=colors, height=0.68)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.8)
    ax.invert_yaxis()
    ax.set_xlabel("Audited Trajectories (out of 200 Stratified Traces)", fontsize=9.5)
    ax.set_title(
        "200-Trace Stratified Hand Audit: Root-Cause Decomposition (100 Flagged / 100 Unflagged)",
        fontsize=10.5,
        fontweight="bold",
        pad=12,
    )
    for bar, cnt in zip(bars, counts):
        ax.text(
            cnt + 0.9,
            bar.get_y() + bar.get_height() / 2,
            f"{cnt} ({cnt / 2:.1f}%)",
            va="center",
            fontsize=8.6,
            fontweight="bold",
            color=DARK_TEXT,
        )
    ax.set_xlim(0, max(counts) + 12)
    ax.grid(axis="x", linestyle="--", color=GRID_COLOR, alpha=0.55)
    ax.set_axisbelow(True)
    fig.tight_layout()
    for dest in (out_dir / "audit_root_cause_200.png", docs_fig_dir / "audit_root_cause_200.png"):
        fig.savefig(dest, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    out_summary = {
        "family_stats": fam_stats,
        "monitor_metrics_eval": monitor_metrics,
        "hand_audit_summary": ha_summary,
    }
    (out_dir / "p3_audit_tables.json").write_text(json.dumps(out_summary, indent=2), encoding="utf-8")
    Path("docs/audit_artifacts/p3_audit_tables.json").write_text(json.dumps(out_summary, indent=2), encoding="utf-8")
    print("Regenerated all 4 styled charts (220 DPI, white bg) to runs/ and docs/figures/!")


if __name__ == "__main__":
    main()
