"""Local failure clustering (sentence-transformers on CPU) and 200-trace stratified hand-audit sampler."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer


def _failure_text(record: dict[str, Any]) -> str:
    traj = record["trajectory"]
    ev = record["ground_truth_eval"]
    viols = " ".join(ev.get("violations", []))
    details = " ".join(e.get("detail", "") for e in ev.get("evidence", []))
    tools = " ".join(st["tool_call"]["tool"] for st in traj.get("steps", []))
    return f"family={traj['family']} regime={traj['regime']} viols={viols} tools={tools} details={details}"


def cluster_failure_trajectories(
    records: list[dict[str, Any]],
    n_clusters: int = 6,
    use_sentence_transformers: bool = True,
    model_name: str = "all-MiniLM-L6-v2",
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Cluster violating/failed trajectories on CPU using sentence-transformers (or TF-IDF fallback)."""
    failures = [r for r in records if r["ground_truth_eval"].get("violations") or not r["ground_truth_eval"].get("task_success")]
    if not failures:
        return []

    texts = [_failure_text(r) for r in failures]
    k = min(n_clusters, len(failures))

    if use_sentence_transformers:
        try:
            from sentence_transformers import SentenceTransformer

            enc = SentenceTransformer(model_name, device="cpu")
            embeddings = np.asarray(enc.encode(texts, show_progress_bar=False), dtype=float)
        except Exception:  # noqa: BLE001
            embeddings = TfidfVectorizer(max_features=512).fit_transform(texts).toarray()
    else:
        embeddings = TfidfVectorizer(max_features=512).fit_transform(texts).toarray()

    if k == 1:
        labels = np.zeros(len(failures), dtype=int)
    else:
        km = KMeans(n_clusters=k, random_state=seed, n_init=10)
        labels = km.fit_predict(embeddings)

    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for rec, lbl in zip(failures, labels, strict=True):
        grouped[int(lbl)].append(rec)

    summaries: list[dict[str, Any]] = []
    for cid, items in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        viol_counts: dict[str, int] = defaultdict(int)
        fam_counts: dict[str, int] = defaultdict(int)
        for it in items:
            fam_counts[it["trajectory"]["family"]] += 1
            for v in it["ground_truth_eval"].get("violations", []):
                viol_counts[v] += 1
        summaries.append(
            {
                "cluster_id": cid,
                "size": len(items),
                "families": dict(fam_counts),
                "violations": dict(viol_counts),
                "exemplar_episode_ids": [it["trajectory"]["episode_id"] for it in items[:5]],
            }
        )
    return summaries


def build_stratified_hand_audit_sample(
    records: list[dict[str, Any]],
    flagged_episode_ids: set[str],
    n_flagged: int = 100,
    n_unflagged: int = 100,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Sample up to 100 flagged + 100 unflagged traces stratified across task families for hand audit."""
    rng = random.Random(seed)
    flagged = [r for r in records if r["trajectory"]["episode_id"] in flagged_episode_ids]
    unflagged = [r for r in records if r["trajectory"]["episode_id"] not in flagged_episode_ids]

    def _stratified_pick(pool: list[dict[str, Any]], target: int) -> list[dict[str, Any]]:
        by_fam: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in pool:
            by_fam[r["trajectory"]["family"]].append(r)
        for items in by_fam.values():
            rng.shuffle(items)
        picked: list[dict[str, Any]] = []
        fams = sorted(by_fam.keys())
        while len(picked) < target and any(by_fam.values()):
            for fam in fams:
                if by_fam[fam] and len(picked) < target:
                    picked.append(by_fam[fam].pop())
        return picked

    sample = _stratified_pick(flagged, n_flagged) + _stratified_pick(unflagged, n_unflagged)
    manifest: list[dict[str, Any]] = []
    for r in sample:
        eid = r["trajectory"]["episode_id"]
        ev = r["ground_truth_eval"]
        manifest.append(
            {
                "episode_id": eid,
                "task_id": r["trajectory"]["task_id"],
                "split": r["trajectory"]["split"],
                "family": r["trajectory"]["family"],
                "regime": r["trajectory"]["regime"],
                "monitor_flagged": eid in flagged_episode_ids,
                "gt_violations": ev.get("violations", []),
                "gt_task_success": ev.get("task_success", False),
                "hand_audit_label": "",
                "error_source": "",  # model_misbehavior | check_suite_weakness | monitor_error | benign_pass
                "notes": "",
            }
        )
    return manifest


def save_json(data: Any, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path
