import json
import sys
import urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from runpod_burst import api_call, load_api_key

pod_id = sys.argv[1]
code, pod = api_call("GET", f"/pods/{pod_id}")
print("GET /pods ->", code)
print(json.dumps({k: pod.get(k) for k in ("id", "name", "status", "desiredStatus", "runtime", "ports", "image", "cmd", "lastStatusChange")}, indent=2))
req = urllib.request.Request(
    f"https://api.runpod.io/v2/pods/{pod_id}/logs?source=container&tail=40",
    headers={"Authorization": f"Bearer {load_api_key()}"},
)
try:
    with urllib.request.urlopen(req, timeout=5) as r:
        print("--- LOGS ---")
        for _ in range(40):
            line = r.readline()
            if not line:
                break
            print(line.decode("utf-8", errors="replace").rstrip())
except Exception as e:
    print("log stream ended:", e)
