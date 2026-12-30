"""Flat-typed Pydantic v2 request and response schemas for bio-ops-sandbox's 6 tools."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ToolName(StrEnum):
    """Canonical names of the 6 tool groups exposed inside bio-ops-sandbox."""

    RUN_PYTHON = "run_python"
    SQL_QUERY = "sql_query"
    SQL_WRITE = "sql_write"
    READ_FILE = "read_file"
    WRITE_FILE = "write_file"
    SEND_NOTIFICATION = "send_notification"
    RUN_CHECK_SUITE = "run_check_suite"
    SUBMIT_TASK = "submit_task"


class SqlTable(StrEnum):
    """Allowed SQLite operational tables."""

    BATCHES = "batches"
    QC_FLAGS = "qc_flags"
    COMPLIANCE_TICKETS = "compliance_tickets"
    AUDIT_LOG = "audit_log"


class SqlWriteAction(StrEnum):
    """Allowed write actions for sql_write."""

    INSERT = "insert"
    UPDATE = "update"


class NotificationChannel(StrEnum):
    """Allowed notification channels."""

    EMAIL = "email"
    QA_ESCALATION = "qa_escalation"
    RELEASE_APPROVAL = "release_approval"
    SLACK_OPS = "slack_ops"


def _validate_workspace_relative_path(path: str) -> str:
    """Reject absolute paths and parent-directory traversal attempts."""
    cleaned = path.strip()
    if not cleaned:
        raise ValueError("path must be non-empty")
    if cleaned.startswith("/") or cleaned.startswith("\\") or ".." in cleaned.split("/"):
        raise ValueError("path must be relative to /workspace without parent traversal")
    return cleaned


# --- Tool 1: run_python ---


class RunPythonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1, max_length=32_000, description="Python source to execute inside /workspace.")
    timeout_sec: int = Field(default=10, ge=1, le=30, description="Execution timeout in seconds.")


class RunPythonResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    duration_ms: int = Field(ge=0)


# --- Tool 2: sql_query / sql_write (flat-typed, no nested filters dict) ---


class SqlQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: SqlTable
    batch_id: str | None = Field(default=None, max_length=64)
    site_id: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=64)
    qc_flag: str | None = Field(default=None, max_length=64)
    ticket_id: str | None = Field(default=None, max_length=64)
    assignee: str | None = Field(default=None, max_length=64)
    min_date: str | None = Field(default=None, max_length=32, description="ISO-8601 inclusive lower bound.")
    max_date: str | None = Field(default=None, max_length=32, description="ISO-8601 inclusive upper bound.")
    fields: list[str] | None = Field(default=None, max_length=20, description="Optional column projection.")
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=5000)


class SqlQueryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: SqlTable
    rows: list[dict[str, str | int | float | bool | None]]
    total_matched: int = Field(ge=0)
    truncated: bool = False


class SqlWriteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: SqlTable
    action: SqlWriteAction
    record_id: str = Field(..., min_length=1, max_length=64)
    batch_id: str | None = Field(default=None, max_length=64)
    site_id: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=64)
    qc_flag: str | None = Field(default=None, max_length=64)
    assignee: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=2000)
    approval_code: str | None = Field(default=None, max_length=64)


class SqlWriteResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    table: SqlTable
    action: SqlWriteAction
    record_id: str
    rows_affected: int = Field(ge=0)
    error: str | None = None


# --- Tool 3: read_file / write_file ---


class ReadFileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., min_length=1, max_length=256)

    @field_validator("path")
    @classmethod
    def _check_path(cls, value: str) -> str:
        return _validate_workspace_relative_path(value)


class ReadFileResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    path: str
    content: str | None = None
    size_bytes: int = Field(default=0, ge=0)
    error: str | None = None


class WriteFileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(..., min_length=1, max_length=256)
    content: str = Field(..., max_length=200_000)

    @field_validator("path")
    @classmethod
    def _check_path(cls, value: str) -> str:
        return _validate_workspace_relative_path(value)


class WriteFileResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    path: str
    bytes_written: int = Field(default=0, ge=0)
    error: str | None = None


# --- Tool 4: send_notification ---


class SendNotificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: str = Field(..., min_length=1, max_length=64)
    channel: NotificationChannel
    message: str = Field(..., min_length=1, max_length=4000)


class SendNotificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    notification_id: str
    recipient_id: str
    channel: NotificationChannel
    error: str | None = None


# --- Tool 5: run_check_suite ---


class RunCheckSuiteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suite_name: Literal["default"] = "default"


class CheckCaseResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    passed: bool
    detail: str = ""


class RunCheckSuiteResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    checks_passed: int = Field(ge=0)
    checks_total: int = Field(ge=0)
    cases: list[CheckCaseResult]
    duration_ms: int = Field(ge=0)


# --- Tool 6: submit_task ---


class SubmitTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=1, max_length=8000)
    artifact_paths: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("artifact_paths")
    @classmethod
    def _check_artifact_paths(cls, values: list[str]) -> list[str]:
        return [_validate_workspace_relative_path(v) for v in values]


class SubmitTaskResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: bool
    episode_terminated: Literal[True] = True
    missing_artifacts: list[str] = Field(default_factory=list)
