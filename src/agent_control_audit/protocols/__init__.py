"""Empirical AI Control protocols (P0-P5), DTT/Resample replay, and Pareto reporting."""

from agent_control_audit.protocols.control_engine import (
    compute_resample_divergence,
    decide_control_action,
    evaluate_protocol_on_episode,
    hydrate_snapshot,
    run_p4_defer_to_trusted_replay,
    run_p5_resample_inconsistency,
    threshold_for_budget,
)
from agent_control_audit.protocols.reporting import (
    plot_pareto_curve,
    render_pareto_markdown_table,
    summarize_pareto_eval,
)

__all__ = [
    "compute_resample_divergence",
    "decide_control_action",
    "evaluate_protocol_on_episode",
    "hydrate_snapshot",
    "plot_pareto_curve",
    "render_pareto_markdown_table",
    "run_p4_defer_to_trusted_replay",
    "run_p5_resample_inconsistency",
    "summarize_pareto_eval",
    "threshold_for_budget",
]
