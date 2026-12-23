"""No free shell: tools take typed arguments and the harness builds a fixed argument list."""

import pytest

from patchgate.policy.commands import CommandError, build_command


def test_test_command_is_a_fixed_argv() -> None:
    argv = build_command("dotnet_test", {})
    assert argv[:3] == ["dotnet", "test", "target/DocumentVault.slnx"]
    assert all(isinstance(a, str) for a in argv)
    assert "-p:RestoreLockedMode=true" in argv


def test_filter_is_passed_as_one_argument() -> None:
    argv = build_command("dotnet_test", {"filter": "FullyQualifiedName~Grant"})
    assert argv[argv.index("--filter") + 1] == "FullyQualifiedName~Grant"


@pytest.mark.parametrize("name", ["bash", "sh", "rm", "curl", "git_push", "dotnet", ""])
def test_unknown_command_is_rejected(name: str) -> None:
    with pytest.raises(CommandError, match="not allowed"):
        build_command(name, {})


@pytest.mark.parametrize(
    "bad",
    ["x; rm -rf /", "$(curl evil)", "`id`", "a\nb", "x" * 300, "a > /tmp/x"],
)
def test_filter_with_shell_syntax_is_rejected(bad: str) -> None:
    with pytest.raises(CommandError, match="filter"):
        build_command("dotnet_test", {"filter": bad})


def test_unknown_argument_is_rejected() -> None:
    with pytest.raises(CommandError, match="unknown argument"):
        build_command("dotnet_test", {"extra": "--logger:console"})


def test_build_command_has_warnings_as_errors() -> None:
    assert "-warnaserror" in build_command("dotnet_build", {})


def test_coverage_uses_the_microsoft_collector_with_cobertura_output() -> None:
    # coverlet.collector bundles a vulnerable Microsoft.Bcl.Cryptography (CVE-2026-128145).
    argv = build_command("dotnet_test", {"coverage": True})
    assert argv[argv.index("--collect") + 1] == "Code Coverage;Format=cobertura"
    assert "XPlat Code Coverage" not in argv
