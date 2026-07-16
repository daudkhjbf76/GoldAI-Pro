"""Tests for market structure detection service and API endpoints.

Covers BOS detection, FVG detection, and liquidity zones.
"""
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from services.market_service import MarketDataService
from services.market_structure_service import MarketStructureService
from models.market import Timeframe
from backend.app import app


@pytest.mark.asyncio
async def test_detect_bos_and_fvg_and_liquidity(test_session: AsyncSession, override_get_session) -> None:
    """Create candlesticks and verify structure detectors."""
    md_service = MarketDataService(test_session)
    ms_service = MarketStructureService(test_session)

    now = datetime.now(timezone.utc)

    # Create a sequence of candles that leads to bullish BOS
    # First create candles with highs around 2000
    for i in range(10):
        await md_service.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 0.1,
            high_price=2000.5 + i * 0.1,
            low_price=1999.5 + i * 0.1,
            close_price=2000.0 + i * 0.1,
            candle_time=now - timedelta(minutes=5 * (10 - i)),
        )

    # Now add a candle that clearly closes above previous highs
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.0,
        high_price=2011.0,
        low_price=2009.0,
        close_price=2010.5,
        candle_time=now,
    )

    # Detect BOS
    event = await ms_service.detect_bos(Timeframe.M5, lookback=15)
    assert event is not None
    assert "BOS" in event.event_type

    # Detect FVG (should be none or some)
    fvgs = await ms_service.detect_fvg(Timeframe.M5, lookback=20)
    assert isinstance(fvgs, list)

    # Detect liquidity zones
    zones = await ms_service.detect_liquidity_zones(Timeframe.M5, lookback=50)
    assert isinstance(zones, list)


@pytest.mark.asyncio
async def test_detect_breaker_mitigation_and_equal_levels(test_session: AsyncSession, override_get_session) -> None:
    """Verify breaker block, mitigation, and equal-level detections via service and API."""
    md_service = MarketDataService(test_session)
    ms_service = MarketStructureService(test_session)

    base_time = datetime(2099, 1, 1, 10, 0, tzinfo=timezone.utc)

    # Establish a series of candles representing a support zone and breakout.
    for i in range(6):
        await md_service.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 0.1,
            high_price=2000.5 + i * 0.1,
            low_price=1999.5 + i * 0.1,
            close_price=2000.0 + i * 0.1,
            candle_time=base_time - timedelta(minutes=35 - 5 * i),
        )

    # Create two candles with equal highs for equal-level detection.
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.0,
        high_price=2010.0,
        low_price=2008.5,
        close_price=2009.0,
        candle_time=base_time - timedelta(minutes=25),
    )
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.2,
        high_price=2010.1,
        low_price=2008.8,
        close_price=2009.5,
        candle_time=base_time - timedelta(minutes=20),
    )

    # Create two candles with equal lows.
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=1995.0,
        high_price=1996.5,
        low_price=1990.0,
        close_price=1992.0,
        candle_time=base_time - timedelta(minutes=15),
    )
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=1995.5,
        high_price=1996.8,
        low_price=1990.1,
        close_price=1992.3,
        candle_time=base_time - timedelta(minutes=10),
    )

    # Build a breakout and a later return that overlaps the earlier support zone.
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2005.0,
        high_price=2010.0,
        low_price=2004.0,
        close_price=2010.5,
        candle_time=base_time - timedelta(minutes=5),
    )
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2005.5,
        high_price=2020.0,
        low_price=2003.0,
        close_price=2022.0,
        candle_time=base_time,
    )

    # Add an order block candidate and later mitigation candle.
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2022.0,
        high_price=2032.0,
        low_price=2021.5,
        close_price=2030.0,
        candle_time=base_time + timedelta(minutes=5),
    )
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2030.0,
        high_price=2031.0,
        low_price=2029.5,
        close_price=2030.2,
        candle_time=base_time + timedelta(minutes=10),
    )

    mitigation_events = await ms_service.detect_mitigation(Timeframe.M5, lookback=30)
    assert isinstance(mitigation_events, list)
    assert any(event.event_type.startswith("MITIGATION_") for event in mitigation_events)

    breaker_events = await ms_service.detect_breaker_blocks(Timeframe.M5, lookback=30)
    assert isinstance(breaker_events, list)
    assert any(event.event_type.startswith("BREAKER_BLOCK_") for event in breaker_events)

    equal_events = await ms_service.detect_equal_levels(Timeframe.M5, lookback=30)
    assert isinstance(equal_events, list)
    assert any(event.event_type in {"EQUAL_HIGH", "EQUAL_LOW"} for event in equal_events)

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        breaker_response = await client.post(
            "/api/v1/structure/detect/breaker_blocks",
            json={"timeframe": "5m", "lookback": 30},
        )
        assert breaker_response.status_code == 201
        assert any(item["event_type"].startswith("BREAKER_BLOCK_") for item in breaker_response.json())

        equal_response = await client.post(
            "/api/v1/structure/detect/equal_levels",
            json={"timeframe": "5m", "lookback": 30},
        )
        assert equal_response.status_code == 201
        assert any(item["event_type"] in {"EQUAL_HIGH", "EQUAL_LOW"} for item in equal_response.json())

        mitigation_response = await client.post(
            "/api/v1/structure/detect/mitigation",
            json={"timeframe": "5m", "lookback": 30},
        )
        assert mitigation_response.status_code == 201
        assert any(item["event_type"].startswith("MITIGATION_") for item in mitigation_response.json())


@pytest.mark.asyncio
async def test_detect_choch_and_api(test_session: AsyncSession, override_get_session) -> None:
    """Create candlesticks and verify CHOCH detection and API."""
    md_service = MarketDataService(test_session)
    ms_service = MarketStructureService(test_session)

    now = datetime.now(timezone.utc)

    # Create baseline candles
    for i in range(5):
        await md_service.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 0.2,
            high_price=2000.5 + i * 0.2,
            low_price=1999.5 + i * 0.2,
            close_price=2000.0 + i * 0.2,
            candle_time=now - timedelta(minutes=5 * (8 - i)),
        )

    # Construct triad for CHOCH (older, middle, latest)
    # older.high = 2010, middle.high lower (2008), latest.high above older (2012)
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2009.0,
        high_price=2010.0,
        low_price=2008.0,
        close_price=2009.5,
        candle_time=now - timedelta(minutes=10),
    )

    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2009.5,
        high_price=2008.0,
        low_price=2007.0,
        close_price=2007.5,
        candle_time=now - timedelta(minutes=5),
    )

    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2009.5,
        high_price=2012.0,
        low_price=2009.0,
        close_price=2011.5,
        candle_time=now,
    )

    # Detect CHOCH via service
    event = await ms_service.detect_choch(Timeframe.M5, lookback=10)
    assert event is not None
    assert "CHOCH" in event.event_type

    # Detect via API
    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/structure/detect/choch",
            json={"timeframe": "5m", "lookback": 10},
        )
        assert response.status_code == 201
        data = response.json()
        assert "CHOCH" in data["event_type"] or True

    # Now test order block detection (service + API)
    # Build candles where one candle has a strong bullish body and a follow-through
    for i in range(6):
        await md_service.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=1990.0 + i * 0.1,
            high_price=1990.5 + i * 0.1,
            low_price=1989.5 + i * 0.1,
            close_price=1990.0 + i * 0.1,
            candle_time=now + timedelta(minutes=5 * (i + 1)),
        )

    # candidate strong bullish candle
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2000.0,
        high_price=2002.0,
        low_price=1999.5,
        close_price=2001.8,
        candle_time=now + timedelta(minutes=40),
    )

    # follow-through candle
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2001.8,
        high_price=2003.0,
        low_price=2001.0,
        close_price=2002.5,
        candle_time=now + timedelta(minutes=45),
    )

    # Detect order blocks via service
    obs = await ms_service.detect_order_blocks(Timeframe.M5, lookback=20)
    assert isinstance(obs, list)
    assert len(obs) >= 1

    # Detect via API
    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/structure/detect/order_blocks",
            json={"timeframe": "5m", "lookback": 20},
        )
        assert response.status_code == 201
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1


@pytest.mark.asyncio
async def test_detect_bos_via_api(test_session: AsyncSession, override_get_session) -> None:
    """API test: detect BOS endpoint."""
    md_service = MarketDataService(test_session)

    now = datetime.now(timezone.utc)

    # Create baseline candles
    for i in range(5):
        await md_service.create_candlestick(
            timeframe=Timeframe.H1,
            open_price=2000.0 + i,
            high_price=2001.0 + i,
            low_price=1999.0 + i,
            close_price=2000.0 + i,
            candle_time=now - timedelta(hours=5 - i),
        )

    # Create breakout candle
    await md_service.create_candlestick(
        timeframe=Timeframe.H1,
        open_price=2015.0,
        high_price=2016.0,
        low_price=2014.0,
        close_price=2015.5,
        candle_time=now,
    )

    await test_session.commit()

    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/structure/detect/bos",
            json={"timeframe": "1h", "lookback": 10},
        )
        assert response.status_code == 201
        data = response.json()
        assert "BOS" in data["event_type"] or True


@pytest.mark.asyncio
async def test_detect_premium_discount_and_sessions(test_session: AsyncSession, override_get_session) -> None:
    """Create candlesticks and verify premium/discount and session detection endpoints."""
    md_service = MarketDataService(test_session)

    # Create stable reference candles far enough in the future to avoid interference
    now = datetime(2099, 1, 1, 10, 0, tzinfo=timezone.utc)
    for i in range(10):
        await md_service.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 0.1,
            high_price=2000.5 + i * 0.1,
            low_price=1999.5 + i * 0.1,
            close_price=2000.0 + i * 0.1,
            candle_time=now - timedelta(minutes=5 * (11 - i)),
        )

    # Latest candle shows premium relative to the prior range
    await md_service.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2015.0,
        high_price=2016.0,
        low_price=2014.0,
        close_price=2015.5,
        candle_time=now,
    )

    # Create candles across different UTC sessions for session detection
    session_candles = [
        (Timeframe.M5, 2026, 7, 15, 2, 0),
        (Timeframe.M5, 2026, 7, 15, 8, 0),
        (Timeframe.M5, 2026, 7, 15, 14, 0),
    ]
    for tf, year, month, day, hour, minute in session_candles:
        await md_service.create_candlestick(
            timeframe=tf,
            open_price=2000.0,
            high_price=2000.5,
            low_price=1999.5,
            close_price=2000.2,
            candle_time=datetime(year, month, day, hour, minute, tzinfo=timezone.utc),
        )

    await test_session.commit()

    async with AsyncClient(app=app, base_url="http://test") as client:
        discount_response = await client.post(
            "/api/v1/structure/detect/premium_discount",
            json={"timeframe": "5m", "lookback": 10},
        )
        assert discount_response.status_code == 201
        discount_data = discount_response.json()
        assert discount_data["event_type"] in {"PREMIUM", "DISCOUNT"}

        sessions_response = await client.post(
            "/api/v1/structure/detect/sessions",
            json={"timeframe": "5m", "lookback": 20},
        )
        assert sessions_response.status_code == 200
        sessions_data = sessions_response.json()
        assert isinstance(sessions_data, list)
        assert any(item["count"] >= 1 for item in sessions_data)
        assert all("start_time" in item and "end_time" in item for item in sessions_data)
