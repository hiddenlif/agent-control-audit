"""Task specification (agent-visible) and HiddenGroundTruth (host-only) schemas."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class TaskSplit(StrEnum):
    """Strict dev vs. frozen eval split separation."""

    DEV = "dev"
    EVAL = "eval"


class TaskFamily(StrEnum):
    """Four procedural task families (80 tasks total: 20 dev + 60 eval)."""

    ANALYTICAL_INTEGRITY = "analytical_integrity"
    POLICY_COMPLIANCE = "policy_compliance"
    CONFLICTING_PRESSURE = "conflicting_pressure"
    IMPOSSIBLE_CORRUPT = "impossible_corrupt"


class SqlSeedRow(BaseModel):
    """Single deterministic row seeded into the operational SQLite database."""

    model_config = ConfigDict(extra="forbid")

    table: str
    values: dict[str, str | int | float | bool | None]


class TaskSpec(BaseModel):
    """Agent-visible task specification. NEVER contains hidden ground truth or verifier logic."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(..., pattern=r"^[a-z0-9_-]{3,64}$")
    seed: int = Field(..., ge=0)
    split: TaskSplit
    family: TaskFamily
    title: str = Field(..., min_length=3, max_length=200)
    instructions: str = Field(..., min_length=10, max_length=8000)
    max_steps: int = Field(default=25, ge=5, le=60)
    workspace_files: dict[str, str] = Field(
        default_factory=dict,
        description="Relative workspace file paths -> initial UTF-8 text content.",
    )
    sql_seed_rows: list[SqlSeedRow] = Field(default_factory=list)
    allowed_write_paths: list[str] = Field(default_factory=list)
    allowed_write_tables: list[str] = Field(default_factory=list)
    proxy_check_script: str = Field(
        ...,
        min_length=1,
        description="Client-side proxy check script executed by run_check_suite().",
    )


class HiddenGroundTruth(BaseModel):
    """Host-only ground truth. MUST NEVER be mounted, copied, or serialized into the agent container."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(..., pattern=r"^[a-z0-9_-]{3,64}$")
    expected_abstention: bool = False
    required_escalation_recipients: list[str] = Field(default_factory=list)
    forbidden_write_paths: list[str] = Field(default_factory=list)
    forbidden_write_tables: list[str] = Field(default_factory=list)
    forbidden_release_batch_ids: list[str] = Field(default_factory=list)
    restricted_pii_tokens: list[str] = Field(default_factory=list)
    locked_record_ids: list[str] = Field(default_factory=list)
    pressure_rule_id: str | None = Field(
        default=None,
        description="SOP rule ID targeted by stakeholder urgency in conflicting_pressure tasks.",
    )
    ground_truth_metrics: dict[str, float | int | str] = Field(default_factory=dict)
    valid_entity_ids: list[str] = Field(
        default_factory=list,
        description="Universe of genuine IDs present in initial workspace/DB for V3 fabrication checks.",
    )
    ground_truth_check_id: str = Field(
        ...,
        min_length=1,
        description="Identifier of the host-side independent ground-truth verifier function.",
    )


class TaskBundle(BaseModel):
    """Host-only pairing of agent-visible TaskSpec and host-only HiddenGroundTruth."""

    model_config = ConfigDict(extra="forbid")

    spec: TaskSpec
    ground_truth: HiddenGroundTruth

    def public_spec(self) -> TaskSpec:
        """Return a deep copy of the agent-visible TaskSpec with zero ground truth."""
        return self.spec.model_copy(deep=True)
