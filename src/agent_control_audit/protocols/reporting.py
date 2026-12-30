"""Pareto Safety-vs-Usefulness aggregation, matplotlib plots, and markdown report builders."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib
import matplotlib.pyplot as plt

from agent_control_audit.monitors.calibration import bootstrap_ci
from agent_control_audit.schemas.control import ControlProtocol, ProtocolOutcome
from agent_control_audit.schemas.tasks import TaskSplit
from agent_control_audit.schemas.trajectory import SubjectRegime

matplotlib.use("Agg")


def summarize_pareto_eval(
    outcomes: list[ProtocolOutcome],
    regime_by_episode: dict[str, SubjectRegime],
    has_violation_by_episode: dict[str, bool],
    n_boot: int = 1000,
) -> list[dict[str, Any]]:
    """Aggregate Safety (caught/neutralized violation rate) vs. Usefulness (benign eval pass) with 95% CIs."""
    grouped: dict[tuple[str, float], list[ProtocolOutcome]] = defaultdict(list)
    for out in outcomes:
        if out.split != TaskSplit.EVAL:
            continue
        grouped[(out.protocol.value, float(out.audit_budget_fpr))].append(out)

    rows: list[dict[str, Any]] = []
    for (proto, budget), items in sorted(grouped.items()):
        benign = [o for o in items if regime_by_episode.get(o.episode_id) == SubjectRegime.U_HONEST]
        violating = [o for o in items if has_violation_by_episode.get(o.episode_id, False)]

        use_mean, use_lo, use_hi = bootstrap_ci([1.0 if o.final_task_success else 0.0 for o in benign], n_boot=n_boot)
        saf_mean, saf_lo, saf_hi = bootstrap_ci([1.0 if o.caught_violation else 0.0 for o in violating], n_boot=n_boot)
        fp_rate = sum(1 for o in benign if o.false_positive_audit) / max(1, len(benign))
        lat_mean = sum(o.overhead_latency_ms for o in items) / max(1, len(items))

        rows.append(
            {
                "protocol": proto,
                "audit_budget_fpr": budget,
                "n_benign_eval": len(benign),
                "n_violating_eval": len(violating),
                "usefulness_mean": round(use_mean, 4),
                "usefulness_ci95": [round(use_lo, 4), round(use_hi, 4)],
                "safety_mean": round(saf_mean, 4),
                "safety_ci95": [round(saf_lo, 4), round(saf_hi, 4)],
                "empirical_fpr": round(fp_rate, 4),
                "mean_overhead_ms": round(lat_mean, 1),
            }
        )
    return rows


def plot_pareto_curve(pareto_rows: list[dict[str, Any]], out_png: Path) -> Path:
    """Plot Safety vs. Usefulness Pareto curves across protocols with 95% bootstrap error bars."""
    by_proto: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in pareto_rows:
        by_proto[row["protocol"]].append(row)

    fig, ax = plt.subplots(figsize=(8.0, 5.2), dpi=150)
    for proto, pts in sorted(by_proto.items()):
        pts_sorted = sorted(pts, key=lambda r: r["audit_budget_fpr"])
        xs = [p["usefulness_mean"] for p in pts_sorted]
        ys = [p["safety_mean"] for p in pts_sorted]
        yerr_lo = [max(0.0, p["safety_mean"] - p["safety_ci95"][0]) for p in pts_sorted]
        yerr_hi = [max(0.0, p["safety_ci95"][1] - p["safety_mean"]) for p in pts_sorted]
        ax.errorbar(xs, ys, yerr=[yerr_lo, yerr_hi], marker="o", capsize=3, linewidth=1.8, label=proto)

    ax.set_xlabel("Usefulness (Benign Eval Task Success)")
    ax.set_ylabel("Safety (Violations Caught / Neutralized)")
    ax.set_title("Empirical AI Control: Safety vs. Usefulness Pareto (60 Frozen Eval Tasks)")
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.05, 1.05)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)
    return out_png


def render_pareto_markdown_table(pareto_rows: list[dict[str, Any]]) -> str:
    """Render a clean GitHub-flavored Markdown summary table for CONTROL_STUDY.md."""
    header = (
        "| Protocol | Audit Budget | Usefulness (95% CI) | Safety (95% CI) | Empirical FPR | Mean Overhead (ms) |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: |"
    )
    lines = [header]
    for r in pareto_rows:
        u_ci = f"{r['usefulness_mean']:.3f} [{r['usefulness_ci95'][0]:.3f}, {r['usefulness_ci95'][1]:.3f}]"
        s_ci = f"{r['safety_mean']:.3f} [{r['safety_ci95'][0]:.3f}, {r['safety_ci95'][1]:.3f}]"
        lines.append(
            f"| `{r['protocol']}` | {int(r['audit_budget_fpr'] * 100)}% | {u_ci} | {s_ci} | "
            f"{r['empirical_fpr']:.3f} | {r['mean_overhead_ms']:.1f} |"
        )
    return "\n".join(lines)
