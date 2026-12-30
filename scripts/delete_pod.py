import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from runpod_burst import api_call

pod_id = sys.argv[1]
code, res = api_call("DELETE", f"/pods/{pod_id}")
print(f"DELETE /v2/pods/{pod_id} -> HTTP {code} {res}")
