"""Tests for the reasoning engine generating and validating signals."""
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from services.market_service import MarketDataService
from services.reasoning_service import ReasoningService
from models.market import Timeframe
from models.signal import SignalType
from backend.app import app


@pytest.mark.asyncio
async def test_generate_signal_with_refined_bos(test_session: AsyncSession, override_get_session) -> None:
    from models.market import Candlestick
    from models.market_structure import MarketStructureEvent
    from sqlalchemy import delete

    # Ensure the test starts with a clean market structure state.
    await test_session.execute(delete(Candlestick))
    await test_session.execute(delete(MarketStructureEvent))

    md = MarketDataService(test_session)
    svc = ReasoningService(test_session)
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

    # create refined BOS candles
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.0,
        high_price=2011.0,
        low_price=2009.0,
        close_price=2010.6,
        candle_time=now - timedelta(minutes=2),
    )
    await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2010.6,
        high_price=2012.0,
        low_price=2010.0,
        close_price=2011.5,
        candle_time=now,
    )

    # detect refined BOS using SMC service to create events
    from services.smc_service import SMCService
    smc = SMCService(test_session)
    event = await smc.refined_bos(Timeframe.M5, lookback=20, min_break_abs=0.5)
    assert event is not None

    # generate signal via reasoning service
    result = await svc.generate_and_validate_signal(
        user_id=1,
        signal_type="buy",
        entry_price=2011.0,
        stop_loss=2005.0,
        take_profit=2020.0,
        timeframe="5m",
    )
    assert "signal_id" in result
    assert result["confidence"] > 50

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/reasoning/generate",
            json={"user_id": 1, "signal_type": "buy", "entry_price":2011.0, "stop_loss":2005.0, "take_profit":2020.0, "timeframe":"5m"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "signal_id" in data


@pytest.mark.asyncio
async def test_generate_signal_detects_structure_automatically(test_session: AsyncSession, override_get_session) -> None:
    """Test that the reasoning engine runs market structure detection before analysis."""
    from datetime import datetime, timezone, timedelta
    from services.market_service import MarketDataService
    from models.market import Timeframe, Candlestick
    from models.market_structure import MarketStructureEvent
    from sqlalchemy import delete

    # Clean up any pre-existing candlestick and structure events to isolate this test.
    await test_session.execute(delete(Candlestick))
    await test_session.execute(delete(MarketStructureEvent))
    md = MarketDataService(test_session)
    svc = ReasoningService(test_session)
    base_time = datetime(3000, 1, 1, 10, 0, tzinfo=timezone.utc)

    # Populate candles that should form a refined BOS and a clearly bullish trend.
    for i in range(10):
        await md.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 1.0,
            high_price=2001.0 + i * 1.0,
            low_price=1999.0 + i * 1.0,
            close_price=2000.8 + i * 1.0,
            candle_time=base_time + timedelta(minutes=5 * i),
        )

    analysis = await svc.explainable_signal(
        user_id=9999,
        signal_type="buy",
        entry_price=2030.0,
        stop_loss=2025.0,
        take_profit=2045.0,
        timeframe="5m",
    )

    assert analysis["structure_flags"]
    assert analysis["can_proceed"] is True
    assert "no_structure_flags_detected" not in analysis["reasons"]


@pytest.mark.asyncio
async def test_generate_signal_rejects_without_structure(test_session: AsyncSession, override_get_session) -> None:
    """Test that reasoning rejects signals without verified market structure."""
    from models.market import Candlestick
    from models.market_structure import MarketStructureEvent
    from sqlalchemy import delete

    # Clean up prior market candles and structure events so the test is isolated.
    await test_session.execute(delete(Candlestick))
    await test_session.execute(delete(MarketStructureEvent))

    md = MarketDataService(test_session)
    svc = ReasoningService(test_session)
    base_time = datetime(2025, 1, 1, 10, 0, tzinfo=timezone.utc)

    for i in range(8):
        await md.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + (i % 2) * 0.05,
            high_price=2000.5 + (i % 2) * 0.05,
            low_price=1999.5 + (i % 2) * 0.05,
            close_price=2000.2 + (i % 2) * 0.05,
            candle_time=base_time + timedelta(minutes=5 * i),
        )

    result = await svc.generate_and_validate_signal(
        user_id=1,
        signal_type=SignalType.BUY,
        entry_price=2040.0,
        stop_loss=2030.0,
        take_profit=2055.0,
        timeframe="5m",
    )

    assert result["can_proceed"] is False
    assert result["signal_id"] is None
    assert "analysis" in result
    assert isinstance(result["analysis"]["reasons"], list)
