import pytest
from httpx import AsyncClient
from backend.app import create_app

app = create_app()


@pytest.mark.asyncio
async def test_reasoning_explain_risk_and_examples():
    """Test explainable reasoning output: example contradiction and risk gating."""
    from database.connection import engine
    from models.base import Base

    # ensure tables exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncClient(app=app, base_url="http://test") as ac:
        # create a contradictory example (FAKE_BOS)
        payload = {"timeframe": "5m", "label": "FAKE_BOS", "notes": "contradict"}
        r = await ac.post("/api/v1/trainer/examples", json=payload)
        assert r.status_code == 201

        # call explain with high risk (risk percent > 2%)
        req = {
            "user_id": 1,
            "signal_type": "BUY",
            "entry_price": 2000.0,
            "stop_loss": 1900.0,  # 5% risk
            "take_profit": 2100.0,
            "timeframe": "5m",
        }
        r = await ac.post("/api/v1/reasoning/explain", json=req)
        assert r.status_code == 200
        data = r.json()
        assert "confidence" in data
        assert data["examples_summary"]["total"] >= 1
        assert any("risk_too_high" in reason for reason in data.get("reasons", []))
        assert data["can_proceed"] is False


@pytest.mark.asyncio
async def test_reasoning_explain_includes_trend_and_session(test_session, override_get_session):
    """Test that explainable reasoning includes trend and session analysis."""
    from datetime import datetime, timezone, timedelta
    from models.market import Timeframe
    from services.market_service import MarketDataService

    md = MarketDataService(test_session)
    base_time = datetime(2025, 1, 1, 10, 0, tzinfo=timezone.utc)

    for i in range(8):
        await md.create_candlestick(
            timeframe=Timeframe.M5,
            open_price=2000.0 + i * 0.5,
            high_price=2001.0 + i * 0.5,
            low_price=1999.0 + i * 0.5,
            close_price=2000.2 + i * 0.5,
            candle_time=base_time + timedelta(minutes=5 * i),
        )

    async with AsyncClient(app=app, base_url="http://test") as ac:
        req = {
            "user_id": 1,
            "signal_type": "BUY",
            "entry_price": 2040.0,
            "stop_loss": 2030.0,
            "take_profit": 2055.0,
            "timeframe": "5m",
        }
        r = await ac.post("/api/v1/reasoning/explain", json=req)
        assert r.status_code == 200
        data = r.json()
        assert "trend" in data
        assert data["trend"]["direction"] in {"bullish", "neutral", "bearish", "unknown"}
        assert "session" in data
        assert "current_session" in data["session"]
        assert "reasoning" in data
