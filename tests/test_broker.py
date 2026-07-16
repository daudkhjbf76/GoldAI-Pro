"""Tests for broker integration, order management, and position tracking.

Tests broker connections, order lifecycle, position management, and P&L.
"""

from datetime import datetime, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app import app
from models.broker import BrokerType, OrderDirection, OrderStatus
from services.broker_service import BrokerService


@pytest.mark.asyncio
async def test_create_broker_connection(test_session: AsyncSession, override_get_session) -> None:
    """Test creating broker connection.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.OANDA,
        connection_name="Oanda Live",
        api_key="test_key",
        api_secret="test_secret",
        account_id="101-001-123456-001",
        account_type="live",
    )

    assert connection is not None
    assert connection.connection_name == "Oanda Live"
    assert connection.account_type == "live"


@pytest.mark.asyncio
async def test_list_user_connections(test_session: AsyncSession, override_get_session) -> None:
    """Test listing user broker connections.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create multiple connections
    await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.OANDA,
        connection_name="Oanda Live",
        api_key="key1",
        api_secret="secret1",
        account_id="acc1",
        account_type="live",
    )

    await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.METATRADER,
        connection_name="MT4 Demo",
        api_key="key2",
        api_secret="secret2",
        account_id="acc2",
        account_type="demo",
    )

    connections = await service.list_user_connections(1)
    assert len(connections) == 2


@pytest.mark.asyncio
async def test_create_order(test_session: AsyncSession, override_get_session) -> None:
    """Test creating an order.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create broker connection first
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create order
    order = await service.create_order(
        user_id=1,
        broker_connection_id=connection.id,
        order_type="market",
        direction="buy",
        entry_price=2000.0,
        quantity=10.0,
        stop_loss=1990.0,
        take_profit=2010.0,
        reason="AI signal",
    )

    assert order is not None
    assert order.direction == OrderDirection.BUY
    assert order.quantity == 10.0
    assert order.status == OrderStatus.PENDING


@pytest.mark.asyncio
async def test_list_user_orders(test_session: AsyncSession, override_get_session) -> None:
    """Test listing user orders.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create multiple orders
    for i in range(3):
        await service.create_order(
            user_id=1,
            broker_connection_id=connection.id,
            order_type="market",
            direction="buy" if i % 2 == 0 else "sell",
            entry_price=2000.0 + i,
            quantity=10.0 + i,
        )

    orders = await service.list_user_orders(1)
    assert len(orders) == 3


@pytest.mark.asyncio
async def test_execute_order(test_session: AsyncSession, override_get_session) -> None:
    """Test order execution.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create order
    order = await service.create_order(
        user_id=1,
        broker_connection_id=connection.id,
        order_type="market",
        direction="buy",
        entry_price=2000.0,
        quantity=10.0,
    )
    assert order is not None

    # Execute order
    executed = await service.execute_order(
        order_id=order.id,
        user_id=1,
        executed_price=2000.5,
        executed_quantity=10.0,
        commission=2.0,
        slippage=0.5,
    )

    assert executed is not None
    assert executed.status == OrderStatus.CLOSED
    assert executed.executed_price == 2000.5
    assert executed.commission == 2.0


@pytest.mark.asyncio
async def test_cancel_order(test_session: AsyncSession, override_get_session) -> None:
    """Test order cancellation.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create order
    order = await service.create_order(
        user_id=1,
        broker_connection_id=connection.id,
        order_type="limit",
        direction="buy",
        entry_price=1995.0,
        quantity=10.0,
    )
    assert order is not None

    # Cancel order
    cancelled = await service.cancel_order(order.id, 1)

    assert cancelled is not None
    assert cancelled.status == OrderStatus.CANCELLED


@pytest.mark.asyncio
async def test_open_position(test_session: AsyncSession, override_get_session) -> None:
    """Test opening a position.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create and execute order
    order = await service.create_order(
        user_id=1,
        broker_connection_id=connection.id,
        order_type="market",
        direction="buy",
        entry_price=2000.0,
        quantity=10.0,
    )
    assert order is not None

    await service.execute_order(
        order.id, 1, executed_price=2000.0, executed_quantity=10.0
    )

    # Open position
    position = await service.open_position(
        user_id=1,
        broker_connection_id=connection.id,
        order_id=order.id,
        direction=OrderDirection.BUY,
        entry_price=2000.0,
        quantity=10.0,
        stop_loss=1990.0,
        take_profit=2010.0,
    )

    assert position is not None
    assert position.is_active == True
    assert position.profit_loss == 0.0


@pytest.mark.asyncio
async def test_update_position_price(test_session: AsyncSession, override_get_session) -> None:
    """Test updating position price and P&L.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Open position
    position = await service.open_position(
        user_id=1,
        broker_connection_id=connection.id,
        order_id=1,
        direction=OrderDirection.BUY,
        entry_price=2000.0,
        quantity=10.0,
    )
    assert position is not None

    # Update price (profit scenario)
    updated = await service.update_position_price(position.id, 1, 2010.0)

    assert updated is not None
    assert updated.current_price == 2010.0
    assert updated.profit_loss == 100.0  # (2010-2000) * 10
    assert updated.profit_loss_percent == 0.5


@pytest.mark.asyncio
async def test_update_position_price_sell(test_session: AsyncSession, override_get_session) -> None:
    """Test updating position price for SELL direction.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Open SELL position
    position = await service.open_position(
        user_id=1,
        broker_connection_id=connection.id,
        order_id=1,
        direction=OrderDirection.SELL,
        entry_price=2000.0,
        quantity=10.0,
    )
    assert position is not None

    # Update price (profit for SELL)
    updated = await service.update_position_price(position.id, 1, 1990.0)

    assert updated is not None
    assert updated.profit_loss == 100.0  # (2000-1990) * 10


@pytest.mark.asyncio
async def test_close_position(test_session: AsyncSession, override_get_session) -> None:
    """Test closing a position.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Open position
    position = await service.open_position(
        user_id=1,
        broker_connection_id=connection.id,
        order_id=1,
        direction=OrderDirection.BUY,
        entry_price=2000.0,
        quantity=10.0,
    )
    assert position is not None

    # Close position
    closed = await service.close_position(position.id, 1, close_price=2015.0)

    assert closed is not None
    assert closed.is_active == False
    assert closed.profit_loss == 150.0  # (2015-2000) * 10


@pytest.mark.asyncio
async def test_order_statistics(test_session: AsyncSession, override_get_session) -> None:
    """Test order statistics calculation.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Create and execute order
    order1 = await service.create_order(
        user_id=1,
        broker_connection_id=connection.id,
        order_type="market",
        direction="buy",
        entry_price=2000.0,
        quantity=10.0,
    )
    await service.execute_order(order1.id, 1, 2000.0, 10.0, commission=2.0)

    # Create and cancel order
    order2 = await service.create_order(
        user_id=1,
        broker_connection_id=connection.id,
        order_type="limit",
        direction="sell",
        entry_price=2005.0,
        quantity=5.0,
    )
    await service.cancel_order(order2.id, 1)

    # Get stats
    stats = await service.get_order_statistics(1)

    assert stats["total_orders"] == 2
    assert stats["executed_orders"] == 1
    assert stats["cancelled_orders"] == 1
    assert stats["total_commission"] == 2.0


@pytest.mark.asyncio
async def test_position_statistics(test_session: AsyncSession, override_get_session) -> None:
    """Test position statistics calculation.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = BrokerService(test_session)

    # Create connection
    connection = await service.create_broker_connection(
        user_id=1,
        broker_type=BrokerType.SIMULATED,
        connection_name="Simulated",
        api_key="sim",
        api_secret="sim",
        account_id="sim",
    )
    assert connection is not None

    # Open and close winning position
    pos1 = await service.open_position(
        user_id=1,
        broker_connection_id=connection.id,
        order_id=1,
        direction=OrderDirection.BUY,
        entry_price=2000.0,
        quantity=10.0,
    )
    await service.close_position(pos1.id, 1, 2010.0)

    # Open and close losing position
    pos2 = await service.open_position(
        user_id=1,
        broker_connection_id=connection.id,
        order_id=2,
        direction=OrderDirection.BUY,
        entry_price=2000.0,
        quantity=10.0,
    )
    await service.close_position(pos2.id, 1, 1995.0)

    # Get stats
    stats = await service.get_position_statistics(1)

    assert stats["closed_positions"] == 2
    assert stats["winning_positions"] == 1
    assert stats["losing_positions"] == 1
    assert stats["win_rate"] == 0.5


@pytest.mark.asyncio
async def test_create_connection_via_api(test_session: AsyncSession, override_get_session) -> None:
    """Test creating broker connection via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Register user
        await client.post(
            "/api/v1/auth/register",
            json={"email": "broker_test@example.com", "password": "TestPassword123!"},
        )

        # Login
        login_response = await client.post(
            "/api/v1/auth/login",
            json={"email": "broker_test@example.com", "password": "TestPassword123!"},
        )

        token = login_response.json()["access_token"]

        # Create connection
        response = await client.post(
            "/api/v1/broker/connections",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "broker_type": "oanda",
                "connection_name": "Oanda Live",
                "api_key": "test_key",
                "api_secret": "test_secret",
                "account_id": "acc-123",
                "account_type": "live",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["connection_name"] == "Oanda Live"
