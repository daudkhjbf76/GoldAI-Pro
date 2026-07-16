"""Tests for the SMC Trainer (user labeling) APIs and service."""
from datetime import datetime, timezone, timedelta
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from services.market_service import MarketDataService
from services.smc_trainer import SMCTrainerService
from models.market import Timeframe
from backend.app import app


@pytest.mark.asyncio
async def test_save_and_list_example_and_api(test_session: AsyncSession, override_get_session) -> None:
    md = MarketDataService(test_session)
    svc = SMCTrainerService(test_session)
    now = datetime.now(timezone.utc)

    # create a candlestick to reference
    candle = await md.create_candlestick(
        timeframe=Timeframe.M5,
        open_price=2000.0,
        high_price=2002.0,
        low_price=1999.5,
        close_price=2001.0,
        candle_time=now,
    )

    ex = await svc.save_example(Timeframe.M5, label="BOS", candlestick_id=candle.id, user_id=1, notes="test")
    assert ex is not None

    exs = await svc.list_examples(Timeframe.M5, limit=10)
    assert isinstance(exs, list)
    assert any(e.label == "BOS" for e in exs)

    await test_session.commit()
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/trainer/examples",
            json={"timeframe": "5m", "label": "BOS", "candlestick_id": candle.id, "user_id": 1, "notes": "api"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["label"] == "BOS"

        resp2 = await client.get("/api/v1/trainer/examples?timeframe=5m")
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert isinstance(data2, list)

        # delete created example
        ex_id = data["id"]
        dresp = await client.delete(f"/api/v1/trainer/examples/{ex_id}")
        assert dresp.status_code == 200
        assert dresp.json()["deleted"] == ex_id


@pytest.mark.asyncio
async def test_get_update_and_search_example_api(test_session: AsyncSession, override_get_session) -> None:
    svc = SMCTrainerService(test_session)
    example = await svc.save_example(
        Timeframe.M5,
        label="LIQUIDITY",
        user_id=2,
        notes="sweep detected",
    )
    await test_session.commit()

    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.get(f"/api/v1/trainer/examples/{example.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["label"] == "LIQUIDITY"
        assert data["notes"] == "sweep detected"

        update_payload = {"label": "VALID_ENTRY", "notes": "entry confirmed", "tags": "entry,high-confidence"}
        update_resp = await client.patch(f"/api/v1/trainer/examples/{example.id}", json=update_payload)
        assert update_resp.status_code == 200
        updated = update_resp.json()
        assert updated["label"] == "VALID_ENTRY"
        assert "high-confidence" in (updated.get("tags") or "")

        search_resp = await client.get("/api/v1/trainer/examples/search", params={"label": "VALID_ENTRY", "timeframe": "5m"})
        assert search_resp.status_code == 200
        results = search_resp.json()
        assert isinstance(results, list)
        assert any(r["id"] == example.id for r in results)


@pytest.mark.asyncio
async def test_promote_example_to_persistent_rule(test_session: AsyncSession, override_get_session) -> None:
    svc = SMCTrainerService(test_session)
    example = await svc.save_example(
        Timeframe.M5,
        label="VALID_ENTRY",
        user_id=3,
        notes="promote this to a rule",
    )
    await test_session.commit()

    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.post(f"/api/v1/trainer/examples/{example.id}/promote", params={"target_user_id": 3})
        assert resp.status_code == 201
        rule = resp.json()
        assert rule["name"] == "Valid Entry"
        assert rule["user_id"] == 3
        assert rule["rule_type"] == "entry"
