from pathlib import Path

import pytest

from patchgate.domain.criteria import TestOutcome
from patchgate.dotnet.build_errors import parse_build_errors
from patchgate.dotnet.coverage import find_reports, line_rate, merge_cobertura
from patchgate.dotnet.tests_source import parse_test_methods
from patchgate.dotnet.trx import parse_trx_files

TRX = """<?xml version="1.0" encoding="utf-8"?>
<TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">
  <Results>
    <UnitTestResult testName="Ns.ATests.Passes" outcome="Passed" />
    <UnitTestResult testName="Ns.ATests.Fails" outcome="Failed">
      <Output><ErrorInfo><Message>Assert.Equal() Failure: Values differ</Message>
      <StackTrace>at Ns.ATests.Fails()</StackTrace></ErrorInfo></Output>
    </UnitTestResult>
    <UnitTestResult testName="Ns.ATests.Skipped" outcome="NotExecuted" />
    <UnitTestResult testName="Ns.ATests.Theory(x: 1)" outcome="Passed" />
  </Results>
</TestRun>
"""


def test_trx_results_are_parsed(tmp_path: Path) -> None:
    (tmp_path / "a.trx").write_text(TRX)
    results = parse_trx_files(tmp_path)
    assert results["Ns.ATests.Passes"].outcome is TestOutcome.PASSED
    assert results["Ns.ATests.Fails"].outcome is TestOutcome.FAILED
    assert results["Ns.ATests.Fails"].message.startswith("Assert.Equal()")
    assert results["Ns.ATests.Skipped"].outcome is TestOutcome.SKIPPED
    assert "Ns.ATests.Theory(x: 1)" in results


def test_trx_from_several_projects_are_combined(tmp_path: Path) -> None:
    (tmp_path / "a.trx").write_text(TRX)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.trx").write_text(TRX.replace("Ns.ATests", "Ns.BTests"))
    assert len(parse_trx_files(tmp_path)) == 8


def test_no_trx_gives_empty_results(tmp_path: Path) -> None:
    assert parse_trx_files(tmp_path) == {}


BUILD_OUTPUT = """
  Restored /work/target/src/DocumentVault/DocumentVault.csproj
/work/target/tests/DocumentVault.UnitTests/ExpiryTests.cs(12,23): error CS0117: 'AccessPolicy' does not contain a definition for 'IsExpired' [/work/target/tests/DocumentVault.UnitTests/DocumentVault.UnitTests.csproj]
/work/target/tests/DocumentVault.UnitTests/ExpiryTests.cs(12,23): error CS0117: 'AccessPolicy' does not contain a definition for 'IsExpired' [/work/target/tests/DocumentVault.UnitTests/DocumentVault.UnitTests.csproj]
/work/target/src/DocumentVault/Program.cs(3,1): warning CS8019: Unnecessary using directive. [/work/x.csproj]
/work/target/src/DocumentVault/Program.cs(4,1): error CS1002: ; expected [/work/x.csproj]
"""


def test_build_errors_are_parsed_and_deduplicated() -> None:
    errors = parse_build_errors(BUILD_OUTPUT)
    assert [(e.file, e.code) for e in errors] == [
        ("target/tests/DocumentVault.UnitTests/ExpiryTests.cs", "CS0117"),
        ("target/src/DocumentVault/Program.cs", "CS1002"),
    ]
    assert errors[0].line == 12


SOURCE = """using DocumentVault.Access;

namespace DocumentVault.UnitTests;

public class ExpiryTests
{
    [Fact]
    [Trait("AC", "AC-001")]
    public void Expired_grant_is_ignored() { }

    [Theory, Trait("AC", "AC-002"), Trait("AC", "AC-003")]
    [InlineData(1)]
    public async Task Several(int x) { await Task.Yield(); }

    [Fact]
    public void Untagged() { }

    private static void Helper() { }
}

[Trait("AC", "AC-004")]
public sealed class Other
{
    [Fact]
    public void Inherits_class_trait() { }
}
"""


def test_test_methods_and_ac_traits_are_parsed() -> None:
    methods = {m.full_name: m.criteria for m in parse_test_methods(SOURCE)}
    assert methods == {
        "DocumentVault.UnitTests.ExpiryTests.Expired_grant_is_ignored": ["AC-001"],
        "DocumentVault.UnitTests.ExpiryTests.Several": ["AC-002", "AC-003"],
        "DocumentVault.UnitTests.ExpiryTests.Untagged": [],
        "DocumentVault.UnitTests.Other.Inherits_class_trait": ["AC-004"],
    }


def test_block_namespace_is_supported() -> None:
    src = "namespace A.B {\n public class C {\n  [Fact] public void D() {}\n }\n}\n"
    assert [m.full_name for m in parse_test_methods(src)] == ["A.B.C.D"]


COBERTURA = """<?xml version="1.0"?><coverage><packages><package><classes>
<class filename="{f}"><lines>{lines}</lines></class></classes></package></packages></coverage>"""


@pytest.mark.parametrize(("hits_a", "hits_b", "expected"), [((1, 0), (0, 1), 1.0), ((0, 0), (0, 0), 0.0)])
def test_coverage_merge_is_a_union(
    tmp_path: Path, hits_a: tuple[int, int], hits_b: tuple[int, int], expected: float
) -> None:
    for name, hits in (("a", hits_a), ("b", hits_b)):
        lines = "".join(f'<line number="{i + 1}" hits="{h}"/>' for i, h in enumerate(hits))
        (tmp_path / name).mkdir()
        (tmp_path / name / "host_2026-12-23.cobertura.xml").write_text(COBERTURA.format(f="X.cs", lines=lines))
    assert line_rate(merge_cobertura(sorted(tmp_path.rglob("*.cobertura.xml")))) == expected


def test_find_reports_picks_up_microsoft_collector_names(tmp_path: Path) -> None:
    (tmp_path / "guid1").mkdir()
    (tmp_path / "guid1" / "host_2026-12-23.10_00_00.cobertura.xml").write_text("<coverage/>")
    (tmp_path / "guid1" / "results.trx").write_text("<x/>")
    (tmp_path / "other.xml").write_text("<x/>")
    assert [p.name for p in find_reports(tmp_path)] == ["host_2026-12-23.10_00_00.cobertura.xml"]
