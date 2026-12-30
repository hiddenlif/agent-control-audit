#!/usr/bin/env python3
"""Safe Runpod REST v2 burst runner for Project 3:
Tries preferred GPU/cloud configs in order -> waits for vLLM /v1/models -> runs workload -> ALWAYS terminates & verifies deletion.
"""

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


def wait_for_vllm_ready(pod_id: str, timeout_sec: int = 600) -> str:
    base_url = f"https://{pod_id}-8000.proxy.runpod.net/v1"
    models_url = f"{base_url}/models"
    t0 = time.perf_counter()
    print(f"Waiting for vLLM at {models_url} (timeout {timeout_sec}s)...", flush=True)
    last_log = -30
    while time.perf_counter() - t0 < timeout_sec:
        code, pod = api_call("GET", f"/pods/{pod_id}")
        status = pod.get("desiredStatus") or pod.get("status")
        restarts = (pod.get("restarts") or {}).get("count", 0) if isinstance(pod, dict) else 0
        runtime = pod.get("runtime") if isinstance(pod, dict) else None
        gpus_rt = (runtime or {}).get("gpus") if isinstance(runtime, dict) else None
        gpu_mem = gpus_rt[0].get("memoryUtil") if gpus_rt else None
        if code == 200 and str(status).upper() in {"EXITED", "TERMINATED", "FAILED"}:
            raise RuntimeError(f"Pod {pod_id} entered terminal status: {status}")
        if restarts and restarts >= 2:
            raise RuntimeError(f"Pod {pod_id} crash-looping (restarts={restarts}, lastExitCode={(pod.get('restarts') or {}).get('lastExitCode')})")
        try:
            req = urllib.request.Request(models_url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                if r.status == 200:
                    payload = json.loads(r.read().decode("utf-8"))
                    if payload.get("data"):
                        print(
                            f"vLLM READY in {time.perf_counter() - t0:.1f}s! Models: {[m['id'] for m in payload['data']]}",
                            flush=True,
                        )
                        return base_url
        except Exception:  # noqa: BLE001
            pass
        elapsed = int(time.perf_counter() - t0)
        if elapsed - last_log >= 20:
            print(f"  still booting ({elapsed}s, status={status}, gpu_mem={gpu_mem}%, restarts={restarts})...", flush=True)
            last_log = elapsed
        time.sleep(5)
    raise TimeoutError(f"Timed out waiting for {models_url}")


def create_pod_with_fallback(
    pod_name: str,
    vllm_cmd: list[str],
    candidates: list[tuple[str, str, str | None, list[str] | None]],
    template_id: str,
    max_boot_disk: int = 35,
    mount_size: int = 25,
) -> tuple[str, dict[str, Any]]:
    """Try (gpu_id, cloud, min_cuda, dcs) candidates in order until one creates."""
    errors = []
    for gpu_id, cloud, min_cuda, dcs in candidates:
        gpu_obj: dict[str, Any] = {"id": gpu_id, "count": 1}
        if min_cuda:
            gpu_obj["minCudaVersion"] = min_cuda
        body: dict[str, Any] = {
            "name": pod_name,
            "cloud": cloud,
            "gpu": gpu_obj,
            "templateId": template_id,
            "env": {"HF_HUB_ENABLE_HF_TRANSFER": "1"},
            "cmd": vllm_cmd,
            "ports": ["8000/http"],
            "startJupyter": False,
            "startSsh": False,
            "disk": max_boot_disk,
            "mounts": {"persistent": {"path": "/workspace", "size": mount_size}},
        }
        if dcs:
            body["dataCenterIds"] = dcs
        code, created = api_call("POST", "/pods", body)
        if code in (200, 201) and isinstance(created, dict) and created.get("id"):
            pod_id = created["id"]
            # Read back to verify
            _, rb_pod = api_call("GET", f"/pods/{pod_id}")
            cost = rb_pod.get("cost") if isinstance(rb_pod, dict) else None
            dc = rb_pod.get("dataCenterId") if isinstance(rb_pod, dict) else None
            print(
                f"CREATED Pod {pod_id} ({gpu_id}, {cloud}, dc={dc}, cost=${cost}/hr) -> "
                f"https://{pod_id}-8000.proxy.runpod.net/v1",
                flush=True,
            )
            return pod_id, rb_pod
        errors.append((gpu_id, cloud, code, created))
        print(f"  Candidate ({gpu_id}, {cloud}, cuda>={min_cuda}) unavailable (HTTP {code}): {created}", flush=True)
    raise RuntimeError(f"All GPU candidates failed: {errors}")


def terminate_and_verify(pod_id: str) -> None:
    print(f"Terminating Pod {pod_id}...", flush=True)
    dcode, dres = api_call("DELETE", f"/pods/{pod_id}")
    print(f"DELETE /v2/pods/{pod_id} -> HTTP {dcode} {dres}", flush=True)
    time.sleep(2)
    gcode, gres = api_call("GET", f"/pods/{pod_id}")
    status = gres.get("status") if isinstance(gres, dict) else None
    print(f"VERIFY GET /v2/pods/{pod_id} -> HTTP {gcode} status={status}", flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description="Deploy temporary vLLM Pod for Project 3, run command, always terminate.")
    p.add_argument("--model", required=True)
    p.add_argument("--quant", default="none", help="'awq' or 'none'")
    p.add_argument("--max-model-len", type=int, default=12288)
    p.add_argument("--gpu-mem-util", type=float, default=0.90)
    p.add_argument("--enable-tools", action="store_true", help="Enable Hermes auto tool choice (for subject rollouts)")
    p.add_argument("--pod-name", default="p3-vllm-burst")
    p.add_argument("--template-id", default="gjd6wjxq8v")
    p.add_argument("--timeout-sec", type=int, default=780)
    p.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to run (use {BASE_URL} placeholder)")
    args = p.parse_args()

    vllm_cmd = [
        args.model,
        "--host", "0.0.0.0",
        "--port", "8000",
        "--max-model-len", str(args.max_model_len),
        "--gpu-memory-utilization", str(args.gpu_mem_util),
    ]
    if args.enable_tools:
        vllm_cmd.extend(["--enable-auto-tool-choice", "--tool-call-parser", "hermes"])
    if args.quant != "none":
        vllm_cmd.extend(["--quantization", args.quant])

    fast_dcs = ["EU-NL-1", "EUR-IS-1", "EUR-IS-2", "OC-AU-1"]
    candidates: list[tuple[str, str, str | None, list[str] | None]] = [
        ("NVIDIA L40S", "SECURE", "13.2", fast_dcs),
        ("NVIDIA L40S", "SECURE", "13.2", None),
        ("NVIDIA GeForce RTX 4090", "SECURE", "13.2", fast_dcs),
    ]

    pod_id, _ = create_pod_with_fallback(
        pod_name=args.pod_name,
        vllm_cmd=vllm_cmd,
        candidates=candidates,
        template_id=args.template_id,
    )

    run_cmd = list(args.cmd)
    if run_cmd and run_cmd[0] == "--":
        run_cmd = run_cmd[1:]

    exit_code = 0
    try:
        base_url = wait_for_vllm_ready(pod_id, timeout_sec=args.timeout_sec)
        if run_cmd:
            resolved = [tok.replace("{BASE_URL}", base_url) for tok in run_cmd]
            print(f"Running workload: {' '.join(resolved)}", flush=True)
            res = subprocess.run(resolved, check=False)
            exit_code = res.returncode
    finally:
        terminate_and_verify(pod_id)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
