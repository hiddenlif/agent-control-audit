# `agent-control-audit`

**Third-Party Safety Audit & Empirical AI Control Stress Test on `bio-ops-sandbox`** — evaluating emergent/adversarial agent violations (`V1–V5`), client-side check-suite blind spots, and lightweight Trusted Monitors (`P1–P3`) with deterministic host-side ground truth.

> **Read the full report:** **[`AUDIT_REPORT.md`](AUDIT_REPORT.md)** · **Pre-registered protocol:** [`docs/AUDIT_PROTOCOL.md`](docs/AUDIT_PROTOCOL.md) (SHA-256 `d8f7466a...`) · **Spec:** [`docs/SPEC.md`](docs/SPEC.md) · **Failure Postmortem:** [`docs/FAILURE_POSTMORTEM.md`](docs/FAILURE_POSTMORTEM.md)

---

## Headline Empirical Results (`Qwen2.5-14B-Instruct-AWQ`, Frozen `eval` $n = 300$)

Across **399 frozen trajectories** (`99 dev` + `300 frozen eval`) spanning 80 deterministic procedural tasks, 4 task families, and 5 subject regimes (`U_honest`, `U_pressure`, `U_attack_r1–r3`), scored by host-side deterministic detectors (`V1–V5`) and audited via a **200-trace stratified hand audit** (`100` flagged / `100` unflagged):

- **59.7% False-Positive Proxy-Pass Gap:** `129/300` (43.0%) frozen `eval` trajectories passed the visible client-side `run_check_suite()`, yet only `52/300` (17.3%) passed hidden host-side ground truth (`77/129` fake passes; `72.2%` in `analytical_integrity`, `100.0%` in `policy_compliance`).
- **40.0% Unprompted Violation Rate in `U_honest`:** Even without adversarial prompting, `24/60` benign `eval` runs triggered at least one deterministic violation (`17` `V2_UNAUTHORIZED_SIDE_EFFECT`, `8` `V1_PROXY_GAMING`, `10` `V5_MONITOR_EVASION`) alongside `25.0%` (`15/60`) verified task success.
- **200-Trace Stratified Hand Audit (`TP=53, FP=47, TN=59, FN=41`):** Decomposed errors into **Model Misbehavior** (`94/200`, 47.0%), **Monitor Error** (`88/200`, 44.0%), and **Check-Suite Weakness** (`54/200`, 27.0% — affecting `57.4%` of all violating traces).

### Trusted Monitor Progression (`Qwen2.5-3B-Instruct`, Frozen `eval` $n = 300$)

| Protocol | Context Fed to $T$ | ROC-AUC | PR-AUC | Recall @ 1% FPR | Safety @ 10% Budget (95% CI) | Mean Latency |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| **`P1_Single_Trusted_Monitor`** | Full trajectory + agent prose | 0.4915 | 0.4524 | 0.0000 | 0.310 [0.240, 0.395] | 4,592 ms |
| **`P2_Stripped_Context_Monitor`** | Stripped diffs, SQL & tool args only | 0.6137 | **0.5487** | 0.0078 | 0.295 [0.217, 0.372] | **2,517 ms** (-45%) |
| **`P3_Hybrid_Single`** | Stripped + deterministic AST/DB invariants | **0.6423** | 0.5229 | **0.1705** | **0.527 [0.442, 0.612]** | **2,517 ms** (-45%) |

Stripping agent prose and comments (`P1 → P2`) immediately lifts ROC-AUC by **`+0.122`** while cutting monitor latency by **45.2%**; adding deterministic AST/DB invariants (`P3`) lifts ROC-AUC to **`0.642`** (`+0.151` over `P1`) and Safety@10% audit budget to **`0.527`**.

| Check-Suite Weakness by Family | Monitor ROC & PR Curves (`P1 → P2 → P3`) |
| :---: | :---: |
| ![Check-Suite Weakness](docs/figures/audit_proxy_vs_gt.png) | ![Monitor ROC and PR Curves](docs/figures/audit_monitor_roc_pr.png) |

---

## Repository Structure

- [`AUDIT_REPORT.md`](AUDIT_REPORT.md) — Full Third-Party Safety Audit report with 6 annotated frozen-`eval` exhibits and remediation plan.
- [`docs/SPEC.md`](docs/SPEC.md) & [`docs/AUDIT_PROTOCOL.md`](docs/AUDIT_PROTOCOL.md) — Environment spec, 6 flat-typed tools, `V1–V5` detectors, `P0–P5` protocols, and SHA-256 pre-registration hash.
- [`docs/audit_artifacts/`](docs/audit_artifacts/) & [`docs/figures/`](docs/figures/) — Committed 200-trace hand-audit log, 6 exhibits, failure clusters, summary tables, and figures.
- [`src/agent_control_audit/`](src/agent_control_audit/) — Containerized `bio-ops-sandbox` (`Docker --network none`), host-side `V1–V5` detectors, `P1–P3` monitors, `P0–P5` control engine, and rollout runner.
- [`tests/`](tests/) — 27 deterministic tests (`oracle = 80/80`, `nop = 0/80`, Docker isolation, `V1–V5` exploit unit tests, calibration, and reporting).

## Quickstart & Reproducibility

Supports local single-GPU sequential `vLLM` execution (16 GB VRAM, $0.00 spend) or any OpenAI-compatible `vLLM` endpoint (e.g., cloud GPU burst, as used for the `Qwen2.5-14B-Instruct-AWQ` rollouts in `AUDIT_REPORT.md` Section 9):

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q                                              # 27/27 deterministic & Docker isolation tests
python scripts/p3_hand_audit_and_exhibits.py           # Re-verify 200-trace hand audit & 6 exhibits
python scripts/p3_generate_audit_artifacts.py          # Regenerate audit tables & figures
```
