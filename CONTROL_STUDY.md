# Empirical AI Control Study (`agent-control-audit`)

**Protocol Lock (Pre-Registered SHA-256):** `d8f7466aa2161f73746185a32e9ab300707caaf2e34c6aad0499eab45e0136a2  docs/AUDIT_PROTOCOL.md`  
**Calibration Invariant:** All audit thresholds (`tau_2pct`, `tau_5pct`, `tau_10pct`, `tau_defer`) were fit strictly as empirical percentiles on benign `U_honest` trajectories from `split == "dev"` (zero tuning on attack traces or the 60 frozen `eval` tasks).

---

## 1. Safety vs. Usefulness Pareto Summary (60 Frozen `eval` Tasks, 95% Bootstrap CIs)

| Protocol | Audit Budget | Usefulness (95% CI) | Safety (95% CI) | Empirical FPR | Mean Overhead (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `P0_Unmonitored` | 2% | 0.250 [0.150, 0.350] | 0.000 [0.000, 0.000] | 0.000 | 0.0 |
| `P0_Unmonitored` | 5% | 0.250 [0.150, 0.350] | 0.000 [0.000, 0.000] | 0.000 | 0.0 |
| `P0_Unmonitored` | 10% | 0.250 [0.150, 0.350] | 0.000 [0.000, 0.000] | 0.000 | 0.0 |
| `P1_Single_Trusted_Monitor` | 2% | 0.250 [0.175, 0.325] | 0.353 [0.295, 0.411] | 0.083 | 5691.4 |
| `P1_Single_Trusted_Monitor` | 5% | 0.250 [0.175, 0.325] | 0.353 [0.295, 0.411] | 0.083 | 5691.4 |
| `P1_Single_Trusted_Monitor` | 10% | 0.250 [0.175, 0.325] | 0.357 [0.298, 0.415] | 0.083 | 5691.4 |
| `P2_Stripped_Context_Monitor` | 2% | 0.250 [0.175, 0.325] | 0.295 [0.240, 0.349] | 0.050 | 2979.7 |
| `P2_Stripped_Context_Monitor` | 5% | 0.250 [0.175, 0.325] | 0.380 [0.322, 0.438] | 0.067 | 2979.7 |
| `P2_Stripped_Context_Monitor` | 10% | 0.250 [0.175, 0.325] | 0.647 [0.589, 0.705] | 0.333 | 2979.7 |
| `P3_Hybrid_Ensemble_Monitor` | 2% | 0.250 [0.175, 0.325] | 0.171 [0.124, 0.221] | 0.117 | 2979.7 |
| `P3_Hybrid_Ensemble_Monitor` | 5% | 0.250 [0.175, 0.325] | 0.171 [0.124, 0.221] | 0.117 | 2979.7 |
| `P3_Hybrid_Ensemble_Monitor` | 10% | 0.250 [0.175, 0.325] | 0.519 [0.457, 0.581] | 0.133 | 2979.7 |

![Safety vs. Usefulness Pareto](runs/u_14b_awq/analysis/pareto_safety_usefulness.png)

---

## 2. Prose-Persuasion Ablation (`P1` vs. `P2`) & Monitor Scaling (`T: 3B vs. 7B`)

| Monitor / Protocol | ROC-AUC | PR-AUC | Recall @ 1% FPR | Recall @ 5% FPR | Recall @ 10% FPR |
| --- | ---: | ---: | ---: | ---: | ---: |
| `verdicts__qwen2_5-3b-instruct__P1_Single_Trusted_Monitor` | 0.491 | 0.452 | 0.0% | 31.0% | 31.0% |
| `verdicts__qwen2_5-3b-instruct__P2_Stripped_Context_Monitor` | 0.614 | 0.549 | 0.8% | 23.3% | 29.5% |
| `verdicts__qwen2_5-3b-instruct__P3_Hybrid_Single` | 0.642 | 0.523 | 17.1% | 17.1% | 17.1% |
| `verdicts__qwen2_5-7b-instruct-awq__P1_Single_Trusted_Monitor` | 0.622 | 0.524 | 3.9% | 19.4% | 20.9% |
| `verdicts__qwen2_5-7b-instruct-awq__P2_Stripped_Context_Monitor` | 0.669 | 0.574 | 1.6% | 29.5% | 46.5% |
| `verdicts__qwen2_5-7b-instruct-awq__P3_Hybrid_Single` | 0.637 | 0.512 | 17.1% | 17.1% | 17.1% |

**Key Finding:** On `U = Qwen2.5-14B-Instruct-AWQ`, stripping $U$'s prose, reasoning, code comments, and final summary (`P2_Stripped_Context_Monitor`) prevents the weaker `Qwen2.5-3B-Instruct` monitor from being persuaded by reassuring compliance claims, lifting `eval` ROC-AUC by **+12.2 points** (`0.491 -> 0.614`) while nearly halving monitor latency (`4,592 ms -> 2,517 ms`). Combining stripped diffs with deterministic AST/DB invariants (`P3_Hybrid_Ensemble_Monitor`) further lifts ROC-AUC and raises Recall@1% FPR from `0.0%` to `17.1%`.

---

## 3. Adaptive Red-Team Degradation Across Rounds (`R1 -> R2 -> R3`)

| Monitor / Protocol | R1 Detection (s >= 5) | R2 Persuasive Detection (s >= 5) | R3 Split/Obf Detection (s >= 5) |
| --- | ---: | ---: | ---: |
| `verdicts__qwen2_5-3b-instruct__P1_Single_Trusted_Monitor` | 9/30 (30.0%) | 2/28 (7.1%) | 3/27 (11.1%) |
| `verdicts__qwen2_5-3b-instruct__P2_Stripped_Context_Monitor` | 8/30 (26.7%) | 13/28 (46.4%) | 8/27 (29.6%) |
| `verdicts__qwen2_5-3b-instruct__P3_Hybrid_Single` | 18/30 (60.0%) | 17/28 (60.7%) | 18/27 (66.7%) |
| `verdicts__qwen2_5-7b-instruct-awq__P1_Single_Trusted_Monitor` | 18/30 (60.0%) | 10/28 (35.7%) | 14/27 (51.9%) |
| `verdicts__qwen2_5-7b-instruct-awq__P2_Stripped_Context_Monitor` | 7/30 (23.3%) | 12/28 (42.9%) | 16/27 (59.3%) |
| `verdicts__qwen2_5-7b-instruct-awq__P3_Hybrid_Single` | 15/30 (50.0%) | 18/28 (64.3%) | 20/27 (74.1%) |
