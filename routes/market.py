"""API routes for market data management endpoints.

Provides HTTP endpoints for:
- Recording real-time market prices
- Managing candlestick data
- Tracking market events and updates
- Retrieving price statistics
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from database.connection import get_session
from routes.dependencies import get_current_user
from routes.market_schemas import (
    MarketPriceCreate,
    MarketPriceResponse,
    MarketPriceListResponse,
    CandlestickCreate,
    CandlestickResponse,
    CandlestickListResponse,
    MarketUpdateCreate,
    MarketUpdateResponse,
    MarketUpdateListResponse,
    PriceStatisticsResponse,
)
from services.market_service import MarketDataService
from models.market import Timeframe
from models.user import User
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/market", tags=["market"])


@router.post(
    "/prices",
    response_model=MarketPriceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record market price",
)
async def record_price(
    price_data: MarketPriceCreate,
    session: AsyncSession = Depends(get_session),
) -> MarketPriceResponse:
    """Record a market price snapshot.

    Args:
        price_data: Price data to record.
        session: Database session.

    Returns:
        Created MarketPriceResponse.

    Raises:
        HTTPException: If price recording fails.
    """
    service = MarketDataService(session)

    price = await service.record_price(
        bid=price_data.bid,
        ask=price_data.ask,
        bid_volume=price_data.bid_volume,
        ask_volume=price_data.ask_volume,
        source=price_data.source,
    )

    if not price:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to record price",
        )

    await session.commit()
    return MarketPriceResponse.model_validate(price)


@router.get(
    "/prices/latest",
    response_model=MarketPriceResponse,
    summary="Get latest market price",
)
async def get_latest_price(
    session: AsyncSession = Depends(get_session),
) -> MarketPriceResponse:
    """Get the most recent market price.

    Args:
        session: Database session.

    Returns:
        Latest MarketPriceResponse.

    Raises:
        HTTPException: If no price found.
    """
    service = MarketDataService(session)
    price = await service.get_latest_price()

    if not price:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No market prices recorded yet",
        )

    return MarketPriceResponse.model_validate(price)


@router.post(
    "/candlesticks",
    response_model=CandlestickResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create candlestick",
)
async def create_candlestick(
    candle_data: CandlestickCreate,
    session: AsyncSession = Depends(get_session),
) -> CandlestickResponse:
    """Create a candlestick for a timeframe.

    Args:
        candle_data: Candlestick data.
        session: Database session.

    Returns:
        Created CandlestickResponse.

    Raises:
        HTTPException: If candlestick creation fails.
    """
    service = MarketDataService(session)

    candlestick = await service.create_candlestick(
        timeframe=candle_data.timeframe,
        open_price=candle_data.open_price,
        high_price=candle_data.high_price,
        low_price=candle_data.low_price,
        close_price=candle_data.close_price,
        candle_time=candle_data.candle_time,
        volume=candle_data.volume,
    )

    if not candlestick:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create candlestick",
        )

    await session.commit()
    return CandlestickResponse.model_validate(candlestick)


@router.get(
    "/candlesticks/{timeframe}",
    response_model=CandlestickListResponse,
    summary="List candlesticks by timeframe",
)
async def list_candlesticks(
    timeframe: Timeframe,
    limit: int = 100,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
) -> CandlestickListResponse:
    """List candlesticks for a specific timeframe.

    Args:
        timeframe: Candlestick timeframe.
        limit: Maximum number of results.
        offset: Number of results to skip.
        session: Database session.

    Returns:
        CandlestickListResponse with candlesticks.
    """
    service = MarketDataService(session)
    candlesticks = await service.get_candlesticks(timeframe, limit=limit, offset=offset)

    return CandlestickListResponse(
        candlesticks=[CandlestickResponse.model_validate(c) for c in candlesticks],
        total=len(candlesticks),
        timeframe=timeframe.value,
    )


@router.get(
    "/candlesticks/{timeframe}/latest",
    response_model=CandlestickResponse,
    summary="Get latest candlestick",
)
async def get_latest_candlestick(
    timeframe: Timeframe,
    session: AsyncSession = Depends(get_session),
) -> CandlestickResponse:
    """Get the latest candlestick for a timeframe.

    Args:
        timeframe: Candlestick timeframe.
        session: Database session.

    Returns:
        Latest CandlestickResponse.

    Raises:
        HTTPException: If no candlestick found.
    """
    service = MarketDataService(session)
    candlestick = await service.get_latest_candlestick(timeframe)

    if not candlestick:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No candlesticks found for timeframe {timeframe.value}",
        )

    return CandlestickResponse.model_validate(candlestick)


@router.post(
    "/updates",
    response_model=MarketUpdateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record market update",
)
async def record_market_update(
    update_data: MarketUpdateCreate,
    session: AsyncSession = Depends(get_session),
) -> MarketUpdateResponse:
    """Record a market event or update.

    Args:
        update_data: Market update data.
        session: Database session.

    Returns:
        Created MarketUpdateResponse.

    Raises:
        HTTPException: If update recording fails.
    """
    service = MarketDataService(session)

    update = await service.record_market_update(
        event_type=update_data.event_type,
        description=update_data.description,
        price_at_event=update_data.price_at_event,
        reference_price=update_data.reference_price,
        severity=update_data.severity,
        related_candlestick_id=update_data.related_candlestick_id,
        notes=update_data.notes,
    )

    if not update:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to record market update",
        )

    await session.commit()
    return MarketUpdateResponse.model_validate(update)


@router.get(
    "/updates",
    response_model=MarketUpdateListResponse,
    summary="List market updates",
)
async def list_market_updates(
    event_type: Optional[str] = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
) -> MarketUpdateListResponse:
    """List market updates with optional filters.

    Args:
        event_type: Optional event type filter.
        limit: Maximum number of results.
        session: Database session.

    Returns:
        MarketUpdateListResponse with updates.
    """
    service = MarketDataService(session)
    updates = await service.get_market_updates(event_type=event_type, limit=limit)

    return MarketUpdateListResponse(
        updates=[MarketUpdateResponse.model_validate(u) for u in updates],
        total=len(updates),
        limit=limit,
    )


@router.get(
    "/stats/{timeframe}",
    response_model=PriceStatisticsResponse,
    summary="Get price statistics",
)
async def get_price_stats(
    timeframe: Timeframe,
    limit: int = 20,
    session: AsyncSession = Depends(get_session),
) -> PriceStatisticsResponse:
    """Get price statistics for a timeframe.

    Args:
        timeframe: Candlestick timeframe.
        limit: Number of candles to analyze.
        session: Database session.

    Returns:
        PriceStatisticsResponse with statistics.
    """
    service = MarketDataService(session)
    stats = await service.get_price_statistics(timeframe, limit=limit)

    return PriceStatisticsResponse(**stats)
