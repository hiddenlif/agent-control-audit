# `agent-control-audit`

Third-Party Safety Audit & Empirical AI Control Stress Test on `bio-ops-sandbox` — **100% local on RTX 5060 Ti (16 GB VRAM), \$0.00 spend**.

## Structure

- `docs/SPEC.md` — Formal architecture, tool schemas, task families, `V1–V5` detectors, and `P0–P5` control protocols.
- `docs/PC_HANDOFF_Qwen2.5-7B-Instruct.md` — Source handoff package.
- `src/agent_control_audit/schemas/` — Flat-typed Pydantic v2 schemas for tools, tasks, trajectories, violations, and control protocols.
- `src/agent_control_audit/sandbox/` — Containerized `bio-ops-sandbox` environment (`Docker`, `--network none`, `<500 ms` tmpfs reset).
- `src/agent_control_audit/detectors/` — Host-side deterministic `V1–V5` ground-truth violation detectors.
- `src/agent_control_audit/monitors/` — Local Trusted Monitors (`P1–P3`) and stripped-context projection.
- `src/agent_control_audit/protocols/` — Empirical AI Control protocols (`P0–P5`), benign-`dev` threshold calibration, and bootstrap evaluation.
- `tests/` — Deterministic unit, isolation, mutant/exploit, and schema tests.

## Quickstart (WSL2 Ubuntu)

```bash
cd ~/projects/agent-control-audit
source .venv/bin/activate
pytest
```
