"""Tests for signal-to-broker order integration and lifecycle.

These tests verify that validated trading signals can be converted into broker orders
and that executions update both the order and the originating signal.
"""

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from backend.app import app
from models.broker import BrokerType, OrderDirection, OrderStatus
from models.signal import SignalType, SignalStatus
from services.broker_service import BrokerService
from services.signal_service import SignalService
from services.trade_service import TradingService


@pytest.mark.asyncio
async def test_place_order_from_signal(test_session, override_get_session) -> None:
    """Test that a validated signal can be placed as a broker order."""
    broker_service = BrokerService(test_session)
    signal_service = SignalService(test_session)
    trading_service = TradingService(test_session)

    # Create broker connection
    connection = await broker_service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create a pending trading signal
    signal = await signal_service.create_signal(
        user_id=1,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1990.0,
        take_profit=2010.0,
        confidence_score=75.0,
        reasoning="Validated BUY signal with stop loss and take profit.",
    )
    assert signal is not None

    order = await trading_service.place_order_for_signal(
        signal_id=signal.id,
        user_id=1,
        broker_connection_id=connection.id,
        quantity=1.0,
    )

    assert order is not None
    assert order.signal_id == signal.id
    assert order.direction == OrderDirection.BUY
    assert order.entry_price == signal.entry_price
    assert order.stop_loss == signal.stop_loss
    assert order.take_profit == signal.take_profit
    assert order.status == OrderStatus.PENDING


@pytest.mark.asyncio
async def test_execute_signal_order_updates_signal_and_position(test_session, override_get_session) -> None:
    """Test that executing a signal order updates the signal and opens a position."""
    broker_service = BrokerService(test_session)
    signal_service = SignalService(test_session)
    trading_service = TradingService(test_session)

    connection = await broker_service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    signal = await signal_service.create_signal(
        user_id=1,
        signal_type=SignalType.BUY,
        entry_price=2000.0,
        stop_loss=1990.0,
        take_profit=2010.0,
        confidence_score=82.0,
        reasoning="Signal ready for execution.",
    )
    assert signal is not None

    order = await trading_service.place_order_for_signal(
        signal_id=signal.id,
        user_id=1,
        broker_connection_id=connection.id,
        quantity=2.0,
    )
    assert order is not None

    executed_order = await trading_service.execute_signal_order(
        order_id=order.id,
        user_id=1,
        executed_price=2000.0,
        executed_quantity=2.0,
        commission=1.0,
        slippage=0.0,
    )

    assert executed_order is not None
    assert executed_order.status == OrderStatus.CLOSED
    assert executed_order.executed_price == 2000.0
    assert executed_order.executed_quantity == 2.0

    updated_signal = await signal_service.get_signal(signal.id, 1)
    assert updated_signal is not None
    assert updated_signal.status == SignalStatus.TRIGGERED

    positions = await broker_service.get_user_positions(1, active_only=False)
    assert len(positions) == 1
    position = positions[0]
    assert position.order_id == order.id
    assert position.entry_price == 2000.0
    assert position.quantity == 2.0
    assert position.profit_loss == 0.0
    assert position.is_active is True


@pytest.mark.asyncio
async def test_close_signal_position_updates_signal_and_position(test_session, override_get_session) -> None:
    """Test that closing a signal position updates the signal and closes the position."""
    broker_service = BrokerService(test_session)
    signal_service = SignalService(test_session)
    trading_service = TradingService(test_session)

    connection = await broker_service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated Close",
        api_key="sim",
        api_secret="sim",
        account_id="sim-close",
    )
    assert connection is not None

    signal = await signal_service.create_signal(
        user_id=1,
        signal_type=SignalType.SELL,
        entry_price=2100.0,
        stop_loss=2110.0,
        take_profit=2090.0,
        confidence_score=90.0,
        reasoning="Signal to be closed after execution.",
    )
    assert signal is not None

    order = await trading_service.place_order_for_signal(
        signal_id=signal.id,
        user_id=1,
        broker_connection_id=connection.id,
        quantity=1.0,
    )
    assert order is not None

    executed_order = await trading_service.execute_signal_order(
        order_id=order.id,
        user_id=1,
        executed_price=2100.0,
        executed_quantity=1.0,
    )
    assert executed_order is not None

    positions = await broker_service.get_user_positions(1, active_only=False)
    assert len(positions) == 1
    position = positions[0]

    closed_position = await trading_service.close_signal_position(
        signal_id=signal.id,
        position_id=position.id,
        user_id=1,
        close_price=2095.0,
        notes="Closing trade for test",
    )

    assert closed_position is not None
    assert closed_position.is_active is False
    assert closed_position.closed_at is not None
    assert closed_position.profit_loss is not None

    updated_signal = await signal_service.get_signal(signal.id, 1)
    assert updated_signal is not None
    assert updated_signal.status == SignalStatus.CLOSED


@pytest.mark.asyncio
async def test_place_order_from_signal_route(test_session, override_get_session) -> None:
    """Test that the signal order placement route accepts a valid signal and creates a broker order."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        register_response = await client.post(
            "/api/v1/auth/register",
            json={"email": "routeuser@example.com", "password": "StrongPass123!"},
        )
        assert register_response.status_code == 201
        user_id = register_response.json()["id"]

        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "routeuser@example.com", "password": "StrongPass123!"},
        )
        assert login_response.status_code == 200
        access_token = login_response.json()["access_token"]

        broker_service = BrokerService(test_session)
        signal_service = SignalService(test_session)

        connection = await broker_service.create_broker_connection(
            user_id=user_id,
            broker_type=BrokerType.SIMULATED,
            connection_name="Simulated Route",
            api_key="sim",
            api_secret="sim",
            account_id="sim-route",
        )
        assert connection is not None

        signal = await signal_service.create_signal(
            user_id=user_id,
            signal_type=SignalType.SELL,
            entry_price=2100.0,
            stop_loss=2110.0,
            take_profit=2090.0,
            confidence_score=70.0,
            reasoning="Route test SELL signal.",
        )
        assert signal is not None

        response = await client.post(
            f"/api/v1/signals/{signal.id}/orders",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"broker_connection_id": connection.id, "quantity": 1.0},
        )

        assert response.status_code == 201
        response_data = response.json()
        assert response_data["signal_id"] == signal.id
        assert response_data["direction"].lower() == "sell"
        assert response_data["status"].lower() == "pending"


@pytest.mark.asyncio
async def test_execute_signal_order_route_updates_signal_and_position(test_session, override_get_session) -> None:
    """Test that executing a signal order via the route updates the signal and opens a position."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        register_response = await client.post(
            "/api/v1/auth/register",
            json={"email": "routeexec@example.com", "password": "StrongPass123!"},
        )
        assert register_response.status_code == 201
        user_id = register_response.json()["id"]

        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "routeexec@example.com", "password": "StrongPass123!"},
        )
        assert login_response.status_code == 200
        access_token = login_response.json()["access_token"]

        broker_service = BrokerService(test_session)
        signal_service = SignalService(test_session)

        connection = await broker_service.create_broker_connection(
            user_id=user_id,
            broker_type=BrokerType.SIMULATED,
            connection_name="Simulated Exec Route",
            api_key="sim",
            api_secret="sim",
            account_id="sim-exec",
        )
        assert connection is not None

        signal = await signal_service.create_signal(
            user_id=user_id,
            signal_type=SignalType.BUY,
            entry_price=2000.0,
            stop_loss=1990.0,
            take_profit=2010.0,
            confidence_score=80.0,
            reasoning="Route execution BUY signal.",
        )
        assert signal is not None

        place_response = await client.post(
            f"/api/v1/signals/{signal.id}/orders",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"broker_connection_id": connection.id, "quantity": 1.0},
        )
        assert place_response.status_code == 201
        order_id = place_response.json()["id"]

        execute_response = await client.post(
            f"/api/v1/signals/{signal.id}/orders/{order_id}/execute",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "executed_price": 2000.0,
                "executed_quantity": 1.0,
                "commission": 1.0,
                "slippage": 0.0,
            },
        )

        assert execute_response.status_code == 200
        execute_data = execute_response.json()
        assert execute_data["status"].lower() == "closed"
        assert execute_data["executed_quantity"] == 1.0

        updated_signal = await signal_service.get_signal(signal.id, user_id)
        assert updated_signal is not None
        assert updated_signal.status == SignalStatus.TRIGGERED

        positions = await broker_service.get_user_positions(user_id, active_only=False)
        assert len(positions) == 1
        position = positions[0]
        assert position.order_id == order_id
        assert position.entry_price == 2000.0
        assert position.quantity == 1.0
        assert position.is_active is True


@pytest.mark.asyncio
async def test_close_signal_position_route_updates_signal_and_position(test_session, override_get_session) -> None:
    """Test closing a signal-linked position through the API route."""
    async with AsyncClient(app=app, base_url="http://test") as client:
        register_response = await client.post(
            "/api/v1/auth/register",
            json={"email": "routeclose@example.com", "password": "StrongPass123!"},
        )
        assert register_response.status_code == 201
        user_id = register_response.json()["id"]

        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "routeclose@example.com", "password": "StrongPass123!"},
        )
        assert login_response.status_code == 200
        access_token = login_response.json()["access_token"]

        broker_service = BrokerService(test_session)
        signal_service = SignalService(test_session)

        connection = await broker_service.create_broker_connection(
            user_id=user_id,
            broker_type=BrokerType.SIMULATED,
            connection_name="Simulated Close Route",
            api_key="sim",
            api_secret="sim",
            account_id="sim-close-route",
        )
        assert connection is not None

        signal = await signal_service.create_signal(
            user_id=user_id,
            signal_type=SignalType.SELL,
            entry_price=2100.0,
            stop_loss=2110.0,
            take_profit=2090.0,
            confidence_score=90.0,
            reasoning="Route close SELL signal.",
        )
        assert signal is not None

        place_response = await client.post(
            f"/api/v1/signals/{signal.id}/orders",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"broker_connection_id": connection.id, "quantity": 1.0},
        )
        assert place_response.status_code == 201
        order_id = place_response.json()["id"]

        execute_response = await client.post(
            f"/api/v1/signals/{signal.id}/orders/{order_id}/execute",
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "executed_price": 2100.0,
                "executed_quantity": 1.0,
                "commission": 1.0,
                "slippage": 0.0,
            },
        )
        assert execute_response.status_code == 200

        positions = await broker_service.get_user_positions(user_id, active_only=False)
        assert len(positions) == 1
        position_id = positions[0].id

        position_response = await client.post(
            f"/api/v1/signals/{signal.id}/positions/{position_id}/close",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"close_price": 2095.0, "notes": "Closing route position"},
        )

        assert position_response.status_code == 200
        close_data = position_response.json()
        assert close_data["is_active"] is False
        assert close_data["closed_at"] is not None

        updated_signal = await signal_service.get_signal(signal.id, user_id)
        assert updated_signal is not None
        assert updated_signal.status == SignalStatus.CLOSED


