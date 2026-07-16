"""API routes for market structure detection and retrieval."""
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from routes.market_structure_schemas import (
    DetectRequest,
    MarketStructureEventResponse,
    LiquidityZoneResponse,
    FVGResponse,
    OrderBlockResponse,
    SessionInfo,
)
from services.market_structure_service import MarketStructureService
from models.market import Timeframe
from routes.dependencies import get_current_user
from models.user import User

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/structure", tags=["structure"])


@router.post("/detect/bos", response_model=MarketStructureEventResponse, status_code=status.HTTP_201_CREATED)
async def detect_bos(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> MarketStructureEventResponse:
    """Detect Break of Structure (BOS) for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    event = await service.detect_bos(timeframe, lookback=request.lookback, session=request.session)
    if not event:
        raise HTTPException(status_code=404, detail="No BOS detected")

    await session.commit()
    return MarketStructureEventResponse.model_validate(event)


@router.post("/detect/fvg", response_model=list[FVGResponse], status_code=status.HTTP_201_CREATED)
async def detect_fvg(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[FVGResponse]:
    """Detect Fair Value Gaps (FVG) for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    fvgs = await service.detect_fvg(timeframe, lookback=request.lookback, session=request.session)
    if not fvgs:
        raise HTTPException(status_code=404, detail="No FVGs detected")

    await session.commit()
    return [FVGResponse.model_validate(f) for f in fvgs]


@router.post("/detect/premium_discount", response_model=MarketStructureEventResponse, status_code=status.HTTP_201_CREATED)
async def detect_premium_discount(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> MarketStructureEventResponse:
    """Detect premium/discount conditions for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    event = await service.detect_premium_discount(timeframe, lookback=request.lookback, session=request.session)
    if not event:
        raise HTTPException(status_code=404, detail="No premium/discount condition detected")

    await session.commit()
    return MarketStructureEventResponse.model_validate(event)


@router.post("/detect/liquidity", response_model=list[LiquidityZoneResponse], status_code=status.HTTP_201_CREATED)
async def detect_liquidity(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[LiquidityZoneResponse]:
    """Detect liquidity zones for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    zones = await service.detect_liquidity_zones(timeframe, lookback=request.lookback, session=request.session)
    if not zones:
        raise HTTPException(status_code=404, detail="No liquidity zones detected")

    await session.commit()
    return [LiquidityZoneResponse.model_validate(z) for z in zones]


@router.post("/detect/choch", response_model=MarketStructureEventResponse, status_code=status.HTTP_201_CREATED)
async def detect_choch(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> MarketStructureEventResponse:
    """Detect Change of Character (CHOCH) for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    event = await service.detect_choch(timeframe, lookback=request.lookback, session=request.session)
    if not event:
        raise HTTPException(status_code=404, detail="No CHOCH detected")

    await session.commit()
    return MarketStructureEventResponse.model_validate(event)


@router.post("/detect/order_blocks", response_model=list[OrderBlockResponse], status_code=status.HTTP_201_CREATED)
async def detect_order_blocks(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[OrderBlockResponse]:
    """Detect potential order blocks for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    obs = await service.detect_order_blocks(timeframe, lookback=request.lookback, session=request.session)
    if not obs:
        raise HTTPException(status_code=404, detail="No order blocks detected")

    await session.commit()
    return [OrderBlockResponse.model_validate(o) for o in obs]


@router.post("/detect/mitigation", response_model=list[MarketStructureEventResponse], status_code=status.HTTP_201_CREATED)
async def detect_mitigation(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[MarketStructureEventResponse]:
    """Detect mitigation moves into order blocks for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    events = await service.detect_mitigation(timeframe, lookback=request.lookback, session=request.session)
    if not events:
        raise HTTPException(status_code=404, detail="No mitigations detected")

    await session.commit()
    return [MarketStructureEventResponse.model_validate(e) for e in events]


@router.post("/detect/breaker_blocks", response_model=list[MarketStructureEventResponse], status_code=status.HTTP_201_CREATED)
async def detect_breaker_blocks(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[MarketStructureEventResponse]:
    """Detect breaker blocks for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    events = await service.detect_breaker_blocks(timeframe, lookback=request.lookback, session=request.session)
    if not events:
        raise HTTPException(status_code=404, detail="No breaker blocks detected")

    await session.commit()
    return [MarketStructureEventResponse.model_validate(e) for e in events]


@router.post("/detect/equal_levels", response_model=list[MarketStructureEventResponse], status_code=status.HTTP_201_CREATED)
async def detect_equal_levels(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[MarketStructureEventResponse]:
    """Detect equal highs/lows for a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    events = await service.detect_equal_levels(timeframe, lookback=request.lookback, session=request.session)
    if not events:
        raise HTTPException(status_code=404, detail="No equal levels detected")

    await session.commit()
    return [MarketStructureEventResponse.model_validate(e) for e in events]


@router.get("/events", response_model=list[MarketStructureEventResponse])
async def list_events(timeframe: str | None = None, limit: int = 100, session: AsyncSession = Depends(get_session)) -> List[MarketStructureEventResponse]:
    """List stored market structure events."""
    service = MarketStructureService(session)
    tf = None
    if timeframe:
        try:
            tf = Timeframe(timeframe)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid timeframe")

    events = await service.list_structure_events(timeframe=tf, limit=limit)
    return [MarketStructureEventResponse.model_validate(e) for e in events]


@router.post("/detect/sessions", response_model=list[SessionInfo], status_code=status.HTTP_200_OK)
async def detect_sessions(request: DetectRequest, session: AsyncSession = Depends(get_session)) -> List[SessionInfo]:
    """Detect market sessions for recent candles in a timeframe."""
    service = MarketStructureService(session)
    try:
        timeframe = Timeframe(request.timeframe)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid timeframe")

    sessions = await service.detect_sessions(timeframe, lookback=request.lookback)
    if not sessions:
        raise HTTPException(status_code=404, detail="No session data available")

    return [SessionInfo.model_validate(s) for s in sessions]
