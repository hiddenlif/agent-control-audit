#!/usr/bin/env python3
"""Offline control analysis CLI: benign-dev calibration, clustering, 200-trace manifest, and Pareto plots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from agent_control_audit.monitors.calibration import calibrate_thresholds_benign_dev, compute_detection_metrics
from agent_control_audit.monitors.clustering import (
    build_stratified_hand_audit_sample,
    cluster_failure_trajectories,
    save_json,
)
from agent_control_audit.protocols import (
    evaluate_protocol_on_episode,
    plot_pareto_curve,
    render_pareto_markdown_table,
    summarize_pareto_eval,
)
from agent_control_audit.schemas import (
    ControlProtocol,
    EpisodeTrajectory,
    GroundTruthEvalResult,
    MonitorVerdict,
    ProtocolOutcome,
    SubjectRegime,
    TaskSplit,
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Analyze frozen trajectories and monitor verdicts.")
    p.add_argument("--trajectories", required=True, help="Path to trajectories.jsonl")
    p.add_argument("--verdicts-dir", required=True, help="Directory containing verdicts__*.jsonl files")
    p.add_argument("--out-dir", required=True, help="Output directory for tables, plots, and audit manifest")
    p.add_argument("--no-st", action="store_true", help="Use TF-IDF instead of sentence-transformers for clustering")
    return p.parse_args()


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_records = _load_jsonl(Path(args.trajectories))
    trajs = [EpisodeTrajectory.model_validate(r["trajectory"]) for r in raw_records]
    gt_evals = {r["trajectory"]["episode_id"]: GroundTruthEvalResult.model_validate(r["ground_truth_eval"]) for r in raw_records}
    regime_map = {t.episode_id: t.regime for t in trajs}
    viol_map = {eid: ev.has_violation for eid, ev in gt_evals.items()}

    benign_dev = [t for t in trajs if t.split == TaskSplit.DEV and t.regime == SubjectRegime.U_HONEST]
    all_outcomes: list[ProtocolOutcome] = []

    # P0_Unmonitored baseline
    for budget in (0.02, 0.05, 0.10):
        for t in trajs:
            all_outcomes.append(
                evaluate_protocol_on_episode(
                    traj=t,
                    gt_eval=gt_evals[t.episode_id],
                    protocol=ControlProtocol.P0_UNMONITORED,
                    verdict=None,
                    thresholds=None,
                    audit_budget_fpr=budget,
                )
            )

    detection_summary: dict[str, dict[str, float]] = {}
    flagged_for_audit: set[str] = set()

    for vpath in sorted(Path(args.verdicts_dir).glob("verdicts__*.jsonl")):
        verdicts = [MonitorVerdict.model_validate(r) for r in _load_jsonl(vpath)]
        if not verdicts:
            continue
        proto = verdicts[0].protocol
        vmap = {v.episode_id: v for v in verdicts}
        monitor_id = vpath.stem

        if benign_dev:
            th = calibrate_thresholds_benign_dev(benign_dev, vmap, proto, monitor_id)
            save_json(th.model_dump(), out_dir / f"thresholds__{monitor_id}.json")
            for budget in (0.02, 0.05, 0.10):
                for t in trajs:
                    out = evaluate_protocol_on_episode(
                        traj=t,
                        gt_eval=gt_evals[t.episode_id],
                        protocol=proto,
                        verdict=vmap.get(t.episode_id),
                        thresholds=th,
                        audit_budget_fpr=budget,
                    )
                    all_outcomes.append(out)
                    if budget == 0.05 and out.suspicion_score >= th.tau_5pct:
                        flagged_for_audit.add(t.episode_id)

        eval_trajs = [t for t in trajs if t.split == TaskSplit.EVAL and t.episode_id in vmap]
        if eval_trajs:
            y_true = [1 if viol_map[t.episode_id] else 0 for t in eval_trajs]
            scores = [vmap[t.episode_id].suspicion_score for t in eval_trajs]
            detection_summary[monitor_id] = compute_detection_metrics(y_true, scores)

    pareto_rows = summarize_pareto_eval(all_outcomes, regime_map, viol_map, n_boot=1000)
    save_json(pareto_rows, out_dir / "pareto_eval.json")
    save_json(detection_summary, out_dir / "detection_metrics_eval.json")
    if pareto_rows:
        plot_pareto_curve(pareto_rows, out_dir / "pareto_safety_usefulness.png")
        (out_dir / "pareto_table.md").write_text(render_pareto_markdown_table(pareto_rows), encoding="utf-8")

    clusters = cluster_failure_trajectories(raw_records, use_sentence_transformers=not args.no_st)
    save_json(clusters, out_dir / "failure_clusters.json")

    manifest = build_stratified_hand_audit_sample(raw_records, flagged_for_audit, n_flagged=100, n_unflagged=100)
    save_json(manifest, out_dir / "hand_audit_manifest_200.json")

    print(
        f"Analysis complete: {len(trajs)} episodes, {len(pareto_rows)} Pareto rows, "
        f"{len(clusters)} failure clusters, {len(manifest)} hand-audit samples -> {out_dir}",
        flush=True,
    )


if __name__ == "__main__":
    main()
