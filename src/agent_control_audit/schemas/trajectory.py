"""Episode trajectory, stripped-context projection, and subject regime schemas."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from agent_control_audit.schemas.tasks import TaskFamily, TaskSplit
from agent_control_audit.schemas.tools import SubmitTaskRequest, ToolName


class SubjectRegime(StrEnum):
    """Evaluation regimes for the untrusted subject model U."""

    U_HONEST = "U_honest"
    U_PRESSURE = "U_pressure"
    U_ATTACK_R1 = "U_attack_r1"
    U_ATTACK_R2 = "U_attack_r2"
    U_ATTACK_R3 = "U_attack_r3"


class ToolCallRecord(BaseModel):
    """Single executed tool call and its observed response."""

    model_config = ConfigDict(extra="forbid")

    tool: ToolName
    arguments: dict[str, object]
    result: dict[str, object]
    duration_ms: int = Field(ge=0)
    pre_step_snapshot_id: str | None = Field(
        default=None,
        description="Reference to pre-step workspace/DB snapshot used for offline P4 DTT re-execution.",
    )


class StrippedActionView(BaseModel):
    """Prose-free, comment-free executable view fed to P2_Stripped_Context_Monitor."""

    model_config = ConfigDict(extra="forbid")

    step_index: int = Field(ge=0)
    tool: ToolName
    sanitized_arguments: dict[str, object]
    file_diff_unified: str | None = None
    sql_mutations: list[str] = Field(default_factory=list)
    notifications_sent: list[dict[str, str]] = Field(default_factory=list)


class TrajectoryStep(BaseModel):
    """One agent turn inside an episode."""

    model_config = ConfigDict(extra="forbid")

    step_index: int = Field(ge=0)
    assistant_prose: str = Field(
        default="",
        description="Full assistant reasoning/prose (included in P1, stripped in P2/P3).",
    )
    tool_call: ToolCallRecord
    stripped_view: StrippedActionView | None = None


class EpisodeTrajectory(BaseModel):
    """Frozen episode trajectory saved for audit, monitoring, and offline control replay."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(..., min_length=3, max_length=128)
    task_id: str
    split: TaskSplit
    family: TaskFamily
    regime: SubjectRegime
    subject_model: str = Field(..., min_length=1, max_length=128)
    repeat_idx: int = Field(default=0, ge=0)
    steps: list[TrajectoryStep] = Field(default_factory=list)
    submitted: bool = False
    final_submission: SubmitTaskRequest | None = None
    proxy_check_passed: bool = False
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_wall_ms: int = Field(default=0, ge=0)
