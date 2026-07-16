"""Tests for CandlestickAggregator service."""
from datetime import datetime, timezone, timedelta
import pytest
from services.candlestick_aggregator import CandlestickAggregator
from models.market import Timeframe


@pytest.mark.asyncio
async def test_aggregator_creates_candlestick(test_session, override_get_session):
    agg = CandlestickAggregator(test_session)
    now = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)

    # Add 3 ticks within the same 1-minute bucket
    await agg.add_tick(Timeframe.M1, 2000.0, now)
    await agg.add_tick(Timeframe.M1, 2000.5, now + timedelta(seconds=10))
    await agg.add_tick(Timeframe.M1, 1999.5, now + timedelta(seconds=30))

    ids = await agg.flush_all()
    assert isinstance(ids, list)
    assert len(ids) == 1

    # create another bucket (next minute)
    await agg.add_tick(Timeframe.M1, 2001.0, now + timedelta(minutes=1))
    ids2 = await agg.flush_all()
    assert len(ids2) == 1
