"""Tests for auto-place order feature (risk-based sizing and route).

These tests verify that the TradingService.auto_place_order_for_signal and the
/api/v1/signals/{id}/auto-place route work as expected.
"""

from httpx import AsyncClient
import pytest
from backend.app import app
from models.broker import BrokerType
from models.signal import SignalType
from services.broker_service import BrokerService
from services.signal_service import SignalService
from services.trade_service import TradingService


@pytest.mark.asyncio
async def test_auto_place_order_for_signal_service(test_session, override_get_session) -> None:
    """Test auto-place order sizing using risk_percent and account balance."""
    broker_service = BrokerService(test_session)
    signal_service = SignalService(test_session)
    trading_service = TradingService(test_session)

    connection = await broker_service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated Auto",
        api_key="sim",
        api_secret="sim",
        account_id="sim-auto",
    )
    assert connection is not None

    signal = await signal_service.create_signal(
        user_id=1,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1995.0,
        take_profit=2010.0,
        confidence_score=85.0,
        reasoning="Signal for auto-place sizing test.",
    )
    assert signal is not None

    # Use risk-based sizing: risk 1% of a $10,000 account
    order = await trading_service.auto_place_order_for_signal(
        signal_id=signal.id,
        user_id=1,
        broker_connection_id=connection.id,
        quantity=None,
        risk_percent=1.0,
        account_balance=10000.0,
        confidence_threshold=75.0,
    )

    assert order is not None
    assert order.signal_id == signal.id
    # stop_distance = 5.0, risk_amount = 100 -> quantity = 20.0
    assert round(order.quantity, 5) == round(10000.0 * 0.01 / abs(signal.entry_price - signal.stop_loss), 5)


@pytest.mark.asyncio
async def test_auto_place_order_for_signal_route(test_session, override_get_session) -> None:
    """Test auto-place via API route using risk-based sizing."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        register_response = await client.post(
            "/api/v1/auth/register",
            json={"email": "routeauto@example.com", "password": "StrongPass123!"},
        )
        assert register_response.status_code == 201
        user_id = register_response.json()["id"]

        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "routeauto@example.com", "password": "StrongPass123!"},
        )
        assert login_response.status_code == 200
        access_token = login_response.json()["access_token"]

        broker_service = BrokerService(test_session)
        signal_service = SignalService(test_session)

        connection = await broker_service.create_broker_connection(
            user_id=user_id,
            broker_type=BrokerType.SIMULATED,
            connection_name="Simulated Auto Route",
            api_key="sim",
            api_secret="sim",
            account_id="sim-auto-route",
        )
        assert connection is not None

        signal = await signal_service.create_signal(
            user_id=user_id,
            signal_type=SignalType.BUY,
            entry_price=2000.0,
            stop_loss=1998.0,
            take_profit=2010.0,
            confidence_score=88.0,
            reasoning="Route auto-place BUY signal.",
        )
        assert signal is not None

        response = await client.post(
            f"/api/v1/signals/{signal.id}/auto-place",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "broker_connection_id": connection.id,
                "risk_percent": 1.0,
                "account_balance": 5000.0,
                "confidence_threshold": 75.0,
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["signal_id"] == signal.id
        assert float(data["quantity"]) > 0
