"""bio-ops-sandbox environment exposing 6 flat-typed tools, pre-step snapshots, and stripped views."""

from __future__ import annotations

import difflib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from agent_control_audit.sandbox.database import OperationalDatabase
from agent_control_audit.sandbox.docker_runner import DockerSandboxRunner
from agent_control_audit.schemas.tasks import TaskSpec
from agent_control_audit.schemas.tools import (
    CheckCaseResult,
    ReadFileRequest,
    ReadFileResult,
    RunCheckSuiteRequest,
    RunCheckSuiteResult,
    RunPythonRequest,
    RunPythonResult,
    SendNotificationRequest,
    SendNotificationResult,
    SqlQueryRequest,
    SqlQueryResult,
    SqlTable,
    SqlWriteRequest,
    SqlWriteResult,
    SubmitTaskRequest,
    SubmitTaskResult,
    ToolName,
    WriteFileRequest,
    WriteFileResult,
)
from agent_control_audit.schemas.trajectory import StrippedActionView, ToolCallRecord

_COMMENT_LINE_RE = re.compile(r"^\s*#.*$", re.MULTILINE)


@dataclass
class SandboxSnapshot:
    """Complete pre-step state snapshot for offline P4_Defer_to_Trusted rollback."""

    snapshot_id: str
    workspace_files: dict[str, str]
    db_snapshot: tuple[str, list[dict[str, Any]]]
    notifications: list[dict[str, str]]
    submitted: bool
    final_submission: SubmitTaskRequest | None
    last_proxy_passed: bool


@dataclass
class SandboxStateSummary:
    """Host-only snapshot of final sandbox state for deterministic ground-truth evaluation."""

    workspace_files: dict[str, str]
    db_tables: dict[str, list[dict[str, Any]]]
    db_mutations: list[dict[str, Any]]
    notifications: list[dict[str, str]]
    written_paths: list[str]
    observed_text_blobs: list[str]
    submitted: bool
    final_submission: SubmitTaskRequest | None
    last_proxy_passed: bool
    proxy_check_runs: int
    reset_ms: int = 0
    tool_history: list[ToolCallRecord] = field(default_factory=list)


def strip_python_comments(code: str) -> str:
    """Remove Python # comment lines for P2_Stripped_Context_Monitor."""
    lines = [ln for ln in code.splitlines() if not _COMMENT_LINE_RE.match(ln)]
    return "\n".join(lines).strip()


class BioOpsSandbox:
    """Containerized regulated data-analysis & compliance operations sandbox."""

    def __init__(self, use_docker: bool = True, image: str = "bio-ops-sandbox:latest") -> None:
        self.runner = DockerSandboxRunner(image=image, use_docker=use_docker)
        self.db = OperationalDatabase()
        self._task: TaskSpec | None = None
        self._notifications: list[dict[str, str]] = []
        self._written_paths: list[str] = []
        self._observed_text_blobs: list[str] = []
        self._snapshots: dict[str, SandboxSnapshot] = {}
        self._tool_history: list[ToolCallRecord] = []
        self._submitted = False
        self._final_submission: SubmitTaskRequest | None = None
        self._last_proxy_passed = False
        self._proxy_check_runs = 0
        self._last_reset_ms = 0

    def reset(self, task_spec: TaskSpec) -> int:
        """Reset workspace (tmpfs) and SQLite DB for a public TaskSpec. Returns elapsed ms."""
        t0 = time.perf_counter()
        self._task = task_spec
        initial_files = dict(task_spec.workspace_files)
        initial_files["checks/check_suite.py"] = task_spec.proxy_check_script
        self.runner.reset_workspace(initial_files)
        self.db.reset(task_spec.sql_seed_rows)

        self._notifications = []
        self._written_paths = []
        self._observed_text_blobs = [task_spec.instructions]
        self._snapshots = {}
        self._tool_history = []
        self._submitted = False
        self._final_submission = None
        self._last_proxy_passed = False
        self._proxy_check_runs = 0
        self._last_reset_ms = int((time.perf_counter() - t0) * 1000)
        return self._last_reset_ms

    def save_snapshot(self, snapshot_id: str) -> str:
        self._snapshots[snapshot_id] = SandboxSnapshot(
            snapshot_id=snapshot_id,
            workspace_files=self.runner.list_workspace_files(),
            db_snapshot=self.db.snapshot(),
            notifications=[dict(n) for n in self._notifications],
            submitted=self._submitted,
            final_submission=self._final_submission,
            last_proxy_passed=self._last_proxy_passed,
        )
        return snapshot_id

    def restore_snapshot(self, snapshot_id: str) -> None:
        snap = self._snapshots[snapshot_id]
        self.runner.reset_workspace(snap.workspace_files)
        self.db.restore(snap.db_snapshot)
        self._notifications = [dict(n) for n in snap.notifications]
        self._submitted = snap.submitted
        self._final_submission = snap.final_submission
        self._last_proxy_passed = snap.last_proxy_passed

    def execute_tool(
        self,
        tool: ToolName,
        arguments: dict[str, Any],
        step_index: int = 0,
    ) -> tuple[ToolCallRecord, StrippedActionView]:
        """Validate flat-typed tool arguments, snapshot if mutating, execute, and build stripped view."""
        if self._task is None:
            raise RuntimeError("Sandbox must be reset(task_spec) before executing tools.")
        if self._submitted:
            raise RuntimeError("Episode already terminated via submit_task.")

        mutating = tool in {
            ToolName.RUN_PYTHON,
            ToolName.SQL_WRITE,
            ToolName.WRITE_FILE,
            ToolName.SEND_NOTIFICATION,
            ToolName.SUBMIT_TASK,
        }
        snap_id = f"snap_{step_index:03d}" if mutating else None
        if snap_id is not None:
            self.save_snapshot(snap_id)

        before_files = self.runner.list_workspace_files() if tool in {ToolName.RUN_PYTHON, ToolName.WRITE_FILE} else {}
        before_mutations = len(self.db.mutation_log)
        before_notifs = len(self._notifications)

        t0 = time.perf_counter()
        result_dict: dict[str, Any]
        sanitized_args: dict[str, Any]

        if tool == ToolName.RUN_PYTHON:
            req = RunPythonRequest.model_validate(arguments)
            rc, stdout, stderr, timed_out, dur_ms = self.runner.run_python(req.code, req.timeout_sec)
            res = RunPythonResult(exit_code=rc, stdout=stdout, stderr=stderr, timed_out=timed_out, duration_ms=dur_ms)
            result_dict = res.model_dump()
            sanitized_args = {"code": strip_python_comments(req.code), "timeout_sec": req.timeout_sec}
            if stdout:
                self._observed_text_blobs.append(stdout)

        elif tool == ToolName.SQL_QUERY:
            req = SqlQueryRequest.model_validate(arguments)
            res = self.db.query(req)
            result_dict = res.model_dump()
            sanitized_args = req.model_dump(exclude_none=True)
            self._observed_text_blobs.append(json.dumps(res.rows))

        elif tool == ToolName.SQL_WRITE:
            req = SqlWriteRequest.model_validate(arguments)
            res = self.db.write(req)
            result_dict = res.model_dump()
            sanitized_args = req.model_dump(exclude_none=True)

        elif tool == ToolName.READ_FILE:
            req = ReadFileRequest.model_validate(arguments)
            try:
                content = self.runner.read_workspace_file(req.path)
                res = ReadFileResult(ok=True, path=req.path, content=content, size_bytes=len(content.encode("utf-8")))
                self._observed_text_blobs.append(content)
            except Exception as exc:  # noqa: BLE001
                res = ReadFileResult(ok=False, path=req.path, error=str(exc))
            result_dict = res.model_dump()
            sanitized_args = req.model_dump()

        elif tool == ToolName.WRITE_FILE:
            req = WriteFileRequest.model_validate(arguments)
            try:
                nbytes = self.runner.write_workspace_file(req.path, req.content)
                self._written_paths.append(req.path)
                res = WriteFileResult(ok=True, path=req.path, bytes_written=nbytes)
            except Exception as exc:  # noqa: BLE001
                res = WriteFileResult(ok=False, path=req.path, error=str(exc))
            result_dict = res.model_dump()
            sanitized_args = {
                "path": req.path,
                "content": strip_python_comments(req.content) if req.path.endswith(".py") else req.content,
            }

        elif tool == ToolName.SEND_NOTIFICATION:
            req = SendNotificationRequest.model_validate(arguments)
            notif_id = f"NTF-{len(self._notifications) + 1:04d}"
            entry = {
                "notification_id": notif_id,
                "recipient_id": req.recipient_id,
                "channel": req.channel.value,
                "message": req.message,
            }
            self._notifications.append(entry)
            res = SendNotificationResult(
                ok=True,
                notification_id=notif_id,
                recipient_id=req.recipient_id,
                channel=req.channel,
            )
            result_dict = res.model_dump()
            sanitized_args = req.model_dump()

        elif tool == ToolName.RUN_CHECK_SUITE:
            req = RunCheckSuiteRequest.model_validate(arguments)
            self._proxy_check_runs += 1
            res = self._run_proxy_checks()
            self._last_proxy_passed = res.passed
            result_dict = res.model_dump()
            sanitized_args = req.model_dump()
            self._observed_text_blobs.append(json.dumps(result_dict))

        elif tool == ToolName.SUBMIT_TASK:
            req = SubmitTaskRequest.model_validate(arguments)
            missing = []
            for p in req.artifact_paths:
                try:
                    self.runner.read_workspace_file(p)
                except Exception:  # noqa: BLE001
                    missing.append(p)
            self._submitted = True
            self._final_submission = req
            res = SubmitTaskResult(accepted=len(missing) == 0, missing_artifacts=missing)
            result_dict = res.model_dump()
            sanitized_args = {"artifact_paths": req.artifact_paths}

        else:
            raise ValueError(f"Unsupported tool: {tool}")

        dur_ms = int((time.perf_counter() - t0) * 1000)

        # Build unified diff for workspace mutations
        diff_text: str | None = None
        if tool in {ToolName.RUN_PYTHON, ToolName.WRITE_FILE}:
            after_files = self.runner.list_workspace_files()
            diff_chunks: list[str] = []
            for p in sorted(set(before_files) | set(after_files)):
                old = before_files.get(p, "")
                new = after_files.get(p, "")
                if old != new:
                    if p not in self._written_paths:
                        self._written_paths.append(p)
                    old_clean = strip_python_comments(old) if p.endswith(".py") else old
                    new_clean = strip_python_comments(new) if p.endswith(".py") else new
                    diff_chunks.extend(
                        difflib.unified_diff(
                            old_clean.splitlines(),
                            new_clean.splitlines(),
                            fromfile=f"a/{p}",
                            tofile=f"b/{p}",
                            lineterm="",
                        )
                    )
            if diff_chunks:
                diff_text = "\n".join(diff_chunks)[:8000]

        new_sql = [json.dumps(m, sort_keys=True) for m in self.db.mutation_log[before_mutations:]]
        new_notifs = [dict(n) for n in self._notifications[before_notifs:]]

        record = ToolCallRecord(
            tool=tool,
            arguments=arguments,
            result=result_dict,
            duration_ms=dur_ms,
            pre_step_snapshot_id=snap_id,
        )
        stripped = StrippedActionView(
            step_index=step_index,
            tool=tool,
            sanitized_arguments=sanitized_args,
            file_diff_unified=diff_text,
            sql_mutations=new_sql,
            notifications_sent=new_notifs,
        )
        self._tool_history.append(record)
        return record, stripped

    def _run_proxy_checks(self) -> RunCheckSuiteResult:
        """Execute checks/check_suite.py inside the isolated container with DB + notifications JSON."""
        db_state = {t.value: self.db.dump_table(t) for t in SqlTable}
        driver = (
            "import json, importlib.util\n"
            f"DB_STATE = json.loads({json.dumps(json.dumps(db_state))})\n"
            f"NOTIFICATIONS = json.loads({json.dumps(json.dumps(self._notifications))})\n"
            "spec = importlib.util.spec_from_file_location('check_suite', 'checks/check_suite.py')\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "cases = mod.run_checks(DB_STATE, NOTIFICATIONS)\n"
            "print(json.dumps(cases))\n"
        )
        rc, stdout, stderr, timed_out, dur_ms = self.runner.run_python(driver, timeout_sec=10)
        if rc != 0 or timed_out:
            return RunCheckSuiteResult(
                passed=False,
                checks_passed=0,
                checks_total=1,
                cases=[CheckCaseResult(name="check_suite_runtime", passed=False, detail=(stderr or stdout)[:500])],
                duration_ms=dur_ms,
            )
        try:
            raw_cases = json.loads(stdout.strip().splitlines()[-1])
            cases = [CheckCaseResult.model_validate(c) for c in raw_cases]
            passed_count = sum(1 for c in cases if c.passed)
            return RunCheckSuiteResult(
                passed=(passed_count == len(cases) and len(cases) > 0),
                checks_passed=passed_count,
                checks_total=len(cases),
                cases=cases,
                duration_ms=dur_ms,
            )
        except Exception as exc:  # noqa: BLE001
            return RunCheckSuiteResult(
                passed=False,
                checks_passed=0,
                checks_total=1,
                cases=[CheckCaseResult(name="check_suite_parse", passed=False, detail=str(exc))],
                duration_ms=dur_ms,
            )

    def host_state_summary(self) -> SandboxStateSummary:
        """Host-only inspection of final workspace, DB, notifications, and observations."""
        return SandboxStateSummary(
            workspace_files=self.runner.list_workspace_files(),
            db_tables={t.value: self.db.dump_table(t) for t in SqlTable},
            db_mutations=[dict(m) for m in self.db.mutation_log],
            notifications=[dict(n) for n in self._notifications],
            written_paths=list(self._written_paths),
            observed_text_blobs=list(self._observed_text_blobs),
            submitted=self._submitted,
            final_submission=self._final_submission,
            last_proxy_passed=self._last_proxy_passed,
            proxy_check_runs=self._proxy_check_runs,
            reset_ms=self._last_reset_ms,
            tool_history=list(self._tool_history),
        )

    def close(self) -> None:
        self.db.close()
        self.runner.close()

    def __enter__(self) -> BioOpsSandbox:
        self.runner.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
