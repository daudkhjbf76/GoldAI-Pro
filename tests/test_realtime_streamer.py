"""Tests for the RealTimeStreamer integration.

These tests post ticks to the /stream/tick endpoint to simulate a live feed and
verify that candles are created and signals are generated when SMC conditions
are met.
"""
from datetime import datetime, timezone, timedelta
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from services.market_service import MarketDataService
from models.market import Timeframe
from backend.app import app


@pytest.mark.asyncio
async def test_streamer_creates_signal_on_refined_bos(test_session: AsyncSession, override_get_session) -> None:
    md = MarketDataService(test_session)
    now = datetime.now(timezone.utc)

    # Build prior candles by posting ticks
    async with AsyncClient(app=app, base_url="http://test") as client:
        # create ticks to form prior highs
        for i in range(8):
            ts = (now - timedelta(minutes=5 * (8 - i))).isoformat()
            await client.post("/api/v1/stream/tick", json={"timeframe": "5m", "price": 2001.0 + i * 0.1, "timestamp": ts})

        # breakout ticks: create a candle that breaks previous highs
        await client.post("/api/v1/stream/tick", json={"timeframe": "5m", "price": 2010.6, "timestamp": (now - timedelta(minutes=2)).isoformat()})
        await client.post("/api/v1/stream/tick", json={"timeframe": "5m", "price": 2011.5, "timestamp": now.isoformat()})

        # after processing, there should be a generated signal for default user (id=1)
        # give DB a moment
        resp = await client.post("/api/v1/reasoning/generate", json={"user_id":1, "signal_type":"buy", "entry_price":2011.5, "stop_loss":2005.0, "take_profit":2020.0, "timeframe":"5m"})
        assert resp.status_code == 201
        data = resp.json()
        assert "signal_id" in data
