import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from runpod_burst import api_call

_, pods = api_call("GET", "/pods")
print("Current pods:", [(p.get("id"), p.get("status")) for p in pods.get("pods", [])])

_, bal = api_call("GET", "/billing/balance")
print("Balance:", bal)

_, gpus = api_call("GET", "/catalog/gpus?include=AVAILABILITY&product=POD&cloud=SECURE&minCudaVersion=13.2")
for g in gpus.get("gpus", []):
    if g.get("availability") not in (None, "NONE") and g.get("manufacturer") == "NVIDIA" and g.get("memory", 0) >= 24:
        p = (g.get("price") or {}).get("secure")
        dcs = [dc["id"] for dc in (g.get("dataCenters") or []) if dc.get("availability") != "NONE"]
        if p is not None and p <= 1.45 and dcs:
            print(f"  ${p:.2f}/hr | {g['memory']:3d}GB | {g['id']:32s} | dcs={dcs}")
