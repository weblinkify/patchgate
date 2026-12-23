"""Small builders for domain objects used across unit tests."""

from patchgate.domain.plan import Plan, PlannedTestFile
from patchgate.domain.run import Run
from patchgate.domain.spec import parse_spec

SPEC_TEXT = """# Spec 900: Example

Some context.

## Acceptance criteria

- **AC-001**: The first thing works.
- **AC-002**: The second thing works.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
"""


def make_plan(summary: str = "Add the feature") -> Plan:
    return Plan(
        summary=summary,
        steps=["Write failing tests", "Implement"],
        files_to_change=["target/src/DocumentVault/Access/AccessPolicy.cs"],
        new_test_files=[
            PlannedTestFile(
                path="target/tests/DocumentVault.UnitTests/ExampleTests.cs", criteria=["AC-001", "AC-002"]
            )
        ],
    )


def make_run(run_id: str = "run-1") -> Run:
    return Run.start(run_id=run_id, spec=parse_spec(SPEC_TEXT), spec_path="specs/900.md")
