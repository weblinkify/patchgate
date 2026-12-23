import pytest
from pydantic import ValidationError

from patchgate.domain.plan import ExistingTestChange, Plan
from tests.unit.factories import make_plan


def test_plan_hash_is_stable() -> None:
    assert make_plan().sha256() == make_plan().sha256()
    assert len(make_plan().sha256()) == 64


def test_any_change_changes_the_hash() -> None:
    base = make_plan()
    changed = base.model_copy(update={"steps": [*base.steps, "One more"]})
    assert base.sha256() != changed.sha256()


def test_plan_requires_a_test_file() -> None:
    with pytest.raises(ValidationError):
        Plan(summary="x", steps=["y"], files_to_change=[], new_test_files=[])


def test_existing_test_change_needs_a_reason() -> None:
    with pytest.raises(ValidationError):
        ExistingTestChange(path="target/tests/A.cs", reason="")


def test_plan_criteria_lists_all_covered_ids() -> None:
    assert make_plan().covered_criteria() == {"AC-001", "AC-002"}
