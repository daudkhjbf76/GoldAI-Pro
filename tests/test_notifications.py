"""Unit tests for NotificationService (Telegram & Firebase push) using monkeypatching of httpx AsyncClient."""

import pytest
import httpx
from alerts.notification_service import NotificationService, AlertResult


class DummyResponse:
    def __init__(self, status_code=200, json_data=None):
        self.status_code = status_code
        self._json = json_data or {"ok": True}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=None, response=None)

    def json(self):
        return self._json


@pytest.mark.asyncio
async def test_send_telegram_success(monkeypatch):
    called = {}

    async def fake_post(self, url, json=None, headers=None, timeout=None):
        called['url'] = url
        called['json'] = json
        return DummyResponse(200)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    svc = NotificationService(session=None)
    # Ensure settings have values (set via env in real runs). Set test values here.
    from config.settings import settings
    settings.TELEGRAM_BOT_TOKEN = "FAKE_BOT_TOKEN"
    settings.TELEGRAM_CHAT_ID = "12345"
    result = await svc.send_telegram("Test message", chat_id=None, user_id=1)
    assert isinstance(result, AlertResult)
    assert result.success is True
    assert called['url'].startswith("https://api.telegram.org/bot")
    assert called['json']['chat_id'] == "12345"


@pytest.mark.asyncio
async def test_send_push_failure_no_config(monkeypatch):
    svc = NotificationService(session=None)
    # When FIREBASE_SERVER_KEY or device token missing, expect failure
    result = await svc.send_push_notification("Title", "Body", device_token=None, user_id=None)
    assert isinstance(result, AlertResult)
    assert result.success is False


@pytest.mark.asyncio
async def test_send_push_success(monkeypatch):
    called = {}

    async def fake_post(self, url, headers=None, json=None, timeout=None):
        called['url'] = url
        called['headers'] = headers
        called['json'] = json
        return DummyResponse(200)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    # Temporarily set env settings via config.settings
    from config.settings import settings

    # If settings empty, set fallback values for this test
    if not settings.FIREBASE_SERVER_KEY:
        settings.FIREBASE_SERVER_KEY = "FAKE_KEY"
    if not settings.FIREBASE_DEVICE_TOKEN:
        settings.FIREBASE_DEVICE_TOKEN = "FAKE_DEVICE"

    svc = NotificationService(session=None)
    result = await svc.send_push_notification("T", "B", device_token=None)
    assert result.success is True
    assert called['url'] == "https://fcm.googleapis.com/fcm/send"
    assert called['headers']['Authorization'].startswith("key=")
    assert called['json']['notification']['title'] == "T"
