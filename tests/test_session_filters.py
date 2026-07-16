"""Tests for session-filtered detection of market structures."""
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from services.market_service import MarketDataService
from services.market_structure_service import MarketStructureService
from models.market import Timeframe


@pytest.mark.asyncio
async def test_session_filtered_bos_detection(test_session: AsyncSession, override_get_session) -> None:
    """Ensure BOS detection can be restricted to a session."""
    md_service = MarketDataService(test_session)
    ms_service = MarketStructureService(test_session)

    now = datetime(2026, 7, 15, 8, 0, tzinfo=timezone.utc)  # London session

    # Create previous candles with highs ~2000 within LONDON session (approx times)
    london_base_times = [
        datetime(2026, 7, 15, 7, 0, tzinfo=timezone.utc),
        datetime(2026, 7, 15, 7, 10, tzinfo=timezone.utc),
        datetime(2026, 7, 15, 7, 20, tzinfo=timezone.utc),
        datetime(2026, 7, 15, 7, 30, tzinfo=timezone.utc),
        datetime(2026, 7, 15, 7, 40, tzinfo=timezone.utc),
    ]
    for i, t in enumerate(london_base_times):
        await md_service.create_candlestick(
            timeframe=Timeframe.H1,
            open_price=2000.0 + i,
            high_price=2001.0 + i,
            low_price=1999.0 + i,
            close_price=2000.0 + i,
            candle_time=t,
        )

    # Create a breakout candle during LONDON session
    await md_service.create_candlestick(
        timeframe=Timeframe.H1,
        open_price=2015.0,
        high_price=2016.0,
        low_price=2014.0,
        close_price=2015.5,
        candle_time=now,
    )

    # Create ASIA baseline candles so session-filtered detection has context
    asia_base_times = [
        datetime(2026, 7, 15, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 7, 15, 1, 0, tzinfo=timezone.utc),
        datetime(2026, 7, 15, 2, 0, tzinfo=timezone.utc),
    ]
    for i, t in enumerate(asia_base_times):
        await md_service.create_candlestick(
            timeframe=Timeframe.H1,
            open_price=2018.0 + i,
            high_price=2019.0 + i,
            low_price=2017.0 + i,
            close_price=2018.0 + i,
            candle_time=t,
        )

    # Create another breakout-like candle but at ASIA time (23:00 UTC)
    asia_time = datetime(2026, 7, 15, 23, 0, tzinfo=timezone.utc)
    await md_service.create_candlestick(
        timeframe=Timeframe.H1,
        open_price=2022.0,
        high_price=2023.0,
        low_price=2021.0,
        close_price=2022.5,
        candle_time=asia_time,
    )

    # Detect BOS globally (should find one of the breakouts)
    global_event = await ms_service.detect_bos(Timeframe.H1, lookback=10)
    assert global_event is not None

    # Detect BOS restricted to LONDON session (should detect the london breakout)
    london_event = await ms_service.detect_bos(Timeframe.H1, lookback=10, session="LONDON")
    assert london_event is not None

    # Detect BOS restricted to ASIA session (should detect the asia breakout)
    asia_event = await ms_service.detect_bos(Timeframe.H1, lookback=10, session="ASIA")
    assert asia_event is not None

    # Detect BOS restricted to NEW_YORK may or may not exist depending on other data in DB
    # Just ensure the session-filtered API call returns without error.
    ny_event = await ms_service.detect_bos(Timeframe.H1, lookback=10, session="NEW_YORK")
    assert (ny_event is None) or (hasattr(ny_event, 'event_type'))
