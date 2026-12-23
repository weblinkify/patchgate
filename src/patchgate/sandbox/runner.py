"""Runs one command in a fresh, locked-down container.

Each call copies the workspace to a throwaway directory and mounts only that copy, so code the
agent wrote (including its tests) cannot change the real workspace, the harness or the host.
The model key lives in the harness process; the container gets an explicit, fixed environment.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from patchgate.policy.commands import RESULTS_DIR

SANDBOX_UID = "10001"
DEFAULT_IMAGE = "patchgate-sandbox:local"
_OUTPUT_LIMIT = 200_000

# The complete environment inside the container. Nothing from the host is forwarded.
SANDBOX_ENV: dict[str, str] = {
    "HOME": "/home/sandbox",
    "DOTNET_CLI_HOME": "/home/sandbox",
    "NUGET_PACKAGES": "/home/sandbox/.nuget/packages",
    "NUGET_FALLBACK_PACKAGES": "/opt/nuget/packages",
    "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
    "DOTNET_NOLOGO": "1",
    "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
    "DOTNET_GENERATE_ASPNET_CERTIFICATE": "false",
    "MSBUILDDISABLENODEREUSE": "1",
}

_COPY_IGNORE = shutil.ignore_patterns(".git", "bin", "obj", RESULTS_DIR, "node_modules", ".venv")


class SandboxConfig(BaseModel):
    image: str = DEFAULT_IMAGE
    cpus: str = "2"
    memory: str = "2g"
    pids: int = 512
    timeout_seconds: int = 300
    tmp_size: str = "512m"
    home_size: str = "1g"


class SandboxResult(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    seconds: float
    output_dir: str | None = None


class Sandbox(Protocol):
    def run(self, workspace: Path, argv: list[str], output_dir: Path | None = None) -> SandboxResult: ...


def docker_argv(config: SandboxConfig, copy_dir: Path, argv: list[str], *, name: str) -> list[str]:
    out = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--user",
        f"{SANDBOX_UID}:{SANDBOX_UID}",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        str(config.pids),
        "--memory",
        config.memory,
        "--memory-swap",
        config.memory,
        "--cpus",
        config.cpus,
        "--tmpfs",
        f"/tmp:rw,nosuid,nodev,size={config.tmp_size}",  # noqa: S108 - path inside the container
        "--tmpfs",
        f"/home/sandbox:rw,nosuid,nodev,size={config.home_size},uid={SANDBOX_UID},gid={SANDBOX_UID}",
        "-v",
        f"{copy_dir}:/work:rw",
        "-w",
        "/work",
    ]
    for key, value in SANDBOX_ENV.items():
        out += ["-e", f"{key}={value}"]
    out.append(config.image)
    out += argv
    return out


def _truncate(text: str) -> str:
    return text if len(text) <= _OUTPUT_LIMIT else text[:_OUTPUT_LIMIT] + "\n[output truncated]"


class DockerSandbox:
    def __init__(self, config: SandboxConfig | None = None) -> None:
        self.config = config or SandboxConfig()

    def run(self, workspace: Path, argv: list[str], output_dir: Path | None = None) -> SandboxResult:
        name = f"patchgate-{uuid.uuid4().hex[:12]}"
        with tempfile.TemporaryDirectory(prefix="patchgate-sbx-") as tmp:
            copy_dir = Path(tmp) / "work"
            shutil.copytree(workspace, copy_dir, ignore=_COPY_IGNORE, symlinks=True)
            _open_permissions(copy_dir)
            start = time.monotonic()
            timed_out = False
            try:
                proc = subprocess.run(
                    docker_argv(self.config, copy_dir, argv, name=name),
                    capture_output=True,
                    text=True,
                    timeout=self.config.timeout_seconds,
                    check=False,
                )
                exit_code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
            except subprocess.TimeoutExpired as exc:
                timed_out = True
                subprocess.run(["docker", "kill", name], capture_output=True, check=False)
                exit_code = 124
                stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
                stderr = "sandbox time limit reached"
            seconds = time.monotonic() - start
            if foreign_owned(copy_dir):
                subprocess.run(reclaim_argv(self.config, copy_dir), capture_output=True, check=False, timeout=120)
            saved: str | None = None
            results = copy_dir / RESULTS_DIR
            if output_dir is not None and results.is_dir():
                shutil.copytree(results, output_dir, dirs_exist_ok=True)
                saved = str(output_dir)
        return SandboxResult(
            exit_code=exit_code,
            stdout=_truncate(stdout),
            stderr=_truncate(stderr),
            timed_out=timed_out,
            seconds=round(seconds, 2),
            output_dir=saved,
        )


def foreign_owned(root: Path) -> bool:
    """True when the container left files the host user does not own (Linux; Docker Desktop remaps owners)."""
    me = os.getuid()
    for dirpath, dirnames, filenames in os.walk(root):
        for name in (*dirnames, *filenames):
            if (Path(dirpath) / name).lstat().st_uid != me:
                return True
    return False


def reclaim_argv(config: SandboxConfig, copy_dir: Path) -> list[str]:
    """Same isolation as a run; uid 10001 opens up only the files it created, so the host can delete the copy."""
    return [
        "docker", "run", "--rm", "--network", "none", "--read-only",
        "--user", f"{SANDBOX_UID}:{SANDBOX_UID}", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "-v", f"{copy_dir}:/work:rw", config.image, "chmod", "-R", "a+rwX", "/work",
    ]  # fmt: skip


def _open_permissions(root: Path) -> None:
    """The container user (uid 10001) differs from the host user; let it write its own copy."""
    for dirpath, _dirnames, filenames in os.walk(root):
        Path(dirpath).chmod(0o777)
        for name in filenames:
            path = Path(dirpath) / name
            if not path.is_symlink():
                path.chmod(0o666)
