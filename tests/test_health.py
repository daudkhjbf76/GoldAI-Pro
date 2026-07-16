import pytest
from httpx import AsyncClient

from backend.app import app


@pytest.mark.asyncio
async def test_health_check_returns_ok() -> None:
    """Verify that the health endpoint returns the expected status."""
    async with AsyncClient(app=app, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "GoldAI backend"}
