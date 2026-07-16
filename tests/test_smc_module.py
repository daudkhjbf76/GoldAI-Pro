"""Unit tests for Phase 3 Module 1 (SMC foundations).

Tests exercise refined BOS/CHOCH detection, order block validation, FVG confirmation,
and liquidity sweep detection via both service and API endpoints.
"""
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from services.market_service import MarketDataService
from services.smc_service import SMCService
from models.market import Timeframe
from backend.app import app


@pytest.mark.asyncio
async def test_refined_bos_and_api(test_session: AsyncSession, override_get_session) -> None:
    md = MarketDataService(test_session)
    svc = SMCService(test_session)
    now = datetime.now(timezone.utc)

    # create prior highs
    for i in range(8):
        await md.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 0.1,
            high_price=2001.0 + i * 0.1,
            low_price=1999.5 + i * 0.1,
            close_price=2000.5 + i * 0.1,
            candle_time=now - timedelta(minutes=5 * (8 - i)),
        )

    # breakout candle exceeding prior high by > min_break_abs=0.5
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.0,
        high_price=2011.0,
        low_price=2009.0,
        close_price=2010.6,
        candle_time=now,
    )

    # follow-through candle
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.6,
        high_price=2012.0,
        low_price=2010.0,
        close_price=2011.5,
        candle_time=now + timedelta(minutes=5),
    )

    event = await svc.refined_bos(Timeframe.M5, lookback=20, min_break_abs=0.5)
    assert event is not None
    assert "REFINED_BOS" in event.event_type

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post("/api/v1/smc/detect/refined_bos", json={"timeframe": "5m", "lookback": 20})
        assert resp.status_code == 201


@pytest.mark.asyncio
async def test_refined_choch_and_api(test_session: AsyncSession, override_get_session) -> None:
    md = MarketDataService(test_session)
    svc = SMCService(test_session)
    now = datetime.now(timezone.utc)

    # pivot
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2000.0,
        high_price=2010.0,
        low_price=1999.0,
        close_price=2009.5,
        candle_time=now - timedelta(minutes=15),
    )
    # middle lower high
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2008.0,
        high_price=2008.0,
        low_price=2006.0,
        close_price=2007.5,
        candle_time=now - timedelta(minutes=10),
    )
    # breaker above pivot
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2011.0,
        high_price=2012.0,
        low_price=2010.0,
        close_price=2011.5,
        candle_time=now - timedelta(minutes=5),
    )
    # confirmation
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2011.5,
        high_price=2013.0,
        low_price=2011.0,
        close_price=2012.5,
        candle_time=now,
    )

    event = await svc.refined_choch(Timeframe.M5, lookback=30, min_confirmation_candles=1)
    assert event is not None
    assert "REFINED_CHOCH" in event.event_type

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post("/api/v1/smc/detect/refined_choch", json={"timeframe": "5m", "lookback": 30})
        assert resp.status_code == 201


@pytest.mark.asyncio
async def test_order_block_validation_and_api(test_session: AsyncSession, override_get_session) -> None:
    md = MarketDataService(test_session)
    svc = SMCService(test_session)
    now = datetime.now(timezone.utc)

    # create candles with a strong bullish candle at index 5 (oldest->newest indexing)
    for i in range(8):
        await md.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=1980.0 + i * 0.1,
            high_price=1980.5 + i * 0.1,
            low_price=1979.5 + i * 0.1,
            close_price=1980.0 + i * 0.1,
            candle_time=now - timedelta(minutes=5 * (8 - i)),
        )

    # strong body candidate near the end
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2000.0,
        high_price=2002.0,
        low_price=1999.5,
        close_price=2001.8,
        candle_time=now,
    )
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2001.8,
        high_price=2003.0,
        low_price=2001.0,
        close_price=2002.5,
        candle_time=now + timedelta(minutes=5),
    )

    ob = await svc.validate_order_block(0, Timeframe.M5, lookback=20)
    assert ob is not None

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post("/api/v1/smc/validate/order_block", json={"timeframe": "5m", "lookback": 0})
        assert resp.status_code == 201


@pytest.mark.asyncio
async def test_confirm_fvg_and_liquidity_sweep(test_session: AsyncSession, override_get_session) -> None:
    md = MarketDataService(test_session)
    svc = SMCService(test_session)
    now = datetime.now(timezone.utc)

    # create FVG by three candles
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2000.0,
        high_price=2002.0,
        low_price=1999.5,
        close_price=2001.5,
        candle_time=now - timedelta(minutes=10),
    )
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2001.5,
        high_price=2001.6,
        low_price=2000.6,
        close_price=2001.0,
        candle_time=now - timedelta(minutes=5),
    )
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2001.0,
        high_price=2003.0,
        low_price=2001.8,
        close_price=2002.5,
        candle_time=now,
    )

    # create a reaction into gap
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2001.9,
        high_price=2002.2,
        low_price=2001.4,
        close_price=2001.6,
        candle_time=now + timedelta(minutes=5),
    )

    # run FVG detection to create records
    from services.market_structure_service import MarketStructureService
    ms = MarketStructureService(test_session)
    fvgs = await ms.detect_fvg(Timeframe.M5, lookback=20)
    assert isinstance(fvgs, list)

    # confirm most recent FVG via API (index 0)
    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post("/api/v1/smc/confirm/fvg", json={"timeframe": "5m", "lookback": 0})
        assert resp.status_code == 200
        assert "confirmed" in resp.json()

    # test liquidity sweep: create a wick beyond previous highs
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.0,
        high_price=2015.0,
        low_price=2009.5,
        close_price=2011.0,
        candle_time=now + timedelta(minutes=10),
    )

    sweeps = await svc.detect_liquidity_sweep(Timeframe.M5, lookback=30)
    assert isinstance(sweeps, list)

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post("/api/v1/smc/detect/liquidity_sweep", json={"timeframe": "5m", "lookback": 30})
        assert resp.status_code in (201, 404)
