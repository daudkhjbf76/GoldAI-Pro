"""Routes to accept real-time ticks and control the streamer (test-friendly)."""
from datetime import datetime
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.realtime_streamer import RealTimeStreamer
from models.market import Timeframe
from pydantic import BaseModel, ConfigDict

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/stream", tags=["stream"])


class TickRequest(BaseModel):
    timeframe: str
    price: float
    timestamp: Optional[str] = None  # ISO timestamp; if omitted uses now

    model_config = ConfigDict(from_attributes=True)


@router.post("/tick", status_code=status.HTTP_200_OK)
async def post_tick(request: TickRequest, session: AsyncSession = Depends(get_session)) -> dict:
    """Post a single tick to the streamer. Returns created signal id if any."""
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    if request.timestamp:
        try:
            ts = datetime.fromisoformat(request.timestamp)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid timestamp format; use ISO format")
    else:
        ts = datetime.now()

    streamer = RealTimeStreamer(session)
    try:
        signal_id = await streamer.process_tick(tf, request.price, ts)
    except Exception as exc:
        logger.exception("Error processing tick: %s", exc)
        raise HTTPException(status_code=500, detail="Processing error")

    return {"signal_id": signal_id}
