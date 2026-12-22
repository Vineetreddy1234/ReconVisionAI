"""Unit tests for the username rules in app/services/input_service.py."""

import pytest

from app.services.input_service import InvalidUsernameError, normalize_username, validate_username


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("john_doe", "john_doe"),
        (" John_Doe", "john_doe"),
        ("JOHN_DOE", "john_doe"),
        ("john_doe\n", "john_doe"),
        ("\tjohn.doe-99 ", "john.doe-99"),
        ("x" * 100, "x" * 100),
    ],
)
def test_normalize_username(raw: str, canonical: str) -> None:
    assert normalize_username(raw) == canonical


def test_normalization_only_changes_case_and_outer_whitespace() -> None:
    assert normalize_username(" A.b_C-1 ") == "a.b_c-1"
    assert validate_username(" A.b_C-1 ") == "A.b_C-1"


@pytest.mark.parametrize(
    "raw",
    [
        "john doe",
        "john/doe",
        "john\\doe",
        "https://example.com",
        "john;test",
        "john;rm -rf",
        "<john>",
        "john@doe",
        "'john'",
        '"john"',
        "john' OR '1'='1",
        "admin'--",
        "$(whoami)",
        "`id`",
        "john|doe",
        "john\ndoe",
        "jöhn",  # non-ASCII letters are not in the allowed set
        "ｊｏｈｎ",  # full-width letters must not be folded into ASCII
    ],
)
def test_invalid_usernames_rejected(raw: str) -> None:
    with pytest.raises(InvalidUsernameError, match="may only contain"):
        normalize_username(raw)


@pytest.mark.parametrize(("raw", "message"), [("", "required"), ("   ", "required"), ("x" * 101, "at most 100")])
def test_empty_and_oversized_usernames_rejected(raw: str, message: str) -> None:
    with pytest.raises(InvalidUsernameError, match=message):
        normalize_username(raw)
