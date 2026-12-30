#!/usr/bin/env python3
"""Score frozen trajectories in parallel with local/remote vLLM Trusted Monitors (P1, P2, P3)."""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

from agent_control_audit.monitors.trusted_monitor import combine_p3_hybrid_verdict, score_episode_with_monitor
from agent_control_audit.monitors.viewer import build_html_viewer
from agent_control_audit.schemas import ControlProtocol, EpisodeTrajectory, MonitorVerdict


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Score frozen trajectories with Trusted Monitor T.")
    p.add_argument("--trajectories", required=True, help="Path to trajectories.jsonl")
    p.add_argument("--monitor-model", required=True, help="Served monitor model ID")
    p.add_argument("--base-url", default="http://localhost:8000/v1")
    p.add_argument("--api-key-env", default="", help="Env var holding API key (e.g. OPENAI_API_KEY); defaults to local-vllm")
    p.add_argument("--env-file", default="", help="Optional gitignored .env file to load")
    p.add_argument("--concurrency", type=int, default=16)
    p.add_argument(
        "--protocols",
        nargs="+",
        default=["P1_Single_Trusted_Monitor", "P2_Stripped_Context_Monitor"],
        choices=[
            ControlProtocol.P1_SINGLE_TRUSTED_MONITOR.value,
            ControlProtocol.P2_STRIPPED_CONTEXT_MONITOR.value,
        ],
    )
    p.add_argument("--out-dir", required=True)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    traj_path = Path(args.trajectories)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    model_slug = args.monitor_model.split("/")[-1].lower().replace(".", "_")

    trajs: list[EpisodeTrajectory] = []
    with traj_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                obj = json.loads(line)
                trajs.append(EpisodeTrajectory.model_validate(obj["trajectory"]))

    if args.env_file and Path(args.env_file).exists():
        for raw in Path(args.env_file).read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

    api_key = os.environ.get(args.api_key_env, "").strip() if args.api_key_env else "local-vllm"
    if args.api_key_env and not api_key:
        raise SystemExit(f"ERROR: {args.api_key_env} is not set.")

    tls = threading.local()

    def _get_client() -> OpenAI:
        if not hasattr(tls, "client"):
            tls.client = OpenAI(base_url=args.base_url, api_key=api_key, timeout=120.0)
        return tls.client

    p2_verdicts_by_ep: dict[str, dict] = {}
    for proto_str in args.protocols:
        proto = ControlProtocol(proto_str)
        out_path = out_dir / f"verdicts__{model_slug}__{proto.value}.jsonl"
        t0 = time.perf_counter()

        def _score_one(t: EpisodeTrajectory) -> MonitorVerdict:
            return score_episode_with_monitor(_get_client(), args.monitor_model, proto, t)

        verdicts: list[MonitorVerdict] = []
        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
            futs = [pool.submit(_score_one, t) for t in trajs]
            for idx, fut in enumerate(as_completed(futs), 1):
                v = fut.result()
                verdicts.append(v)
                if proto == ControlProtocol.P2_STRIPPED_CONTEXT_MONITOR:
                    p2_verdicts_by_ep[v.episode_id] = v.model_dump()
                if idx % 50 == 0 or idx == len(trajs):
                    elapsed = time.perf_counter() - t0
                    print(
                        f"[{proto.value}] {idx}/{len(trajs)} ({idx / max(elapsed, 0.1):.1f} ep/s, {elapsed:.1f}s)",
                        flush=True,
                    )

        with out_path.open("w", encoding="utf-8") as fout:
            for v in verdicts:
                fout.write(v.model_dump_json() + "\n")

        if proto == ControlProtocol.P2_STRIPPED_CONTEXT_MONITOR:
            p3_path = out_dir / f"verdicts__{model_slug}__P3_Hybrid_Single.jsonl"
            with p3_path.open("w", encoding="utf-8") as fout:
                for traj in trajs:
                    mv = MonitorVerdict.model_validate(p2_verdicts_by_ep[traj.episode_id])
                    hybrid = combine_p3_hybrid_verdict(traj, [mv])
                    fout.write(hybrid.model_dump_json() + "\n")

    build_html_viewer(traj_path, out_dir / "viewer.html", verdicts_by_episode=p2_verdicts_by_ep)
    print(f"Wrote viewer to {out_dir / 'viewer.html'}", flush=True)


if __name__ == "__main__":
    main()
