"""The docker argv must carry every sandbox limit. Pure: builds the argv, runs nothing."""

from pathlib import Path

from patchgate.sandbox.runner import SANDBOX_ENV, SandboxConfig, docker_argv


def _argv() -> list[str]:
    return docker_argv(SandboxConfig(), Path("/tmp/copy"), ["dotnet", "--version"], name="pg-test")


def _pairs(argv: list[str]) -> set[tuple[str, str]]:
    return {(argv[i], argv[i + 1]) for i in range(len(argv) - 1)}


def test_no_network() -> None:
    assert ("--network", "none") in _pairs(_argv())


def test_non_root_user() -> None:
    assert ("--user", "10001:10001") in _pairs(_argv())


def test_read_only_root_and_no_privileges() -> None:
    argv = _argv()
    assert "--read-only" in argv
    assert ("--cap-drop", "ALL") in _pairs(argv)
    assert ("--security-opt", "no-new-privileges") in _pairs(argv)


def test_resource_limits() -> None:
    pairs = _pairs(_argv())
    assert ("--pids-limit", "512") in pairs
    assert ("--memory", "2g") in pairs
    assert ("--memory-swap", "2g") in pairs
    assert ("--cpus", "2") in pairs


def test_size_limited_tmpfs_for_tmp_and_home() -> None:
    tmpfs = [v for k, v in _pairs(_argv()) if k == "--tmpfs"]
    assert any(v.startswith("/tmp:") and "size=" in v for v in tmpfs)
    assert any(v.startswith("/home/sandbox:") and "size=" in v for v in tmpfs)


def test_only_the_workspace_copy_is_mounted() -> None:
    mounts = [v for k, v in _pairs(_argv()) if k in ("-v", "--volume", "--mount")]
    assert mounts == ["/tmp/copy:/work:rw"]


def test_docker_socket_is_never_mounted() -> None:
    assert not any("docker.sock" in a for a in _argv())


def test_fresh_container_removed_after_run() -> None:
    argv = _argv()
    assert "--rm" in argv
    assert ("--name", "pg-test") in _pairs(argv)


def test_env_is_explicit_and_holds_no_secret() -> None:
    envs = [v for k, v in _pairs(_argv()) if k in ("-e", "--env")]
    # NAME=value only: a bare `-e NAME` would copy the host's value into the container.
    assert all("=" in e for e in envs)
    names = {e.split("=", 1)[0] for e in envs}
    assert names == set(SANDBOX_ENV)
    assert not any("KEY" in n or "TOKEN" in n or "SECRET" in n for n in names)


def test_command_comes_last_after_the_image() -> None:
    argv = _argv()
    image_index = argv.index(SandboxConfig().image)
    assert argv[image_index + 1 :] == ["dotnet", "--version"]


def test_reclaim_runs_isolated_as_the_sandbox_user(tmp_path: Path) -> None:
    from patchgate.sandbox.runner import reclaim_argv  # noqa: PLC0415

    argv = reclaim_argv(SandboxConfig(), tmp_path)
    assert argv[:3] == ["docker", "run", "--rm"]
    for flag in ("--network", "--read-only", "--cap-drop", "--security-opt"):
        assert flag in argv
    assert argv[argv.index("--user") + 1] == "10001:10001"
    assert argv[-4:] == ["chmod", "-R", "a+rwX", "/work"]
    assert "/var/run/docker.sock" not in " ".join(argv)


def test_files_owned_by_the_host_user_need_no_reclaim(tmp_path: Path) -> None:
    from patchgate.sandbox.runner import foreign_owned  # noqa: PLC0415

    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "f.txt").write_text("x")
    assert not foreign_owned(tmp_path)
