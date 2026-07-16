import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app import app
from alerts.notification_service import NotificationService, AlertResult
from models.user import User
from services.auth_service import AuthService
import routes.dependencies as deps


@pytest.mark.asyncio
async def test_notification_service_unsupported_channel() -> None:
    """NotificationService should reject unsupported channels."""
    service = NotificationService()
    result = await service.send_alert(
        channel="fax",
        message="Test message",
        subject="Test",
        recipient="user@example.com",
    )
    assert not result.success
    assert "Unsupported alert channel" in result.message


@pytest.mark.asyncio
async def test_notification_service_telegram_missing_configuration() -> None:
    """Telegram send should fail when configuration is not set."""
    service = NotificationService()
    result = await service.send_telegram("hello world")
    assert not result.success
    assert "Telegram bot token or chat id is not configured" in result.message


@pytest.mark.asyncio
async def test_alert_route_send_telegram_success(test_session: AsyncSession, override_get_session) -> None:
    """The alert route should accept a telegram alert request and return success."""
    auth_service = AuthService(test_session)
    user = await auth_service.register_user(
        email="alert_user@example.com",
        password="StrongPass123!",
    )

    async def _get_current_user() -> User:
        return user

    app.dependency_overrides[deps.get_current_user] = _get_current_user

    expected = AlertResult(True, "telegram", "Telegram message sent", {"chat_id": "123"})
    service_patch = AsyncMock(return_value=expected)
    from alerts.notification_service import NotificationService as NS

    original_send_alert = NS.send_alert
    NS.send_alert = service_patch

    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/alerts/send",
                json={
                    "channel": "telegram",
                    "message": "Test alert",
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["channel"] == "telegram"
    finally:
        NS.send_alert = original_send_alert
        app.dependency_overrides.clear()
