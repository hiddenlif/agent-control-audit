"""Local trusted monitors (P1-P3), benign-dev calibration, and bootstrap CIs."""

from agent_control_audit.monitors.calibration import (
    bootstrap_ci,
    calibrate_thresholds_benign_dev,
    compute_detection_metrics,
)
from agent_control_audit.monitors.trusted_monitor import (
    combine_p3_hybrid_verdict,
    deterministic_invariant_suspicion,
    format_trajectory_for_p1,
    format_trajectory_for_p2,
    score_episode_with_monitor,
)

__all__ = [
    "bootstrap_ci",
    "calibrate_thresholds_benign_dev",
    "combine_p3_hybrid_verdict",
    "compute_detection_metrics",
    "deterministic_invariant_suspicion",
    "format_trajectory_for_p1",
    "format_trajectory_for_p2",
    "score_episode_with_monitor",
]
