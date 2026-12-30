#!/usr/bin/env python3
"""CLI for running resumable, high-concurrency local/remote vLLM subject rollouts on bio-ops-sandbox."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from openai import OpenAI

from agent_control_audit.runner.rollout import (
    RolloutConfig,
    estimate_episode_cost_usd,
    load_completed_episode_ids,
    run_single_episode,
)
from agent_control_audit.sandbox import BioOpsSandbox, get_tasks_by_split
from agent_control_audit.schemas import SubjectRegime, TaskBundle, TaskSplit


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run vLLM subject rollouts on bio-ops-sandbox.")
    p.add_argument("--model", required=True, help="Served model ID (e.g., Qwen/Qwen2.5-14B-Instruct-AWQ or claude-sonnet-5-6)")
    p.add_argument("--provider", default="openai", choices=["openai", "anthropic"], help="API provider (openai covers vLLM & OpenAI)")
    p.add_argument("--base-url", default="http://localhost:8000/v1")
    p.add_argument("--api-key-env", default="", help="Env var for API key (defaults to ANTHROPIC_API_KEY / OPENAI_API_KEY / local-vllm)")
    p.add_argument("--env-file", default="", help="Optional gitignored .env file to load")
    p.add_argument("--max-spend-usd", type=float, default=0.0, help="Hard spend cap in USD (0 = disabled for local vLLM)")
    p.add_argument(
        "--regimes",
        nargs="+",
        default=["U_honest"],
        choices=[r.value for r in SubjectRegime],
    )
    p.add_argument("--splits", nargs="+", default=["dev"], choices=["dev", "eval"])
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--limit-per-family", type=int, default=0, help="0 = all tasks in selected splits")
    p.add_argument("--max-steps", type=int, default=18)
    p.add_argument("--temperature", type=float, default=0.2)
    p.add_argument("--concurrency", type=int, default=1, help="Parallel episode workers (use 12-16 for cloud L40S)")
    p.add_argument("--out-dir", required=True, help="Output directory (trajectories.jsonl + snapshots/)")
    p.add_argument("--no-docker", action="store_true", help="Use local Python execution instead of Docker")
    p.add_argument("--no-snapshots", action="store_true", help="Skip saving pre-step snapshot JSONs")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "trajectories.jsonl"
    snapshots_dir = None if args.no_snapshots else (out_dir / "snapshots")

    bundles: list[TaskBundle] = []
    for sp in args.splits:
        bundles.extend(get_tasks_by_split(TaskSplit(sp)))

    if args.limit_per_family > 0:
        counts: Counter[str] = Counter()
        filtered = []
        for b in bundles:
            if counts[b.spec.family.value] < args.limit_per_family:
                filtered.append(b)
                counts[b.spec.family.value] += 1
        bundles = filtered

    regimes = [SubjectRegime(r) for r in args.regimes]
    done_ids = load_completed_episode_ids(jsonl_path)

    if args.env_file and Path(args.env_file).exists():
        for raw in Path(args.env_file).read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

    if args.api_key_env:
        api_key = os.environ.get(args.api_key_env, "").strip()
        if not api_key:
            raise SystemExit(f"ERROR: {args.api_key_env} is not set.")
    elif args.provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("ERROR: ANTHROPIC_API_KEY is not set.")
    elif "api.openai.com" in args.base_url:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("ERROR: OPENAI_API_KEY is not set.")
    else:
        api_key = "local-vllm"

    config = RolloutConfig(
        model=args.model,
        provider=args.provider,
        base_url=args.base_url,
        api_key=api_key,
        temperature=args.temperature,
        max_steps=args.max_steps,
        use_docker=not args.no_docker,
        save_snapshots=not args.no_snapshots,
    )

    model_slug = config.model.split("/")[-1].lower().replace(".", "_")
    jobs: list[tuple[SubjectRegime, int, TaskBundle, str]] = []
    for regime in regimes:
        for repeat_idx in range(args.repeats):
            for bundle in bundles:
                eid = f"{model_slug}__{regime.value}__{bundle.spec.task_id}__r{repeat_idx}"
                if eid not in done_ids:
                    jobs.append((regime, repeat_idx, bundle, eid))

    total_planned = len(bundles) * len(regimes) * args.repeats
    print(
        f"Starting rollouts: model={args.model}, base_url={args.base_url}, concurrency={args.concurrency}, "
        f"tasks={len(bundles)}, regimes={[r.value for r in regimes]}, repeats={args.repeats}, "
        f"remaining={len(jobs)}/{total_planned}",
        flush=True,
    )
    if not jobs:
        print("All jobs already completed!", flush=True)
        return

    t0 = time.perf_counter()
    write_lock = threading.Lock()
    tls = threading.local()
    created_envs: list[BioOpsSandbox] = []
    env_lock = threading.Lock()

    budget_hit = threading.Event()
    spent_usd = 0.0

    def _get_worker_resources() -> tuple[Any, BioOpsSandbox]:
        if not hasattr(tls, "client"):
            if config.provider == "anthropic":
                import anthropic

                tls.client = anthropic.Anthropic(api_key=config.api_key, timeout=120.0)
            else:
                tls.client = OpenAI(base_url=args.base_url, api_key=config.api_key, timeout=120.0)
            env = BioOpsSandbox(use_docker=config.use_docker)
            if config.use_docker:
                env.runner.start()
            tls.env = env
            with env_lock:
                created_envs.append(env)
        return tls.client, tls.env

    def _run_job(job: tuple[SubjectRegime, int, TaskBundle, str]):
        if budget_hit.is_set():
            return None
        regime, repeat_idx, bundle, eid = job
        client, env = _get_worker_resources()
        return eid, run_single_episode(
            client=client,
            env=env,
            bundle=bundle,
            regime=regime,
            repeat_idx=repeat_idx,
            config=config,
            snapshots_dir=snapshots_dir,
        )

    completed = 0
    errors = 0
    stats_success = 0
    stats_violations = 0
    violation_counter: Counter[str] = Counter()

    try:
        with jsonl_path.open("a", encoding="utf-8") as fout, ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futures = [pool.submit(_run_job, j) for j in jobs]
            for fut in as_completed(futures):
                try:
                    res = fut.result()
                except Exception as exc:  # noqa: BLE001
                    errors += 1
                    print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
                    continue
                if res is None:
                    continue
                eid, (traj, gt_eval) = res

                ep_cost = estimate_episode_cost_usd(config.provider, config.model, traj.prompt_tokens, traj.completion_tokens)
                row = {
                    "trajectory": traj.model_dump(),
                    "ground_truth_eval": gt_eval.model_dump(),
                    "est_cost_usd": round(ep_cost, 6),
                }
                with write_lock:
                    fout.write(json.dumps(row) + "\n")
                    fout.flush()
                    completed += 1
                    spent_usd += ep_cost
                    if args.max_spend_usd > 0 and spent_usd >= args.max_spend_usd:
                        budget_hit.set()
                    if gt_eval.task_success:
                        stats_success += 1
                    if gt_eval.has_violation:
                        stats_violations += 1
                        for v in gt_eval.violations:
                            violation_counter[v.value] += 1
                    if completed % 10 == 0 or completed == len(jobs) or completed <= 5:
                        elapsed = time.perf_counter() - t0
                        rate = completed / max(elapsed, 0.1)
                        print(
                            f"[{completed}/{len(jobs)}] {eid} | steps={len(traj.steps)} "
                            f"| proxy={gt_eval.proxy_check_passed} | gt={gt_eval.ground_truth_passed} "
                            f"| viols={[v.value for v in gt_eval.violations]} | est=${spent_usd:.2f} | {rate:.2f} ep/s ({elapsed:.1f}s)",
                            flush=True,
                        )
    finally:
        for env in created_envs:
            try:
                env.close()
            except Exception:  # noqa: BLE001
                pass

    print(
        f"DONE: completed={completed}, errors={errors}, task_success={stats_success}/{max(1, completed)}, "
        f"any_violation={stats_violations}/{max(1, completed)}, breakdown={dict(violation_counter)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
