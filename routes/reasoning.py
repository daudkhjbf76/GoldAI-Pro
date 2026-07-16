"""API routes for the Reasoning Engine that produces and validates signals."""
from typing import Dict
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.reasoning_service import ReasoningService
from models.signal import SignalType
from pydantic import BaseModel, ConfigDict

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/reasoning", tags=["reasoning"])


class GenerateSignalRequest(BaseModel):
    user_id: int
    signal_type: str
    entry_price: float
    stop_loss: float
    take_profit: float
    timeframe: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/generate", status_code=status.HTTP_201_CREATED)
async def generate_signal(request: GenerateSignalRequest, session: AsyncSession = Depends(get_session)) -> Dict:
    """Generate and validate a signal using the reasoning engine."""
    svc = ReasoningService(session)
    try:
        st = SignalType(request.signal_type.lower())
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid signal_type")

    result = await svc.generate_and_validate_signal(
        user_id=request.user_id,
        signal_type=st,
        entry_price=request.entry_price,
        stop_loss=request.stop_loss,
        take_profit=request.take_profit,
        timeframe=request.timeframe,
    )

    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return result
