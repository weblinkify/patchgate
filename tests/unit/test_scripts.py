import json
from pathlib import Path

import pytest

from scripts import check_docs, coverage_summary, dotnet_coverage

COBERTURA = """<?xml version="1.0"?>
<coverage><packages><package><classes>
<class filename="{file}"><lines>{lines}</lines></class>
</classes></package></packages></coverage>"""


def _report(path: Path, file: str, hits: dict[int, int]) -> None:
    lines = "".join(f'<line number="{n}" hits="{h}"/>' for n, h in hits.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(COBERTURA.format(file=file, lines=lines))


def test_coverage_counts_a_line_covered_by_any_report(tmp_path: Path) -> None:
    _report(tmp_path / "a" / "coverage.cobertura.xml", "A.cs", {1: 1, 2: 0, 3: 0, 4: 0})
    _report(tmp_path / "b" / "coverage.cobertura.xml", "A.cs", {1: 0, 2: 3, 3: 0, 4: 0})
    merged = dotnet_coverage.merge(sorted(tmp_path.rglob("coverage.cobertura.xml")))
    assert dotnet_coverage.rate(merged) == pytest.approx(0.5)


def test_coverage_fails_below_minimum(tmp_path: Path) -> None:
    _report(tmp_path / "a" / "coverage.cobertura.xml", "A.cs", {1: 1, 2: 0})
    assert dotnet_coverage.main([str(tmp_path), "--min", "85"]) == 1
    assert dotnet_coverage.main([str(tmp_path), "--min", "50", "--out", str(tmp_path / "o.json")]) == 0
    assert '"line_rate": 50.0' in (tmp_path / "o.json").read_text()


def test_coverage_fails_without_reports(tmp_path: Path) -> None:
    assert dotnet_coverage.main([str(tmp_path), "--min", "85"]) == 1


def test_empty_license_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "LICENSE").write_text("")
    assert check_docs.check_license(tmp_path)


def test_missing_license_is_rejected(tmp_path: Path) -> None:
    assert check_docs.check_license(tmp_path) == ["LICENSE is missing"]


def test_repo_license_is_mit() -> None:
    assert check_docs.check_license(check_docs.ROOT) == []


def test_broken_relative_link_is_reported(tmp_path: Path) -> None:
    (tmp_path / "ok.md").write_text("x")
    doc = tmp_path / "doc.md"
    doc.write_text(
        "[fine](ok.md) [anchor](#top) [web](https://example.com) [gone](missing.md)\n"
        "```\n[code](nope.md)\n```"
    )
    assert check_docs.check_links(tmp_path, [doc]) == ["doc.md: broken link missing.md"]


def test_coverage_summary_reads_both_languages(tmp_path: Path) -> None:
    assert "not measured" in coverage_summary.summary(tmp_path)
    (tmp_path / "python.json").write_text('{"totals": {"percent_covered": 91.234}}')
    (tmp_path / "dotnet.json").write_text('{"line_rate": 88.0}')
    text = coverage_summary.summary(tmp_path)
    assert "| Python | 91.2% | 85% |" in text
    assert "| .NET | 88.0% | 85% |" in text


def _sdk_repo(tmp_path: Path, global_version: str, from_line: str) -> Path:
    (tmp_path / "target").mkdir()
    (tmp_path / "target/global.json").write_text(json.dumps({"sdk": {"version": global_version}}))
    docker = tmp_path / check_docs.DOCKERFILE
    docker.parent.mkdir(parents=True)
    docker.write_text(from_line + "\n")
    return tmp_path


def test_sdk_versions_match_in_repo() -> None:
    assert check_docs.check_sdk_version(check_docs.ROOT) == []


def test_sdk_version_drift_is_reported(tmp_path: Path) -> None:
    repo = _sdk_repo(tmp_path, "10.0.500", "FROM mcr.microsoft.com/dotnet/sdk:10.0.405@sha256:" + "a" * 64)
    assert check_docs.check_sdk_version(repo) == [
        "sandbox SDK 10.0.405 differs from target/global.json 10.0.500"
    ]


def test_unpinned_sdk_image_is_reported(tmp_path: Path) -> None:
    repo = _sdk_repo(tmp_path, "10.0.405", "FROM mcr.microsoft.com/dotnet/sdk:10.0")
    assert "must use" in check_docs.check_sdk_version(repo)[0]
