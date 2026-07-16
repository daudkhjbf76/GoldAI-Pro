import pytest
import asyncio
from httpx import AsyncClient
from backend.app import create_app


app = create_app()


@pytest.mark.asyncio
async def test_trainer_tag_version_export(tmp_path, anyio_backend="asyncio"):
    """Integration-like test: save example, tag, create version, export json/csv."""
    from database.connection import engine
    from models.base import Base

    # ensure tables exist in the test DB
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncClient(app=app, base_url="http://test") as ac:
        # create an example
        payload = {"timeframe": "5m", "label": "BOS", "notes": "initial"}
        r = await ac.post("/api/v1/trainer/examples", json=payload)
        assert r.status_code == 201
        ex = r.json()
        ex_id = ex["id"] if isinstance(ex, list) else ex["id"]

        # add a tag
        r = await ac.post(f"/api/v1/trainer/examples/{ex_id}/tags", json={"tag": "important"})
        assert r.status_code == 200
        ex2 = r.json()
        assert "important" in (ex2.get("tags") or "")

        # create a new version
        r = await ac.post(f"/api/v1/trainer/examples/{ex_id}/versions", json={"notes": "adjust label"})
        assert r.status_code == 201
        ver = r.json()
        assert ver["version"] == 2

        # export json
        r = await ac.get("/api/v1/trainer/examples/export", params={"fmt": "json"})
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        # ensure there is at least one example with tag
        assert any("important" in (e.get("tags") or "") for e in data)

        # export csv
        r = await ac.get("/api/v1/trainer/examples/export", params={"fmt": "csv"})
        assert r.status_code == 200
        txt = r.text
        assert "id," in txt
        assert "important" in txt
