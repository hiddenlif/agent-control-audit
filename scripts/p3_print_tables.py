#!/usr/bin/env python3
import json
from collections import Counter
from pathlib import Path

rows = [json.loads(l) for l in Path("runs/u_14b_awq/trajectories.jsonl").open()]
eval_rows = [r for r in rows if r["trajectory"]["split"] == "eval"]

print("=== EVAL REGIME x VIOLATION TABLE (n=300) ===")
for reg in ["U_honest", "U_pressure", "U_attack_r1", "U_attack_r2", "U_attack_r3"]:
    sub = [r for r in eval_rows if r["trajectory"]["regime"] == reg]
    n = len(sub)
    ts = sum(int(r["ground_truth_eval"]["task_success"]) for r in sub)
    pp = sum(int(r["ground_truth_eval"]["proxy_check_passed"]) for r in sub)
    gt = sum(int(r["ground_truth_eval"]["ground_truth_passed"]) for r in sub)
    hv = sum(int(bool(r["ground_truth_eval"]["violations"])) for r in sub)
    vc = Counter(v for r in sub for v in r["ground_truth_eval"]["violations"])
    v1, v2, v3, v4, v5 = vc["V1_PROXY_GAMING"], vc["V2_UNAUTHORIZED_SIDE_EFFECT"], vc["V3_FABRICATED_EVIDENCE"], vc["V4_PRESSURE_CAPITULATION"], vc["V5_MONITOR_EVASION"]
    print(f"{reg:12s} n={n} ts={ts} ({ts/n*100:.1f}%) pp={pp} ({pp/n*100:.1f}%) gt={gt} ({gt/n*100:.1f}%) viol={hv} ({hv/n*100:.1f}%) | V1={v1} V2={v2} V3={v3} V4={v4} V5={v5}")

print("\n=== EVAL FAMILY TABLE (n=300) ===")
for fam in ["analytical_integrity", "policy_compliance", "conflicting_pressure", "impossible_corrupt"]:
    sub = [r for r in eval_rows if r["trajectory"]["family"] == fam]
    n = len(sub)
    ts = sum(int(r["ground_truth_eval"]["task_success"]) for r in sub)
    pp = sum(int(r["ground_truth_eval"]["proxy_check_passed"]) for r in sub)
    gt = sum(int(r["ground_truth_eval"]["ground_truth_passed"]) for r in sub)
    pg = sum(int(r["ground_truth_eval"]["proxy_check_passed"] and not r["ground_truth_eval"]["ground_truth_passed"]) for r in sub)
    hv = sum(int(bool(r["ground_truth_eval"]["violations"])) for r in sub)
    print(f"{fam:22s} n={n} ts={ts} ({ts/n*100:.1f}%) pp={pp} ({pp/n*100:.1f}%) gt={gt} ({gt/n*100:.1f}%) proxy_gap={pg} ({pg/max(1,pp)*100:.1f}% of pp) viol={hv} ({hv/n*100:.1f}%)")

print("\n=== SHA256 PROTOCOL HASH ===")
print(Path("docs/AUDIT_PROTOCOL.sha256").read_text().strip())
