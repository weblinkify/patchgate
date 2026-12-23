import pytest

from patchgate.domain.spec import SpecError, parse_spec
from tests.unit.factories import SPEC_TEXT


def test_parses_title_criteria_and_paths() -> None:
    spec = parse_spec(SPEC_TEXT)
    assert spec.title == "Spec 900: Example"
    assert [c.id for c in spec.criteria] == ["AC-001", "AC-002"]
    assert spec.criteria[0].text == "The first thing works."
    assert spec.allowed_paths == ["target/src/DocumentVault/**", "target/tests/**"]


def test_hash_is_stable_and_changes_with_text() -> None:
    assert parse_spec(SPEC_TEXT).sha256 == parse_spec(SPEC_TEXT).sha256
    assert parse_spec(SPEC_TEXT).sha256 != parse_spec(SPEC_TEXT + "\nmore").sha256


def test_spec_without_criteria_is_rejected() -> None:
    with pytest.raises(SpecError, match="acceptance criteria"):
        parse_spec("# T\n\n## Allowed paths\n\n- `a/**`\n")


def test_duplicate_criteria_are_rejected() -> None:
    text = SPEC_TEXT.replace("AC-002", "AC-001")
    with pytest.raises(SpecError, match="duplicate"):
        parse_spec(text)


def test_spec_without_allowed_paths_is_rejected() -> None:
    with pytest.raises(SpecError, match="allowed paths"):
        parse_spec("# T\n\n## Acceptance criteria\n\n- **AC-001**: x\n")


@pytest.mark.parametrize("bad", ["/etc/**", "../x/**", "a/../../b"])
def test_allowed_paths_must_stay_relative(bad: str) -> None:
    text = SPEC_TEXT.replace("`target/tests/**`", f"`{bad}`")
    with pytest.raises(SpecError, match="relative"):
        parse_spec(text)


def test_missing_title_is_rejected() -> None:
    with pytest.raises(SpecError, match="title"):
        parse_spec(SPEC_TEXT.replace("# Spec 900: Example", "no title"))


def test_clarification_section_is_kept() -> None:
    spec = parse_spec(SPEC_TEXT + "\n## Open questions\n\n- Which timezone?\n")
    assert spec.open_questions == ["Which timezone?"]
