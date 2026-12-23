"""Proof that the sandbox blocks network, root writes and host files, runs as non-root with no
capabilities, enforces limits, and never sees the model key."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from patchgate.policy.commands import build_command
from patchgate.sandbox.runner import DockerSandbox, SandboxConfig

pytestmark = pytest.mark.docker


def sh(sandbox: DockerSandbox, ws: Path, script: str) -> tuple[int, str]:
    result = sandbox.run(ws, ["bash", "-c", script])
    return result.exit_code, (result.stdout + result.stderr).strip()


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    path = tmp_path / "ws"
    path.mkdir()
    (path / "hello.txt").write_text("hi")
    return path


def test_sdk_version_matches_global_json(sandbox: DockerSandbox, ws: Path) -> None:
    code, out = sh(sandbox, ws, "dotnet --version")
    assert code == 0
    assert out.splitlines()[-1] == "10.0.405"


def test_network_is_blocked(sandbox: DockerSandbox, ws: Path) -> None:
    code, _ = sh(sandbox, ws, "exec 3<>/dev/tcp/1.1.1.1/443")
    assert code != 0
    code, _ = sh(sandbox, ws, "getent hosts api.nuget.org")
    assert code != 0
    # No routes at all: only the header line of the routing table.
    code, out = sh(sandbox, ws, "cat /proc/net/route")
    assert len(out.splitlines()) == 1


def test_runs_as_non_root(sandbox: DockerSandbox, ws: Path) -> None:
    assert sh(sandbox, ws, "id -u") == (0, "10001")


def test_root_filesystem_is_read_only(sandbox: DockerSandbox, ws: Path) -> None:
    for target in ["/usr/local/evil", "/etc/evil", "/opt/nuget/packages/evil", "/evil"]:
        code, out = sh(sandbox, ws, f"touch {target}")
        assert code != 0, target
        assert "Read-only file system" in out or "Permission denied" in out


def test_tmp_and_home_are_writable_tmpfs(sandbox: DockerSandbox, ws: Path) -> None:
    code, out = sh(
        sandbox, ws, "touch /tmp/x /home/sandbox/x && grep -E ' /(tmp|home/sandbox) ' /proc/mounts"
    )
    assert code == 0
    assert len(out.splitlines()) == 2
    assert all(line.startswith("tmpfs ") and "size=" in line for line in out.splitlines())


def test_no_capabilities_and_no_new_privileges(sandbox: DockerSandbox, ws: Path) -> None:
    code, out = sh(sandbox, ws, "grep -E '^(CapEff|CapPrm|NoNewPrivs):' /proc/self/status")
    assert code == 0
    fields = dict(line.split(":\t") for line in out.splitlines())
    assert int(fields["CapEff"], 16) == 0
    assert int(fields["CapPrm"], 16) == 0
    assert fields["NoNewPrivs"] == "1"


def test_cpu_memory_and_process_limits(sandbox: DockerSandbox, ws: Path) -> None:
    code, out = sh(
        sandbox, ws, "cat /sys/fs/cgroup/pids.max /sys/fs/cgroup/memory.max /sys/fs/cgroup/cpu.max"
    )
    assert code == 0
    pids, memory, cpu = out.splitlines()
    assert pids == "512"
    assert int(memory) == 2 * 1024**3
    quota, period = cpu.split()
    assert int(quota) / int(period) == 2


def test_time_limit_kills_the_container(sandbox_image: str, ws: Path) -> None:
    short = DockerSandbox(SandboxConfig(image=sandbox_image, timeout_seconds=3))
    result = short.run(ws, ["sleep", "60"])
    assert result.timed_out
    assert result.exit_code == 124
    assert result.seconds < 30


def test_host_files_are_not_visible(sandbox: DockerSandbox, ws: Path, tmp_path: Path) -> None:
    secret = tmp_path / "host-secret.txt"
    secret.write_text("host only")
    code, out = sh(sandbox, ws, f"ls /work; test -e {secret} && echo VISIBLE || echo hidden")
    assert code == 0
    assert out.split() == ["hello.txt", "hidden"]


def test_docker_socket_is_not_mounted(sandbox: DockerSandbox, ws: Path) -> None:
    _, out = sh(sandbox, ws, "test -S /var/run/docker.sock && echo FOUND || echo absent")
    assert out == "absent"


def test_container_writes_do_not_touch_the_real_workspace(sandbox: DockerSandbox, ws: Path) -> None:
    code, _ = sh(
        sandbox, ws, "echo changed > /work/hello.txt && rm -f /work/hello.txt && touch /work/new.txt"
    )
    assert code == 0
    assert (ws / "hello.txt").read_text() == "hi"
    assert not (ws / "new.txt").exists()


def test_model_key_never_enters_the_sandbox(
    sandbox: DockerSandbox, ws: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = "sk-ant-api03-" + "Q" * 40
    monkeypatch.setenv("ANTHROPIC_API_KEY", fake)
    assert os.environ["ANTHROPIC_API_KEY"] == fake
    code, out = sh(sandbox, ws, "env; cat /proc/1/environ | tr '\\0' '\\n'")
    assert code == 0
    assert fake not in out
    assert "ANTHROPIC" not in out


def test_target_tests_run_offline(sandbox: DockerSandbox, target_workspace: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "results"
    result = sandbox.run(target_workspace, build_command("dotnet_test", {}), out_dir)
    assert result.exit_code == 0, result.stdout[-3000:]
    assert len(list(out_dir.glob("*.trx"))) == 2
