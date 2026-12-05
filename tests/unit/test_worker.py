from collections.abc import Iterator
from types import ModuleType

import pytest

from app.core.config import get_settings
from app.services.email_backends import EmailMessage
from app.services.email_service import CeleryEmailDispatcher, InlineEmailDispatcher


class _RecordingBackend:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[ModuleType, ModuleType]]:
    """The worker modules build their Celery app from settings at import time."""
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://t:t@127.0.0.1:5432/t")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    get_settings.cache_clear()
    from app.worker import celery_app, tasks

    yield tasks, celery_app
    get_settings.cache_clear()


def test_email_task_sends_through_the_configured_backend(
    worker: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    tasks, _ = worker
    backend = _RecordingBackend()
    monkeypatch.setattr(tasks, "build_email_backend", lambda _settings: backend)
    tasks.send_email_task.run("a@example.com", "Hello", "Body")
    assert backend.sent == [EmailMessage(to="a@example.com", subject="Hello", text_body="Body")]


def test_celery_is_configured_safely(worker: tuple[ModuleType, ModuleType]) -> None:
    conf = worker[1].celery_app.conf
    assert conf.task_serializer == "json"
    assert list(conf.accept_content) == ["json"]  # never unpickle messages from the broker
    assert conf.task_acks_late is True
    assert "email.send" in worker[1].celery_app.tasks


async def test_celery_dispatcher_enqueues_without_sending(
    worker: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    queued: list[tuple[str, ...]] = []
    monkeypatch.setattr(worker[0].send_email_task, "delay", lambda *args: queued.append(args))
    message = EmailMessage(to="a@example.com", subject="Hi", text_body="B")
    await CeleryEmailDispatcher().dispatch(message)
    assert queued == [("a@example.com", "Hi", "B")]


async def test_inline_dispatcher_sends_immediately() -> None:
    backend = _RecordingBackend()
    message = EmailMessage(to="a@example.com", subject="Hi", text_body="B")
    await InlineEmailDispatcher(backend).dispatch(message)
    assert backend.sent == [message]
