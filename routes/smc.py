"""API routes for Smart Money Concepts (SMC) primitives."""
from typing import List, Optional
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from models.market import Timeframe
from services.smc_service import SMCService
from routes.market_structure_schemas import MarketStructureEventResponse, OrderBlockResponse
from routes.market_structure_schemas import DetectRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/smc", tags=["smc"])


@router.post("/detect/refined_bos", response_model=MarketStructureEventResponse, status_code=status.HTTP_201_CREATED)
async def detect_refined_bos(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> MarketStructureEventResponse:
    """Detect refined BOS for a timeframe."""
    service = SMCService(session)
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    event = await service.refined_bos(tf, lookback=request.lookback)
    if not event:
        raise HTTPException(status_code=404, detail="No refined BOS detected")
    await session.commit()
    return MarketStructureEventResponse.model_validate(event)


@router.post("/detect/refined_choch", response_model=MarketStructureEventResponse, status_code=status.HTTP_201_CREATED)
async def detect_refined_choch(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> MarketStructureEventResponse:
    """Detect refined CHOCH for a timeframe."""
    service = SMCService(session)
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    event = await service.refined_choch(tf, lookback=request.lookback)
    if not event:
        raise HTTPException(status_code=404, detail="No refined CHOCH detected")
    await session.commit()
    return MarketStructureEventResponse.model_validate(event)


@router.post("/validate/order_block", response_model=OrderBlockResponse, status_code=status.HTTP_201_CREATED)
async def validate_order_block(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> OrderBlockResponse:
    """Validate an order block candidate by index. The client must pass index via 'lookback' field for convenience.

    Note: `lookback` is used here as a positional index into recent candles (oldest->newest)."""
    service = SMCService(session)
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    # use lookback as index
    idx = request.lookback or 0
    ob = await service.validate_order_block(idx, tf)
    if not ob:
        raise HTTPException(status_code=404, detail="Order block not validated")
    await session.commit()
    # Return the OrderBlockResponse model for the created OrderBlock
    return OrderBlockResponse.model_validate(ob)


@router.post("/confirm/fvg", status_code=status.HTTP_200_OK)
async def confirm_fvg(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> dict:
    """Confirm a Fair Value Gap identified previously. Client must post an FVG id in lookback field for convenience.

    This endpoint is a lightweight confirmation hook and returns {"confirmed": bool}.
    """
    # For simplicity in this initial implementation, search latest FVGs and pick by index
    svc = SMCService(session)
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    idx = int(request.lookback or 0)
    # fetch recent FVGs
    from sqlalchemy import select, desc
    from models.market_structure import FairValueGap

    stmt = select(FairValueGap).order_by(desc(FairValueGap.created_at)).limit(50)
    res = await session.execute(stmt)
    fvgs = res.scalars().all()
    if idx < 0 or idx >= len(fvgs):
        raise HTTPException(status_code=404, detail="FVG not found")
    fvg = fvgs[idx]
    confirmed = await svc.confirm_fvg(fvg)
    return {"confirmed": confirmed}


@router.post("/detect/liquidity_sweep", response_model=list[MarketStructureEventResponse], status_code=status.HTTP_201_CREATED)
async def detect_liquidity_sweep(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[MarketStructureEventResponse]:
    """Detect liquidity sweeps for a timeframe and return detected events."""
    svc = SMCService(session)
    try:
        tf = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    events = await svc.detect_liquidity_sweep(tf, lookback=request.lookback, session=request.session)
    if not events:
        raise HTTPException(status_code=404, detail="No liquidity sweeps detected")
    await session.commit()
    return [MarketStructureEventResponse.model_validate(e) for e in events]
