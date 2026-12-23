"""Integration fixtures. These tests need Docker; they fail (not skip) without it, because a
skipped sandbox test proves nothing."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from patchgate.sandbox.runner import DEFAULT_IMAGE, DockerSandbox, SandboxConfig

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def sandbox_image() -> str:
    found = subprocess.run(["docker", "image", "inspect", DEFAULT_IMAGE], capture_output=True, check=False)
    if found.returncode != 0:
        subprocess.run(
            ["docker", "build", "-t", DEFAULT_IMAGE, "-f", "src/patchgate/sandbox/image/Dockerfile", "."],
            cwd=ROOT,
            check=True,
        )
    return DEFAULT_IMAGE


@pytest.fixture
def sandbox(sandbox_image: str) -> DockerSandbox:
    return DockerSandbox(SandboxConfig(image=sandbox_image, timeout_seconds=120))


@pytest.fixture
def target_workspace(tmp_path: Path) -> Path:
    """A fresh copy of target/ laid out like the repo (workspace/target/...)."""
    ws = tmp_path / "ws"
    shutil.copytree(
        ROOT / "target", ws / "target", ignore=shutil.ignore_patterns("bin", "obj", "TestResults")
    )
    return ws
