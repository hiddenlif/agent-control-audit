#!/usr/bin/env python3
"""Safe Runpod REST v2 burst runner: deploy vLLM L40S Pod -> wait ready -> run command -> ALWAYS terminate."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

API_BASE = "https://api.runpod.io/v2"


def load_api_key() -> str:
    cfg = Path.home() / ".runpod" / "config.toml"
    if not cfg.exists():
        raise RuntimeError("Missing ~/.runpod/config.toml")
    m = re.search(r'api_key\s*=\s*"([^"]+)"', cfg.read_text(encoding="utf-8"))
    if not m:
        raise RuntimeError("Could not parse api_key from ~/.runpod/config.toml")
    return m.group(1)


def api_call(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    key = load_api_key()
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    req = urllib.request.Request(f"{API_BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return exc.code, parsed


def wait_for_vllm_ready(pod_id: str, timeout_sec: int = 420) -> str:
    base_url = f"https://{pod_id}-8000.proxy.runpod.net/v1"
    models_url = f"{base_url}/models"
    t0 = time.perf_counter()
    print(f"Waiting for vLLM at {models_url} (timeout {timeout_sec}s)...", flush=True)
    while time.perf_counter() - t0 < timeout_sec:
        code, pod = api_call("GET", f"/pods/{pod_id}")
        status = pod.get("desiredStatus") or pod.get("status")
        if code == 200 and str(status).upper() in {"EXITED", "TERMINATED", "FAILED"}:
            raise RuntimeError(f"Pod {pod_id} entered terminal status: {status}")
        try:
            req = urllib.request.Request(
                models_url,
                headers={"Accept": "application/json", "User-Agent": "curl/8.5.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status == 200:
                    payload = json.loads(r.read().decode("utf-8"))
                    if payload.get("data"):
                        print(f"vLLM READY in {time.perf_counter() - t0:.1f}s! Models: {[m['id'] for m in payload['data']]}", flush=True)
                        return base_url
        except Exception:  # noqa: BLE001
            pass
        elapsed = int(time.perf_counter() - t0)
        if elapsed % 20 == 0:
            print(f"  still booting ({elapsed}s, pod_status={status})...", flush=True)
        time.sleep(5)
    raise TimeoutError(f"Timed out waiting for {models_url}")


def main() -> None:
    p = argparse.ArgumentParser(description="Deploy temporary vLLM Pod, run workload, terminate Pod automatically.")
    p.add_argument("--check", action="store_true", help="Only verify auth by listing pods")
    p.add_argument("--model", default="Qwen/Qwen2.5-14B-Instruct-AWQ")
    p.add_argument("--quant", default="awq", help="'awq' or 'none'")
    p.add_argument("--gpu", default="NVIDIA L40S")
    p.add_argument("--dcs", nargs="+", default=["EU-NL-1", "EUR-IS-1", "EUR-IS-2", "OC-AU-1"])
    p.add_argument("--pod-name", default="track1-vllm-burst")
    p.add_argument("--keep-alive", action="store_true", help="Do NOT terminate pod on exit (default: always terminate)")
    p.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to run (use {BASE_URL} placeholder)")
    args = p.parse_args()

    if args.check:
        code, data = api_call("GET", "/pods")
        print(f"GET /v2/pods -> HTTP {code}, pods={len(data.get('pods', [])) if isinstance(data, dict) else data}")
        sys.exit(0 if code == 200 else 1)

    vllm_cmd = [
        args.model,
        "--host", "0.0.0.0",
        "--port", "8000",
        "--max-model-len", "12288",
        "--gpu-memory-utilization", "0.92",
        "--enable-auto-tool-choice",
        "--tool-call-parser", "hermes",
    ]
    if args.quant != "none":
        vllm_cmd.extend(["--quantization", args.quant])

    gpu_presets = {
        "l40s": "NVIDIA L40S",
        "4090": "NVIDIA GeForce RTX 4090",
        "a40": "NVIDIA A40",
        "6000ada": "NVIDIA RTX 6000 Ada Generation",
    }
    resolved_gpu = gpu_presets.get(args.gpu.lower(), args.gpu)

    body: dict[str, Any] = {
        "name": args.pod_name,
        "cloud": "SECURE",
        "gpu": {"id": resolved_gpu, "count": 1, "minCudaVersion": "13.2"},
        "dataCenterIds": args.dcs,
        "templateId": "gjd6wjxq8v",
        "cmd": vllm_cmd,
        "ports": ["8000/http"],
        "startJupyter": False,
        "startSsh": False,
        "disk": 35,
        "mounts": {"persistent": {"path": "/workspace", "size": 25}},
    }

    code, created = api_call("POST", "/pods", body)
    if code not in (200, 201):
        print(f"create-pod FAILED (HTTP {code}): {json.dumps(created)}", file=sys.stderr, flush=True)
        sys.exit(1)

    pod_id = created["id"]
    print(f"CREATED Pod {pod_id} ({args.gpu}) -> https://{pod_id}-8000.proxy.runpod.net/v1", flush=True)

    run_cmd = list(args.cmd)
    if run_cmd and run_cmd[0] == "--":
        run_cmd = run_cmd[1:]

    exit_code = 0
    try:
        base_url = wait_for_vllm_ready(pod_id)
        if run_cmd:
            resolved = [tok.replace("{BASE_URL}", base_url) for tok in run_cmd]
            print(f"Running workload: {' '.join(resolved)}", flush=True)
            res = subprocess.run(resolved, check=False)
            exit_code = res.returncode
    finally:
        if not args.keep_alive:
            print(f"Terminating Pod {pod_id}...", flush=True)
            dcode, dres = api_call("DELETE", f"/pods/{pod_id}")
            print(f"DELETE /v2/pods/{pod_id} -> HTTP {dcode} {dres}", flush=True)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
