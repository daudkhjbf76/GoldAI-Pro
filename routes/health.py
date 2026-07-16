from fastapi import APIRouter

router = APIRouter(prefix="/api/v1")


@router.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    """Return a simple health check response for the API."""
    return {"status": "ok", "service": "GoldAI backend"}
