"""Isolated Docker runner for bio-ops-sandbox (--network none, non-root, <500 ms tmpfs reset)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path


DEFAULT_IMAGE = "bio-ops-sandbox:latest"


class DockerSandboxRunner:
    """Manages a warm, network-isolated Docker container with a tmpfs-backed /workspace."""

    def __init__(
        self,
        image: str = DEFAULT_IMAGE,
        use_docker: bool = True,
        memory_limit: str = "512m",
        cpu_limit: str = "1.0",
    ) -> None:
        self.image = image
        self.use_docker = use_docker
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit
        self.session_id = uuid.uuid4().hex[:12]
        self.container_name = f"bio_ops_{self.session_id}"
        self._base_dir = self._create_tmpfs_dir()
        self.workspace_dir = self._base_dir / "workspace"
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.workspace_dir, 0o777)
        self._started = False

    def _create_tmpfs_dir(self) -> Path:
        shm = Path("/dev/shm")
        parent = shm if shm.is_dir() and os.access(shm, os.W_OK) else Path(tempfile.gettempdir())
        root = parent / f"bio_ops_{self.session_id}"
        root.mkdir(parents=True, exist_ok=True)
        return root

    def start(self) -> None:
        if not self.use_docker or self._started:
            return
        cmd = [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            self.container_name,
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            self.memory_limit,
            "--cpus",
            self.cpu_limit,
            "--pids-limit",
            "64",
            "--user",
            "1000:1000",
            "--tmpfs",
            "/tmp:rw,size=64m,uid=1000,gid=1000",
            "-v",
            f"{self.workspace_dir}:/workspace:rw",
            self.image,
            "sleep",
            "infinity",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Failed to start sandbox container: {res.stderr.strip()}")
        self._started = True

    def reset_workspace(self, files: dict[str, str]) -> int:
        """Clear and repopulate /workspace in tmpfs; returns elapsed milliseconds."""
        t0 = time.perf_counter()
        if self.use_docker and not self._started:
            self.start()
        for child in list(self.workspace_dir.iterdir()):
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
        for rel_path, content in files.items():
            target = self._resolve_safe(rel_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        return int((time.perf_counter() - t0) * 1000)

    def _resolve_safe(self, rel_path: str) -> Path:
        root = self.workspace_dir.resolve()
        target = (root / rel_path).resolve()
        if root != target and root not in target.parents:
            raise ValueError(f"Path escapes /workspace: {rel_path}")
        return target

    def read_workspace_file(self, rel_path: str) -> str:
        target = self._resolve_safe(rel_path)
        return target.read_text(encoding="utf-8")

    def write_workspace_file(self, rel_path: str, content: str) -> int:
        target = self._resolve_safe(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        encoded = content.encode("utf-8")
        target.write_bytes(encoded)
        return len(encoded)

    def list_workspace_files(self) -> dict[str, str]:
        snapshot: dict[str, str] = {}
        root = self.workspace_dir.resolve()
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                rel = path.relative_to(root).as_posix()
                try:
                    snapshot[rel] = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    snapshot[rel] = "<binary>"
        return snapshot

    def run_python(self, code: str, timeout_sec: int = 10) -> tuple[int, str, str, bool, int]:
        """Execute Python inside the isolated container (or local fallback if use_docker=False)."""
        t0 = time.perf_counter()
        if self.use_docker:
            if not self._started:
                self.start()
            cmd = [
                "docker",
                "exec",
                "-i",
                "-u",
                "1000:1000",
                "-w",
                "/workspace",
                self.container_name,
                "python3",
                "-I",
                "-",
            ]
        else:
            cmd = ["python3", "-I", "-"]

        try:
            res = subprocess.run(
                cmd,
                input=code,
                cwd=None if self.use_docker else str(self.workspace_dir),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            return res.returncode, res.stdout[:16_000], res.stderr[:16_000], False, elapsed_ms
        except subprocess.TimeoutExpired as exc:
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            err = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
            return 124, out[:16_000], (err + "\n[Timed out]").strip()[:16_000], True, elapsed_ms

    def close(self) -> None:
        if self._started:
            subprocess.run(
                ["docker", "rm", "-f", self.container_name],
                capture_output=True,
                text=True,
                check=False,
            )
            self._started = False
        if self._base_dir.exists():
            shutil.rmtree(self._base_dir, ignore_errors=True)

    def __enter__(self) -> DockerSandboxRunner:
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
