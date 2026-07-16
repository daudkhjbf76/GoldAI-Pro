import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch

from backend.app import app
from alerts.notification_service import AlertResult


@pytest.mark.asyncio
async def test_generate_signal_triggers_alert_send(test_session, override_get_session):
    """Generate a signal through the reasoning route and verify alert dispatch."""
    async_mock = AsyncMock(return_value=AlertResult(True, "telegram", "Telegram message sent", {"chat_id": "123"}))

    with patch("services.reasoning_service.NotificationService.send_alert", new=async_mock):
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/reasoning/generate",
                json={
                    "user_id": 1,
                    "signal_type": "BUY",
                    "entry_price": 2000.0,
                    "stop_loss": 1990.0,
                    "take_profit": 2050.0,
                    "timeframe": "5m",
                },
            )

    assert response.status_code == 201
    data = response.json()
    assert "alerts" in data
    assert isinstance(data["alerts"], list)
    assert data["alerts"][0]["success"] is True
    async_mock.assert_awaited()
