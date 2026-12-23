"""Fail on vulnerable NuGet packages.

`dotnet list package --vulnerable` can exit 0 even when it finds something, and prints errors
(for example an unreachable feed) as `problems` in its JSON. So parse the JSON and decide here.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

SOLUTION = "target/DocumentVault.slnx"


@dataclass(frozen=True)
class Finding:
    project: str
    package: str
    version: str
    severity: str
    advisory: str


def parse_report(report: dict[str, Any]) -> tuple[list[Finding], list[str]]:
    """Returns (vulnerable packages, problems that make the report untrustworthy)."""
    problems = [str(p.get("text", p)) for p in report.get("problems", [])]
    if "projects" not in report:
        problems.append("report has no projects")
    findings = []
    for project in report.get("projects", []):
        problems += [str(p.get("text", p)) for p in project.get("problems", [])]
        name = str(project.get("path", "?")).rsplit("/", 1)[-1]
        for framework in project.get("frameworks", []):
            for key in ("topLevelPackages", "transitivePackages"):
                for package in framework.get(key, []):
                    for vuln in package.get("vulnerabilities", []):
                        findings.append(
                            Finding(
                                project=name,
                                package=str(package.get("id")),
                                version=str(package.get("resolvedVersion")),
                                severity=str(vuln.get("severity")),
                                advisory=str(vuln.get("advisoryurl")),
                            )
                        )
    return findings, problems


def main() -> int:
    proc = subprocess.run(
        ["dotnet", "list", SOLUTION, "package", "--vulnerable", "--include-transitive", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        print(f"could not parse dotnet output (exit {proc.returncode}):\n{proc.stdout}\n{proc.stderr}", file=sys.stderr)
        return 1
    findings, problems = parse_report(report)
    for problem in problems:
        print(f"PROBLEM: {problem}", file=sys.stderr)
    for f in findings:
        print(f"VULNERABLE: {f.project}: {f.package} {f.version} ({f.severity}) {f.advisory}", file=sys.stderr)
    if proc.returncode != 0 or findings or problems:
        return 1
    print(f"no vulnerable NuGet packages in {len(report['projects'])} projects (direct and transitive)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
