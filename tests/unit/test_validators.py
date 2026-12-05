import pytest

from app.utils.validators import normalise_email, validate_password_policy


def test_acceptable_password_passes_through_unchanged() -> None:
    assert validate_password_policy("correct horse battery") == "correct horse battery"


@pytest.mark.parametrize(
    ("password", "email", "fragment"),
    [
        ("short", None, "at least"),
        ("x" * 129, None, "at most"),
        (" " * 12, None, "blank"),
        ("Password123", None, "common"),
        ("Alice@Example.com", "alice@example.com", "same as the email"),
    ],
)
def test_bad_passwords_are_rejected_with_a_reason(
    password: str, email: str | None, fragment: str
) -> None:
    with pytest.raises(ValueError, match=fragment):
        validate_password_policy(password, email=email)


def test_boundary_lengths_are_accepted() -> None:
    validate_password_policy("a1b2c3d4e5")
    validate_password_policy("x" * 128)


def test_normalise_email() -> None:
    assert normalise_email("  Alice@Example.COM ") == "alice@example.com"
