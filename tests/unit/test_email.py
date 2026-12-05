import smtplib
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.services.email_backends import (
    ConsoleEmailBackend,
    EmailMessage,
    SmtpEmailBackend,
    build_email_backend,
)
from app.services.email_service import (
    CeleryEmailDispatcher,
    EmailService,
    InlineEmailDispatcher,
    build_email_dispatcher,
)

BASE = {
    "database_url": "postgresql+asyncpg://u:p@localhost/db",
    "redis_url": "redis://localhost:6379/0",
}


def make(**overrides: object) -> Settings:
    return Settings(_env_file=None, app_env="testing", **{**BASE, **overrides})  # type: ignore[arg-type]


class Recorder:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def dispatch(self, message: EmailMessage) -> None:
        self.sent.append(message)


async def test_verification_email_contains_a_url_encoded_link() -> None:
    recorder = Recorder()
    service = EmailService(make(frontend_base_url="https://app.nutribot.example/"), recorder)
    await service.send_verification_email("a@example.com", "tok-en+/=")
    message = recorder.sent[0]
    assert message.to == "a@example.com"
    assert "https://app.nutribot.example/verify-email?token=tok-en%2B%2F%3D" in message.text_body
    assert "24 hours" in message.text_body


async def test_reset_email_mentions_expiry_and_safe_ignore_text() -> None:
    recorder = Recorder()
    await EmailService(make(), recorder).send_password_reset_email("a@example.com", "abc")
    body = recorder.sent[0].text_body
    assert "reset-password?token=abc" in body
    assert "60 minutes" in body
    assert "ignore this email" in body


async def test_dispatch_failures_are_swallowed_not_raised() -> None:
    class Failing:
        async def dispatch(self, message: EmailMessage) -> None:
            raise RuntimeError("boom")

    await EmailService(make(), Failing()).send_verification_email("a@example.com", "t")


def test_console_backend_writes_message_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    ConsoleEmailBackend().send(EmailMessage("a@example.com", "Hello", "Body link"))
    out = capsys.readouterr().out
    assert "a@example.com" in out and "Body link" in out


def test_smtp_backend_uses_starttls_login_and_sends(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    smtp_cls = MagicMock()
    smtp_cls.return_value.__enter__.return_value = client
    monkeypatch.setattr(smtplib, "SMTP", smtp_cls)

    settings = make(
        email_backend="smtp", smtp_host="smtp.example.com", smtp_username="u", smtp_password="p"
    )
    SmtpEmailBackend(settings).send(EmailMessage("to@example.com", "Subj", "Text"))

    smtp_cls.assert_called_once_with("smtp.example.com", 587, timeout=15)
    client.starttls.assert_called_once()
    client.login.assert_called_once_with("u", "p")
    sent = client.send_message.call_args.args[0]
    assert sent["To"] == "to@example.com" and sent["Subject"] == "Subj"


def test_backend_and_dispatcher_selection() -> None:
    assert isinstance(build_email_backend(make()), ConsoleEmailBackend)
    smtp = make(email_backend="smtp", smtp_host="h")
    assert isinstance(build_email_backend(smtp), SmtpEmailBackend)
    assert isinstance(
        build_email_dispatcher(make(email_dispatch_mode="inline"), ConsoleEmailBackend()),
        InlineEmailDispatcher,
    )
    assert isinstance(
        build_email_dispatcher(make(email_dispatch_mode="celery"), ConsoleEmailBackend()),
        CeleryEmailDispatcher,
    )


@pytest.mark.parametrize("env", ["staging", "production"])
def test_console_email_backend_is_refused_outside_local_environments(env: str) -> None:
    with pytest.raises(ValueError, match="console"):
        Settings(_env_file=None, app_env=env, jwt_secret_key="s" * 40, allowed_hosts=["h"], **BASE)  # type: ignore[arg-type]


def test_smtp_requires_a_host_outside_local_environments() -> None:
    with pytest.raises(ValueError, match="SMTP_HOST"):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret_key="s" * 40,
            email_backend="smtp",
            allowed_hosts=["h"],
            **BASE,  # type: ignore[arg-type]
        )
