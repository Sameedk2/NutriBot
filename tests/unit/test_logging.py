from app.core.logging import REDACTED, redact


def test_sensitive_keys_are_redacted_recursively() -> None:
    event = {
        "event": "auth.login",
        "email": "a@b.test",
        "password": "hunter2",
        "refresh_token": "abc",
        "headers": {"Authorization": "Bearer xyz", "accept": "json"},
        "items": [{"client_secret": "s"}, {"ok": 1}],
    }
    cleaned = redact(event)
    assert cleaned["password"] == REDACTED
    assert cleaned["refresh_token"] == REDACTED
    assert cleaned["headers"]["Authorization"] == REDACTED
    assert cleaned["headers"]["accept"] == "json"
    assert cleaned["items"][0]["client_secret"] == REDACTED
    assert cleaned["items"][1] == {"ok": 1}
    assert cleaned["email"] == "a@b.test"


def test_non_sensitive_lookalikes_are_kept() -> None:
    assert redact({"tokens_revoked": 3, "token_type": "bearer"}) == {
        "tokens_revoked": 3,
        "token_type": "bearer",
    }
