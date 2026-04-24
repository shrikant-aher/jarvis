import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.fixture(autouse=True)
def clear_env(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)


async def test_notify_task_no_token_returns_silently(monkeypatch):
    """With no token configured, notify_task must not raise."""
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)
    await telegram_notify.notify_task("Deploy app", priority="critical")  # must not raise


async def test_notify_task_critical_emoji(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)

    posted = {}
    async def fake_post(url, *, json=None, **kwargs):
        posted.update(json or {})
        resp = MagicMock()
        return resp

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = fake_post

    with patch("httpx.AsyncClient", return_value=mock_client):
        await telegram_notify.notify_task("Fix login", priority="critical", due="2026-05-01", project="web")

    assert "🔴" in posted["text"]
    assert "Fix login" in posted["text"]
    assert "web" in posted["text"]
    assert "2026-05-01" in posted["text"]


async def test_notify_task_medium_emoji(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)

    posted = {}
    async def fake_post(url, *, json=None, **kwargs):
        posted.update(json or {})
        return MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = fake_post

    with patch("httpx.AsyncClient", return_value=mock_client):
        await telegram_notify.notify_task("Review PR", priority="medium")

    assert "🟠" in posted["text"]


async def test_briefing_no_token_returns_silently(monkeypatch):
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)
    await telegram_notify.send_morning_briefing([], [])  # must not raise


async def test_briefing_includes_tasks(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "tok")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
    import importlib
    import telegram_notify
    importlib.reload(telegram_notify)

    posted = {}
    async def fake_post(url, *, json=None, **kwargs):
        posted.update(json or {})
        return MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = fake_post

    tasks = [{"title": "Ship v2", "priority": "critical"}]
    events = [{"start": "9:00 AM", "title": "Team standup"}]

    with patch("httpx.AsyncClient", return_value=mock_client):
        await telegram_notify.send_morning_briefing(tasks, events)

    assert "Ship v2" in posted["text"]
    assert "Team standup" in posted["text"]
    assert "🔴" in posted["text"]
