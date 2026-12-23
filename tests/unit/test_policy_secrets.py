"""Secrets are scanned in model input, diffs and logs, and redacted before anything is stored."""

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from patchgate.policy.secrets import REDACTED, redact, scan

FAKE_ANTHROPIC = "sk-ant-api03-" + "A" * 40
FAKE_GITHUB = "ghp_" + "b" * 36
FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"


@pytest.mark.parametrize(
    "text",
    [
        f"key={FAKE_ANTHROPIC}",
        f"token: {FAKE_GITHUB}",
        f"aws {FAKE_AWS}",
        "-----BEGIN RSA PRIVATE KEY-----\nabc",
        'password = "hunter2hunter2hunter2"',
        "Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456",
    ],
)
def test_known_secret_shapes_are_found(text: str) -> None:
    assert scan(text)


def test_known_value_is_found_even_without_a_known_shape() -> None:
    assert scan("the value is plain-but-secret-123", known=["plain-but-secret-123"])


def test_short_known_values_are_ignored_to_avoid_noise() -> None:
    assert not scan("abc", known=["abc"])


def test_clean_text_has_no_findings() -> None:
    assert scan("public sealed record Grant(Guid DocumentId, string UserId);") == []


def test_redact_replaces_every_finding() -> None:
    text = f"a {FAKE_ANTHROPIC} b {FAKE_GITHUB} c"
    out = redact(text)
    assert FAKE_ANTHROPIC not in out
    assert FAKE_GITHUB not in out
    assert out.count("[REDACTED]") == 2


def test_redact_known_value() -> None:
    assert redact("x my-known-secret-value y", known=["my-known-secret-value"]) == "x [REDACTED] y"


_secret = st.text(alphabet=st.characters(min_codepoint=33, max_codepoint=126), min_size=8, max_size=40)


@given(before=st.text(max_size=200), secret=_secret, after=st.text(max_size=200))
def test_known_secret_never_survives_redaction(before: str, secret: str, after: str) -> None:
    assume(secret not in REDACTED)  # a "secret" that is part of the marker itself cannot be told apart
    text = before + secret + after
    assert secret not in redact(text, [secret])
    assert scan(text, [secret])


def test_overlapping_findings_do_not_leak_the_tail_of_a_secret() -> None:
    # The pattern match stops at the quote, inside the known value. Skipping the known value
    # because it overlaps used to leave "'SECRET-TAIL-123" in the output.
    known = "xyz'SECRET-TAIL-123"
    text = "password=aaaaaaaaaaaa" + known + " end"
    out = redact(text, [known])
    assert "SECRET-TAIL" not in out
    assert out.endswith(" end")
