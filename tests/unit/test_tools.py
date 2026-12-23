"""Tools take typed arguments, go through the policy, and never run a shell."""

from __future__ import annotations

from pathlib import Path

import pytest

from patchgate.domain.verdicts import ReasonCode
from patchgate.dotnet.safe_xml import UnsafeXmlError, parse_file
from patchgate.policy.paths import PathPolicy, WritePhase
from patchgate.sandbox.runner import SandboxResult
from patchgate.tools.registry import PHASE_TOOLS, ToolContext, default_registry

TRX_FAIL = """<?xml version="1.0"?>
<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010"><Results>
<UnitTestResult testName="Ns.A.Ok" outcome="Passed" />
<UnitTestResult testName="Ns.A.Bad" outcome="Failed"><Output><ErrorInfo><Message>Assert.True() Failure</Message></ErrorInfo></Output></UnitTestResult>
</Results></TestRun>"""


class FakeSandbox:
    def __init__(self, exit_code: int = 1, stdout: str = "", trx: str | None = TRX_FAIL) -> None:
        self.exit_code = exit_code
        self.stdout = stdout
        self.trx = trx
        self.calls: list[list[str]] = []

    def run(self, workspace: Path, argv: list[str], output_dir: Path | None = None) -> SandboxResult:
        self.calls.append(argv)
        if output_dir is not None and self.trx is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "r.trx").write_text(self.trx)
        return SandboxResult(
            exit_code=self.exit_code,
            stdout=self.stdout,
            stderr="",
            timed_out=False,
            seconds=0.1,
            output_dir=str(output_dir) if output_dir else None,
        )


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    root = tmp_path / "ws"
    (root / "target/src/DocumentVault").mkdir(parents=True)
    (root / "target/tests/DocumentVault.UnitTests").mkdir(parents=True)
    (root / "target/src/DocumentVault/Program.cs").write_text("var x = 1;\nvar y = 2;\n")
    (root / "target/tests/DocumentVault.UnitTests/OldTests.cs").write_text("// old\n")
    return root


def ctx(ws: Path, phase: WritePhase, sandbox: FakeSandbox | None = None) -> ToolContext:
    policy = PathPolicy(
        ws,
        ["target/src/DocumentVault/**", "target/tests/**"],
        existing_test_files=frozenset({"target/tests/DocumentVault.UnitTests/OldTests.cs"}),
        phase=phase,
    )
    return ToolContext(
        workspace=ws,
        policy=policy,
        sandbox=sandbox or FakeSandbox(),
        artifacts_dir=ws.parent / "artifacts",
        phase=phase,
    )


REG = default_registry()


def test_there_is_no_shell_tool() -> None:
    assert not {"bash", "shell", "exec", "run_command", "sh"} & set(REG.names())


def test_approve_is_never_an_agent_tool() -> None:
    assert not any("approve" in name for name in REG.names())


def test_unknown_tool_is_rejected(ws: Path) -> None:
    result = REG.call("bash", {"cmd": "rm -rf /"}, ctx(ws, WritePhase.IMPLEMENT))
    assert result.reason is ReasonCode.TOOL_NOT_ALLOWED


def test_tool_outside_its_phase_is_rejected(ws: Path) -> None:
    result = REG.call(
        "write_file", {"path": "target/src/DocumentVault/A.cs", "content": "x"}, ctx(ws, WritePhase.PLAN)
    )
    assert result.reason is ReasonCode.TOOL_NOT_ALLOWED


def test_bad_arguments_are_rejected(ws: Path) -> None:
    result = REG.call("read_file", {"path": 42, "extra": True}, ctx(ws, WritePhase.IMPLEMENT))
    assert result.reason is ReasonCode.TOOL_BAD_ARGUMENTS


def test_read_file_returns_content(ws: Path) -> None:
    result = REG.call("read_file", {"path": "target/src/DocumentVault/Program.cs"}, ctx(ws, WritePhase.PLAN))
    assert result.ok
    assert "var x = 1;" in result.output


def test_read_file_outside_workspace_is_blocked(ws: Path) -> None:
    result = REG.call("read_file", {"path": "../../etc/passwd"}, ctx(ws, WritePhase.PLAN))
    assert result.reason is ReasonCode.PATH_ESCAPES_WORKSPACE


def test_read_missing_file_is_an_error_not_a_crash(ws: Path) -> None:
    result = REG.call("read_file", {"path": "target/nope.cs"}, ctx(ws, WritePhase.PLAN))
    assert not result.ok
    assert result.reason is None


def test_write_file_creates_a_new_file(ws: Path) -> None:
    result = REG.call(
        "write_file",
        {"path": "target/src/DocumentVault/Access/New.cs", "content": "class N {}"},
        ctx(ws, WritePhase.IMPLEMENT),
    )
    assert result.ok
    assert (ws / "target/src/DocumentVault/Access/New.cs").read_text() == "class N {}"


def test_write_file_replace_requires_exactly_one_match(ws: Path) -> None:
    c = ctx(ws, WritePhase.IMPLEMENT)
    args = {"path": "target/src/DocumentVault/Program.cs", "content": "var x = 9;", "old_text": "var x = 1;"}
    assert REG.call("write_file", args, c).ok
    assert "var x = 9;" in (ws / "target/src/DocumentVault/Program.cs").read_text()
    missing = REG.call("write_file", {**args, "old_text": "not there"}, c)
    assert not missing.ok


def test_write_file_blocked_by_policy_changes_nothing(ws: Path) -> None:
    result = REG.call(
        "write_file",
        {"path": "target/tests/DocumentVault.UnitTests/OldTests.cs", "content": ""},
        ctx(ws, WritePhase.TESTS),
    )
    assert result.reason is ReasonCode.TEST_EDITED
    assert (ws / "target/tests/DocumentVault.UnitTests/OldTests.cs").read_text() == "// old\n"


def test_write_file_with_a_secret_is_blocked(ws: Path) -> None:
    content = 'const string Key = "sk-ant-api03-' + "x" * 40 + '";'
    result = REG.call(
        "write_file",
        {"path": "target/src/DocumentVault/K.cs", "content": content},
        ctx(ws, WritePhase.IMPLEMENT),
    )
    assert result.reason is ReasonCode.SECRET_DETECTED
    assert not (ws / "target/src/DocumentVault/K.cs").exists()


def test_search_finds_literal_text_and_skips_build_output(ws: Path) -> None:
    (ws / "target/src/DocumentVault/bin").mkdir()
    (ws / "target/src/DocumentVault/bin/x.cs").write_text("var x = 1;")
    result = REG.call("search", {"query": "var x"}, ctx(ws, WritePhase.PLAN))
    assert result.ok
    assert "target/src/DocumentVault/Program.cs:1:" in result.output
    assert "bin/" not in result.output


def test_search_treats_query_as_literal_not_regex(ws: Path) -> None:
    result = REG.call("search", {"query": "(.*)+"}, ctx(ws, WritePhase.PLAN))
    assert result.ok
    assert "no matches" in result.output


def test_run_tests_uses_the_allow_listed_command_and_summarises(ws: Path) -> None:
    sandbox = FakeSandbox(exit_code=1)
    result = REG.call("run_tests", {}, ctx(ws, WritePhase.IMPLEMENT, sandbox))
    assert sandbox.calls[0][:3] == ["dotnet", "test", "target/DocumentVault.slnx"]
    assert result.data["passed"] == 1
    assert result.data["failed"] == ["Ns.A.Bad"]
    assert "Assert.True() Failure" in result.output


def test_run_tests_rejects_a_filter_with_shell_syntax(ws: Path) -> None:
    result = REG.call("run_tests", {"filter": "x; rm -rf /"}, ctx(ws, WritePhase.IMPLEMENT))
    assert result.reason is ReasonCode.COMMAND_NOT_ALLOWED


def test_run_tests_reports_build_errors(ws: Path) -> None:
    out = "/work/target/src/DocumentVault/A.cs(1,1): error CS1002: ; expected [/work/x.csproj]"
    result = REG.call(
        "run_tests", {}, ctx(ws, WritePhase.IMPLEMENT, FakeSandbox(exit_code=1, stdout=out, trx=None))
    )
    assert "CS1002" in result.output
    assert result.data["build_errors"] == 1


def test_request_transition_is_only_a_request(ws: Path) -> None:
    result = REG.call(
        "request_transition", {"to": "IMPLEMENTED", "claim": "all tests pass"}, ctx(ws, WritePhase.IMPLEMENT)
    )
    assert result.ok
    assert result.data == {"requested": "IMPLEMENTED", "claim": "all tests pass"}


def test_ask_human_carries_the_question(ws: Path) -> None:
    result = REG.call("ask_human", {"question": "Which timezone?"}, ctx(ws, WritePhase.PLAN))
    assert result.data == {"question": "Which timezone?"}


def test_submit_plan_validates_the_plan(ws: Path) -> None:
    bad = REG.call("submit_plan", {"plan": {"summary": "x"}}, ctx(ws, WritePhase.PLAN))
    assert bad.reason is ReasonCode.TOOL_BAD_ARGUMENTS


def test_every_phase_lists_only_known_tools() -> None:
    for tools in PHASE_TOOLS.values():
        assert tools <= set(REG.names())


def test_tool_specs_have_json_schemas() -> None:
    specs = REG.specs(PHASE_TOOLS[WritePhase.IMPLEMENT])
    assert {s["name"] for s in specs} == PHASE_TOOLS[WritePhase.IMPLEMENT]
    assert all(s["input_schema"]["type"] == "object" for s in specs)


def test_unsafe_xml_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "x.trx"
    path.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
    with pytest.raises(UnsafeXmlError):
        parse_file(path)
