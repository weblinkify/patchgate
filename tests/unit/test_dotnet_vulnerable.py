from __future__ import annotations

from scripts.dotnet_vulnerable import parse_report

CLEAN = {"version": 1, "projects": [{"path": "/x/A.csproj"}]}


def test_clean_report_has_no_findings() -> None:
    assert parse_report(CLEAN) == ([], [])


def test_transitive_vulnerability_is_found_even_if_exit_code_was_zero() -> None:
    report = {
        "projects": [
            {
                "path": "/x/App.csproj",
                "frameworks": [
                    {
                        "framework": "net10.0",
                        "transitivePackages": [
                            {
                                "id": "Some.Package",
                                "resolvedVersion": "1.0.0",
                                "vulnerabilities": [{"severity": "High", "advisoryurl": "https://example.invalid/a"}],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    findings, problems = parse_report(report)
    assert problems == []
    assert [(f.project, f.package, f.severity) for f in findings] == [("App.csproj", "Some.Package", "High")]


def test_feed_problems_make_the_report_untrustworthy() -> None:
    _, problems = parse_report({"problems": [{"text": "Unable to load the service index"}], "projects": []})
    assert problems == ["Unable to load the service index"]
    assert parse_report({})[1] == ["report has no projects"]
