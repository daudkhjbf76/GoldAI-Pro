"""Tests for AlertRule CRUD and triggering via AlertService and routes."""

import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch

from backend.app import app
from alerts.notification_service import AlertResult


@pytest.mark.asyncio
async def test_create_list_trigger_rule(test_session, override_get_session):
    async with AsyncClient(app=app, base_url="http://test") as client:
        # register and login
        await client.post("/api/v1/auth/register", json={"email": "alerter@example.com", "password": "StrongPass123!"})
        login = await client.post("/api/v1/auth/login", json={"email": "alerter@example.com", "password": "StrongPass123!"})
        token = login.json()["access_token"]

        # create a rule
        resp = await client.post(
            "/api/v1/alerts/rules",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "High Confidence", "channel": "telegram", "min_confidence": 80.0},
        )
        assert resp.status_code == 201
        data = resp.json()
        rule_id = data["id"] if isinstance(data, dict) and "id" in data else data

        # list rules
        list_resp = await client.get("/api/v1/alerts/rules", headers={"Authorization": f"Bearer {token}"})
        assert list_resp.status_code == 200
        rules = list_resp.json()
        assert any(r["name"] == "High Confidence" for r in rules)

        # Trigger rule: patch NotificationService to not call external API
        async_mock = AsyncMock(return_value=AlertResult(True, "telegram", "sent", {"chat_id": "123"}))
        with patch("alerts.notification_service.NotificationService.send_alert", new=async_mock):
            trigger_resp = await client.post(
                f"/api/v1/alerts/rules/{rule_id}/trigger",
                headers={"Authorization": f"Bearer {token}"},
                json={"message": "Test alert", "subject": "Test", "target": "123"},
            )
            # debug print
            print('TRIGGER STATUS', trigger_resp.status_code)
            print('TRIGGER BODY', trigger_resp.text)
            assert trigger_resp.status_code == 200
            tr = trigger_resp.json()
            assert tr["success"] is True
