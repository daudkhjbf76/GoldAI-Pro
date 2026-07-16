"""API routes for trading signal management endpoints.

Provides HTTP endpoints for:
- Creating and managing trading signals
- Validating signals against user rules
- Recording signal executions
- Tracking signal performance
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from database.connection import get_session
from models.signal import SignalType, SignalStatus
from models.user import User
from routes.broker import build_order_response, build_position_response
from routes.broker_schemas import OrderFromSignalRequest, OrderExecuteRequest, OrderResponse, PositionResponse
from routes.dependencies import get_current_user
from routes.signal_schemas import (
    TradingSignalCreate,
    TradingSignalUpdate,
    TradingSignalResponse,
    TradingSignalDetailResponse,
    SignalListResponse,
    SignalDashboardHistoryResponse,
    SignalValidationResultResponse,
    SignalExecutionCreate,
    SignalExecutionResponse,
    SignalStatsResponse,
    SignalPositionCloseRequest,
    AutoPlaceRequest,
)
from services.signal_service import SignalService
from services.trade_service import TradingService
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/signals", tags=["signals"])


@router.post(
    "",
    response_model=TradingSignalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new trading signal",
)
async def create_signal(
    signal_data: TradingSignalCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TradingSignalResponse:
    """Create a new trading signal.

    Args:
        signal_data: Signal creation data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created TradingSignalResponse.

    Raises:
        HTTPException: If signal creation fails.
    """
    service = SignalService(session)

    signal = await service.create_signal(
        user_id=current_user.id,
        signal_type=signal_data.signal_type,
        entry_price=signal_data.entry_price,
        stop_loss=signal_data.stop_loss,
        take_profit=signal_data.take_profit,
        confidence_score=signal_data.confidence_score,
        reasoning=signal_data.reasoning,
        chat_id=signal_data.chat_id,
        market_structure=signal_data.market_structure,
    )

    if not signal:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create signal",
        )

    await session.commit()
    return TradingSignalResponse.model_validate(signal)


@router.get(
    "/{signal_id}",
    response_model=TradingSignalDetailResponse,
    summary="Get a specific trading signal",
)
async def get_signal(
    signal_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TradingSignalDetailResponse:
    """Retrieve a specific trading signal by ID.

    Args:
        signal_id: ID of the signal.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        TradingSignalDetailResponse with validations and executions.

    Raises:
        HTTPException: If signal not found or unauthorized.
    """
    service = SignalService(session)
    signal = await service.get_signal(signal_id, current_user.id)

    if not signal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signal not found",
        )

    return TradingSignalDetailResponse.model_validate(signal)


@router.get(
    "",
    response_model=SignalListResponse,
    summary="List user's trading signals",
)
async def list_signals(
    signal_type: Optional[SignalType] = None,
    status_filter: Optional[SignalStatus] = None,
    limit: int = 100,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SignalListResponse:
    """List all trading signals for the current user.

    Args:
        signal_type: Optional filter by signal type.
        status_filter: Optional filter by status.
        limit: Maximum number of results.
        offset: Number of results to skip.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        SignalListResponse with signals and pagination info.
    """
    service = SignalService(session)
    signals = await service.list_user_signals(
        user_id=current_user.id,
        signal_type=signal_type,
        status=status_filter,
        limit=limit,
        offset=offset,
    )

    return SignalListResponse(
        signals=[TradingSignalResponse.model_validate(s) for s in signals],
        total=len(signals),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/dashboard/history",
    response_model=SignalDashboardHistoryResponse,
    summary="Get dashboard history and signal summary",
)
async def get_dashboard_history(
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SignalDashboardHistoryResponse:
    """Get the user's dashboard trade history and performance summary.

    Args:
        limit: Maximum number of history items.
        offset: Number of items to skip.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Dashboard history containing summary and detailed signals.
    """
    service = SignalService(session)
    summary = await service.get_signal_stats(current_user.id)
    signals = await service.list_user_signals(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        include_relations=True,
    )

    return SignalDashboardHistoryResponse(
        summary=SignalStatsResponse(**summary),
        history=[TradingSignalDetailResponse.model_validate(s) for s in signals],
        total=len(signals),
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{signal_id}/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Place a broker order for a validated trading signal",
)
async def place_order_for_signal(
    signal_id: int,
    order_data: OrderFromSignalRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Place a broker order based on a validated AI-generated signal."""
    trading_service = TradingService(session)

    order = await trading_service.place_order_for_signal(
        signal_id=signal_id,
        user_id=current_user.id,
        broker_connection_id=order_data.broker_connection_id,
        quantity=order_data.quantity,
        order_type=order_data.order_type,
        entry_price=order_data.entry_price,
        reason=order_data.reason,
        pass_rate_threshold=getattr(order_data, "pass_rate_threshold", None),
    )

    if not order:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to place order for signal. Signal may not be valid or order parameters are invalid.",
        )

    await session.commit()
    return await build_order_response(session, order)


@router.post(
    "/{signal_id}/orders/{order_id}/execute",
    response_model=OrderResponse,
    summary="Execute a broker order placed from a signal",
)
async def execute_signal_order(
    signal_id: int,
    order_id: int,
    exec_data: OrderExecuteRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Execute a broker order that was placed from a validated signal."""
    trading_service = TradingService(session)

    order = await trading_service.execute_signal_order(
        order_id=order_id,
        user_id=current_user.id,
        executed_price=exec_data.executed_price,
        executed_quantity=exec_data.executed_quantity,
        commission=exec_data.commission,
        slippage=exec_data.slippage,
    )

    if not order or order.signal_id != signal_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found or not associated with the specified signal.",
        )

    await session.commit()
    return await build_order_response(session, order)


@router.post(
    "/{signal_id}/positions/{position_id}/close",
    response_model=PositionResponse,
    summary="Close a position associated with a signal",
)
async def close_signal_position(
    signal_id: int,
    position_id: int,
    close_data: SignalPositionCloseRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionResponse:
    """Close a position that is linked to a trading signal."""
    trading_service = TradingService(session)

    position = await trading_service.close_signal_position(
        signal_id=signal_id,
        position_id=position_id,
        user_id=current_user.id,
        close_price=close_data.close_price,
        notes=close_data.notes,
    )

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found or not associated with the specified signal.",
        )

    await session.commit()
    return await build_position_response(session, position)


@router.post(
    "/{signal_id}",
    response_model=TradingSignalResponse,
    summary="Update a trading signal",
)
async def update_signal(
    signal_id: int,
    signal_data: TradingSignalUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TradingSignalResponse:
    """Update a trading signal's status or confidence.

    Args:
        signal_id: ID of the signal.
        signal_data: Update data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Updated TradingSignalResponse.

    Raises:
        HTTPException: If signal not found or unauthorized.
    """
    service = SignalService(session)

    if signal_data.status:
        signal = await service.update_signal_status(
            signal_id=signal_id,
            user_id=current_user.id,
            status=signal_data.status,
        )
    else:
        # Get signal for update if status not provided
        signal = await service.get_signal(signal_id, current_user.id)
        if signal and signal_data.confidence_score is not None:
            signal.confidence_score = signal_data.confidence_score
        if signal and signal_data.reasoning is not None:
            signal.reasoning = signal_data.reasoning

    if not signal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signal not found",
        )

    await session.commit()
    return TradingSignalResponse.model_validate(signal)


@router.post(
    "/{signal_id}/validate",
    response_model=SignalValidationResultResponse,
    summary="Validate a signal against user rules",
)
async def validate_signal(
    signal_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SignalValidationResultResponse:
    """Validate a trading signal against user rules.

    Args:
        signal_id: ID of the signal.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        SignalValidationResultResponse with validation results.

    Raises:
        HTTPException: If signal not found or unauthorized.
    """
    service = SignalService(session)
    result = await service.validate_signal(signal_id, current_user.id)

    if "error" in result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=result["error"],
        )

    await session.commit()
    return SignalValidationResultResponse(**result)


@router.post(
    "/{signal_id}/auto-place",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Auto-place an order for a validated signal when confidence and validation pass",
)
async def auto_place_order_for_signal(
    signal_id: int,
    auto_data: AutoPlaceRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Auto-place a broker order for a validated AI-generated signal.

    Supports explicit quantity or risk-based sizing. Will validate signal rules
    and check that the signal confidence is >= confidence_threshold before placing.
    """
    trading_service = TradingService(session)

    order = await trading_service.auto_place_order_for_signal(
        signal_id=signal_id,
        user_id=current_user.id,
        broker_connection_id=auto_data.broker_connection_id,
        quantity=auto_data.quantity,
        risk_percent=auto_data.risk_percent,
        account_balance=auto_data.account_balance,
        confidence_threshold=auto_data.confidence_threshold or 75.0,
        order_type=auto_data.order_type,
        entry_price=auto_data.entry_price,
        reason=auto_data.reason,
        pass_rate_threshold=getattr(auto_data, "pass_rate_threshold", None),
    )

    if not order:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to auto-place order for signal. Signal may not be valid or sizing parameters are invalid.",
        )

    await session.commit()
    return await build_order_response(session, order)


@router.post(
    "/{signal_id}/executions",
    response_model=SignalExecutionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record signal execution",
)
async def record_execution(
    signal_id: int,
    execution_data: SignalExecutionCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SignalExecutionResponse:
    """Record the execution of a trading signal.

    Args:
        signal_id: ID of the signal.
        execution_data: Execution data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        SignalExecutionResponse.

    Raises:
        HTTPException: If signal not found or unauthorized.
    """
    service = SignalService(session)

    execution = await service.record_execution(
        signal_id=signal_id,
        user_id=current_user.id,
        filled_price=execution_data.filled_price,
        filled_quantity=execution_data.filled_quantity,
        pnl=execution_data.pnl,
        notes=execution_data.notes,
    )

    if not execution:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signal not found",
        )

    await session.commit()
    return SignalExecutionResponse.model_validate(execution)


@router.get(
    "/stats/user",
    response_model=SignalStatsResponse,
    summary="Get user signal statistics",
)
async def get_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SignalStatsResponse:
    """Get trading signal statistics for the current user.

    Args:
        current_user: Authenticated user.
        session: Database session.

    Returns:
        SignalStatsResponse with statistics.
    """
    service = SignalService(session)
    stats = await service.get_signal_stats(current_user.id)

    if not stats:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get statistics",
        )

    return SignalStatsResponse(**stats)
