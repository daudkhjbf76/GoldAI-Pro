"""Routes for explainable reasoning outputs from the Reasoning Engine."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.reasoning_service import ReasoningService
from models.signal import SignalType
from models.market import Timeframe

router = APIRouter(prefix="/api/v1/reasoning", tags=["reasoning"])


class ExplainRequest(BaseModel):
    user_id: int
    signal_type: str
    entry_price: float
    stop_loss: float
    take_profit: float
    timeframe: str

    model_config = ConfigDict(from_attributes=True)


class ExplainResponse(BaseModel):
    confidence: float
    reasoning: str
    breakdown: dict
    structure_flags: dict
    trend: dict
    session: dict
    rule_evaluation: dict
    examples_summary: dict
    risk: dict
    can_proceed: bool
    reasons: list
    suggestions: dict

    model_config = ConfigDict(from_attributes=True)


@router.post("/explain", response_model=ExplainResponse)
async def explain(req: ExplainRequest, session: AsyncSession = Depends(get_session)) -> ExplainResponse:
    """Return an explainable signal analysis without creating a persistent signal."""
    # validate signal type
    try:
        st = SignalType(req.signal_type.lower())
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid signal type")

    try:
        tf = Timeframe(req.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    svc = ReasoningService(session)
    explanation = await svc.explainable_signal(req.user_id, st, req.entry_price, req.stop_loss, req.take_profit, tf.value)
    return ExplainResponse.model_validate(explanation)
