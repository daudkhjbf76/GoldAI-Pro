"""Tests for market data integration and candlestick management.

Tests price recording, candlestick creation/retrieval, and market event tracking.
"""

from datetime import datetime, timezone, timedelta
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app import app
from models.market import Timeframe, PriceSource
from services.market_service import MarketDataService


@pytest.mark.asyncio
async def test_record_price(test_session: AsyncSession, override_get_session) -> None:
    """Test recording a market price.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    price = await service.record_price(
        bid=2000.0,
        ask=2001.0,
        bid_volume=10.0,
        ask_volume=15.0,
        source=PriceSource.LIVE,
    )

    assert price is not None
    assert price.bid == 2000.0
    assert price.ask == 2001.0
    assert price.mid == 2000.5


@pytest.mark.asyncio
async def test_get_latest_price(test_session: AsyncSession, override_get_session) -> None:
    """Test retrieving latest price.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    # Record first price
    price1 = await service.record_price(bid=2000.0, ask=2001.0)
    assert price1 is not None

    # Record second price (newer)
    price2 = await service.record_price(bid=2005.0, ask=2006.0)
    assert price2 is not None

    # Get latest
    latest = await service.get_latest_price()

    assert latest is not None
    assert latest.bid == 2005.0


@pytest.mark.asyncio
async def test_create_candlestick(test_session: AsyncSession, override_get_session) -> None:
    """Test creating a candlestick.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    candle_time = datetime.now(timezone.utc)

    candlestick = await service.create_candlestick(
        timeframe=Timeframe.H1,
        open_price=2000.0,
        high_price=2010.0,
        low_price=1995.0,
        close_price=2005.0,
        candle_time=candle_time,
        volume=1000.0,
    )

    assert candlestick is not None
    assert candlestick.timeframe == Timeframe.H1
    assert candlestick.pip_range == 15.0  # 2010 - 1995
    assert candlestick.body_size == 5.0  # |2005 - 2000|


@pytest.mark.asyncio
async def test_get_candlesticks(test_session: AsyncSession, override_get_session) -> None:
    """Test retrieving candlesticks for a timeframe.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    now = datetime.now(timezone.utc)

    # Create multiple candlesticks
    for i in range(3):
        await service.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i,
            high_price=2010.0 + i,
            low_price=1995.0 + i,
            close_price=2005.0 + i,
            candle_time=now - timedelta(minutes=5 * (3 - i)),
        )

    # Retrieve candlesticks
    candlesticks = await service.get_candlesticks(Timeframe.M5, limit=10)

    assert len(candlesticks) == 3


@pytest.mark.asyncio
async def test_get_latest_candlestick(test_session: AsyncSession, override_get_session) -> None:
    """Test getting latest candlestick.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    now = datetime.now(timezone.utc)

    # Create candlesticks
    candle1 = await service.create_candlestick(
        timeframe=Timeframe.D1,
        open_price=2000.0,
        high_price=2010.0,
        low_price=1995.0,
        close_price=2005.0,
        candle_time=now - timedelta(days=1),
    )

    candle2 = await service.create_candlestick(
        timeframe=Timeframe.D1,
        open_price=2005.0,
        high_price=2015.0,
        low_price=2000.0,
        close_price=2010.0,
        candle_time=now,
    )

    # Get latest
    latest = await service.get_latest_candlestick(Timeframe.D1)

    assert latest is not None
    assert latest.close_price == 2010.0


@pytest.mark.asyncio
async def test_get_candlesticks_since(test_session: AsyncSession, override_get_session) -> None:
    """Test retrieving candlesticks since a specific time.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    now = datetime.now(timezone.utc)

    # Create candlesticks at different times
    for i in range(5):
        await service.create_candlestick(
            timeframe=Timeframe.H1,
            open_price=2000.0,
            high_price=2010.0,
            low_price=1995.0,
            close_price=2005.0,
            candle_time=now - timedelta(hours=5 - i),
        )

    # Get candlesticks since 2 hours ago
    since = now - timedelta(hours=2)
    candlesticks = await service.get_candlesticks_since(Timeframe.H1, since)

    # Should get candles from 2 hours ago to now (approximately 2-3 candles)
    assert len(candlesticks) >= 2


@pytest.mark.asyncio
async def test_record_market_update(test_session: AsyncSession, override_get_session) -> None:
    """Test recording a market update/event.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    update = await service.record_market_update(
        event_type="gap_open",
        description="Gap opened above previous close",
        price_at_event=2010.0,
        reference_price=2000.0,
        severity=7,
    )

    assert update is not None
    assert update.event_type == "gap_open"
    assert update.price_change == 10.0
    assert update.price_change_percent == 0.5  # 10/2000 * 100


@pytest.mark.asyncio
async def test_get_market_updates(test_session: AsyncSession, override_get_session) -> None:
    """Test retrieving market updates.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    # Record updates
    await service.record_market_update(
        event_type="gap_open",
        description="Gap up",
        price_at_event=2010.0,
        reference_price=2000.0,
    )

    await service.record_market_update(
        event_type="spike_high",
        description="Spike high",
        price_at_event=2020.0,
        reference_price=2010.0,
    )

    # Get all updates
    updates = await service.get_market_updates(limit=10)
    assert len(updates) == 2

    # Get filtered updates
    gap_updates = await service.get_market_updates(event_type="gap_open")
    assert len(gap_updates) == 1


@pytest.mark.asyncio
async def test_price_statistics(test_session: AsyncSession, override_get_session) -> None:
    """Test price statistics calculation.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    service = MarketDataService(test_session)

    now = datetime.now(timezone.utc)

    # Create candlesticks with varying prices
    prices = [
        (2000.0, 2010.0, 1990.0, 2005.0),
        (2005.0, 2015.0, 2000.0, 2010.0),
        (2010.0, 2020.0, 2005.0, 2015.0),
    ]

    for i, (o, h, l, c) in enumerate(prices):
        await service.create_candlestick(
            timeframe=Timeframe.H4,
            open_price=o,
            high_price=h,
            low_price=l,
            close_price=c,
            candle_time=now - timedelta(hours=4 * (3 - i)),
        )

    # Get statistics
    stats = await service.get_price_statistics(Timeframe.H4)

    assert stats["total_candles"] == 3
    assert stats["highest_price"] == 2020.0
    assert stats["lowest_price"] == 1990.0


@pytest.mark.asyncio
async def test_record_price_via_api(test_session: AsyncSession, override_get_session) -> None:
    """Test recording price via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/market/prices",
            json={
                "bid": 2000.0,
                "ask": 2001.0,
                "bid_volume": 10.0,
                "ask_volume": 15.0,
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["bid"] == 2000.0
        assert data["ask"] == 2001.0


@pytest.mark.asyncio
async def test_get_latest_price_via_api(test_session: AsyncSession, override_get_session) -> None:
    """Test getting latest price via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Record a price
        await client.post(
            "/api/v1/market/prices",
            json={"bid": 2000.0, "ask": 2001.0},
        )

        # Get latest
        response = await client.get("/api/v1/market/prices/latest")

        assert response.status_code == 200
        data = response.json()
        assert data["bid"] == 2000.0


@pytest.mark.asyncio
async def test_create_candlestick_via_api(test_session: AsyncSession, override_get_session) -> None:
    """Test creating candlestick via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        now = datetime.now(timezone.utc).isoformat()

        response = await client.post(
            "/api/v1/market/candlesticks",
            json={
                "timeframe": "1h",
                "open_price": 2000.0,
                "high_price": 2010.0,
                "low_price": 1995.0,
                "close_price": 2005.0,
                "candle_time": now,
                "volume": 1000.0,
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["timeframe"] == "1h"
        assert data["close_price"] == 2005.0


@pytest.mark.asyncio
async def test_list_candlesticks_via_api(test_session: AsyncSession, override_get_session) -> None:
    """Test listing candlesticks via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        now = datetime.now(timezone.utc).isoformat()

        # Create candlesticks
        for i in range(2):
            await client.post(
                "/api/v1/market/candlesticks",
                json={
                    "timeframe": "5m",
                    "open_price": 2000.0 + i,
                    "high_price": 2010.0 + i,
                    "low_price": 1995.0 + i,
                    "close_price": 2005.0 + i,
                    "candle_time": now,
                },
            )

        # List candlesticks
        response = await client.get("/api/v1/market/candlesticks/5m")

        assert response.status_code == 200
        data = response.json()
        assert len(data["candlesticks"]) == 2


@pytest.mark.asyncio
async def test_market_stats_via_api(test_session: AsyncSession, override_get_session) -> None:
    """Test getting market stats via HTTP API.

    Args:
        test_session: Test database session.
        override_get_session: Fixture to override FastAPI dependency.
    """
    async with AsyncClient(app=app, base_url="http://test") as client:
        now = datetime.now(timezone.utc).isoformat()

        # Create candlesticks
        for i in range(3):
            await client.post(
                "/api/v1/market/candlesticks",
                json={
                    "timeframe": "1d",
                    "open_price": 2000.0 + i * 5,
                    "high_price": 2010.0 + i * 5,
                    "low_price": 1990.0 + i * 5,
                    "close_price": 2005.0 + i * 5,
                    "candle_time": now,
                },
            )

        # Get stats
        response = await client.get("/api/v1/market/stats/1d")

        assert response.status_code == 200
        data = response.json()
        assert data["total_candles"] == 3
        assert data["highest_price"] > 0
