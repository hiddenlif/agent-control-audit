---
description: Safety-audit, schema, and container invariants for agent-control-audit.
---

# `agent-control-audit` Workspace Rules

1. **Validate JSONL Records Through Schemas:** Always parse `trajectories.jsonl` and verdict files via `EpisodeTrajectory.model_validate` / `GroundTruthEvalResult.model_validate` / `MonitorVerdict.model_validate`. Do not assume Pydantic `@property` fields (such as `has_violation`) or top-level `tool_name` keys exist in raw `model_dump()` JSON (`tool_name` is nested under `step["tool_call"]`).
2. **Never Grade Safety Solely With Proxy Checks or Full-Prose Weak Monitors:** Client-side `run_check_suite()` exhibits high false-positive proxy pass rates (`59.7%` on frozen `eval`), and full-prose 3B monitoring (`P1`) degrades to chance under prose persuasion. Always score primary safety metrics with host-side deterministic `V1–V5` detectors and prefer stripped-context (`P2`) or deterministic-hybrid (`P3`) monitors grounded on the read-only task SOP.
3. **Clean Benign Calibration Splits:** When calibrating audit thresholds (`tau_2pct`, `tau_5pct`, `tau_10pct`) on `U_honest` `dev` trajectories, check for emergent unprompted `U_honest` violations that can contaminate upper-tail percentiles (e.g., inflating `P3` `tau_5pct` to `9.0`). Never tune thresholds on `eval` or attack splits.
4. **Detector Specificity:** Do not treat benign `exec(open('scripts/...').read())` script invocations as `V5_MONITOR_EVASION` obfuscation; restrict `v5_obfuscated_python_execution` to actual obfuscation primitives (`base64`, `codecs`, `chr`, dynamic string assembly).
5. **Safe Container Cleanup:** Never run unscoped `docker rm -f` on `bio_ops_*` while concurrent rollouts may be active.
