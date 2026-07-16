"""Tests for TradingView webhook ingestion endpoint."""
from datetime import datetime, timezone
from httpx import AsyncClient
from backend.app import app


def make_candle_payload():
    return {
        "type": "candle",
        "timeframe": "1m",
        "open": 2000.0,
        "high": 2001.0,
        "low": 1999.0,
        "close": 2000.5,
        "time": datetime.now(timezone.utc).isoformat(),
    }


import pytest


@pytest.mark.asyncio
async def test_tradingview_candle_webhook_override(override_get_session):
    payload = make_candle_payload()
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post("/webhook/tradingview", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data.get("status") == "ok"


@pytest.mark.asyncio
async def test_tradingview_price_webhook_override(override_get_session):
    payload = {"type": "price", "bid": 2000.1, "ask": 2000.5, "time": datetime.now(timezone.utc).isoformat()}
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post("/webhook/tradingview", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data.get("status") == "ok"
