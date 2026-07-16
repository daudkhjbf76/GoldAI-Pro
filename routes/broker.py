"""API routes for broker integration and order management.

Provides HTTP endpoints for:
- Broker connection management
- Order creation and cancellation
- Position management and tracking
- Order and position statistics
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from database.connection import get_session
from routes.dependencies import get_current_user
from routes.broker_schemas import (
    BrokerConnectionCreate,
    BrokerConnectionResponse,
    OrderCreate,
    OrderResponse,
    OrderListResponse,
    OrderExecuteRequest,
    PositionResponse,
    PositionListResponse,
    PositionUpdateRequest,
    OrderStatisticsResponse,
    PositionStatisticsResponse,
    OrderExecutionResponse,
)
from services.broker_service import BrokerService
from models.broker import BrokerType, OrderStatus, Order, OrderExecution, Position, OrderDirection, OrderType
from models.user import User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/broker", tags=["broker"])


async def build_order_response(
    session: AsyncSession,
    order: Order,
) -> OrderResponse:
    """Build a serialized order response from an ORM order object."""
    stmt = select(Order).options(selectinload(Order.executions)).where(Order.id == order.id)
    result = await session.execute(stmt)
    loaded_order = result.scalars().first() or order

    executions = [
        OrderExecutionResponse.model_validate(execution)
        for execution in loaded_order.executions
    ]

    return OrderResponse(
        id=loaded_order.id,
        user_id=loaded_order.user_id,
        broker_connection_id=loaded_order.broker_connection_id,
        broker_order_id=loaded_order.broker_order_id,
        signal_id=loaded_order.signal_id,
        order_type=loaded_order.order_type.value if loaded_order.order_type else "",
        direction=loaded_order.direction.value if loaded_order.direction else "",
        symbol=loaded_order.symbol,
        entry_price=loaded_order.entry_price,
        quantity=loaded_order.quantity,
        stop_loss=loaded_order.stop_loss,
        take_profit=loaded_order.take_profit,
        status=loaded_order.status.value if loaded_order.status else "",
        executed_price=loaded_order.executed_price,
        executed_quantity=loaded_order.executed_quantity,
        execution_cost=loaded_order.execution_cost,
        commission=loaded_order.commission,
        slippage=loaded_order.slippage,
        reason=loaded_order.reason,
        notes=loaded_order.notes,
        is_active=loaded_order.is_active,
        created_at=loaded_order.created_at,
        updated_at=loaded_order.updated_at,
        executed_at=loaded_order.executed_at,
        closed_at=loaded_order.closed_at,
        executions=executions,
    )


async def build_position_response(
    session: AsyncSession,
    position: Position,
) -> PositionResponse:
    """Build a serialized position response from an ORM Position object.

    Loads the position within the provided session to avoid SQLAlchemy lazy-load
    issues, then constructs a PositionResponse using plain attributes so
    Pydantic does not attempt to access ORM lazy properties.
    """
    stmt = select(Position).where(Position.id == position.id)
    result = await session.execute(stmt)
    loaded_position = result.scalars().first() or position

    # Map enum values to strings safely
    direction = loaded_position.direction.value if getattr(loaded_position, "direction", None) else ""

    return PositionResponse(
        id=loaded_position.id,
        user_id=loaded_position.user_id,
        broker_connection_id=loaded_position.broker_connection_id,
        broker_position_id=loaded_position.broker_position_id,
        order_id=loaded_position.order_id,
        symbol=loaded_position.symbol,
        direction=direction,
        entry_price=loaded_position.entry_price,
        current_price=loaded_position.current_price,
        quantity=loaded_position.quantity,
        stop_loss=loaded_position.stop_loss,
        take_profit=loaded_position.take_profit,
        profit_loss=loaded_position.profit_loss,
        profit_loss_percent=loaded_position.profit_loss_percent,
        commission=loaded_position.commission,
        margin_required=loaded_position.margin_required,
        is_active=loaded_position.is_active,
        opened_at=loaded_position.opened_at,
        closed_at=loaded_position.closed_at,
        created_at=loaded_position.created_at,
        updated_at=loaded_position.updated_at,
    )


@router.post(
    "/connections",
    response_model=BrokerConnectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create broker connection",
)
async def create_broker_connection(
    conn_data: BrokerConnectionCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BrokerConnectionResponse:
    """Create a new broker connection.

    Args:
        conn_data: Connection configuration.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created BrokerConnectionResponse.

    Raises:
        HTTPException: If connection creation fails.
    """
    service = BrokerService(session)

    connection = await service.create_broker_connection(
        user_id=current_user.id,
        broker_type=BrokerType(conn_data.broker_type),
        connection_name=conn_data.connection_name,
        api_key=conn_data.api_key,
        api_secret=conn_data.api_secret,
        account_id=conn_data.account_id,
        account_type=conn_data.account_type,
    )

    if not connection:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create broker connection",
        )

    await session.commit()
    return BrokerConnectionResponse.model_validate(connection)


@router.get(
    "/connections",
    response_model=list[BrokerConnectionResponse],
    summary="List broker connections",
)
async def list_broker_connections(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[BrokerConnectionResponse]:
    """Get all broker connections for current user.

    Args:
        current_user: Authenticated user.
        session: Database session.

    Returns:
        List of BrokerConnectionResponse.
    """
    service = BrokerService(session)
    connections = await service.list_user_connections(current_user.id)

    return [BrokerConnectionResponse.model_validate(c) for c in connections]


@router.get(
    "/connections/{connection_id}",
    response_model=BrokerConnectionResponse,
    summary="Get broker connection",
)
async def get_broker_connection(
    connection_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BrokerConnectionResponse:
    """Get a specific broker connection.

    Args:
        connection_id: Connection ID.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        BrokerConnectionResponse.

    Raises:
        HTTPException: If connection not found.
    """
    service = BrokerService(session)
    connection = await service.get_broker_connection(connection_id, current_user.id)

    if not connection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Broker connection not found",
        )

    return BrokerConnectionResponse.model_validate(connection)


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create order",
)
async def create_order(
    order_data: OrderCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Create a new trading order.

    Args:
        order_data: Order configuration.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created OrderResponse.

    Raises:
        HTTPException: If order creation fails.
    """
    service = BrokerService(session)

    # Verify broker connection belongs to user
    connection = await service.get_broker_connection(
        order_data.broker_connection_id, current_user.id
    )
    if not connection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Broker connection not found",
        )

    order = await service.create_order(
        user_id=current_user.id,
        broker_connection_id=order_data.broker_connection_id,
        order_type=order_data.order_type,
        direction=order_data.direction,
        entry_price=order_data.entry_price,
        quantity=order_data.quantity,
        stop_loss=order_data.stop_loss,
        take_profit=order_data.take_profit,
        signal_id=order_data.signal_id,
        reason=order_data.reason,
    )

    if not order:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create order",
        )

    await session.commit()
    return await build_order_response(session, order)


@router.get(
    "/orders",
    response_model=OrderListResponse,
    summary="List orders",
)
async def list_orders(
    status: Optional[str] = None,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderListResponse:
    """List orders for current user.

    Args:
        status: Optional status filter.
        limit: Maximum results.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        OrderListResponse with orders.
    """
    service = BrokerService(session)

    order_status = None
    if status:
        try:
            order_status = OrderStatus(status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {status}",
            )

    orders = await service.list_user_orders(
        current_user.id, status=order_status, limit=limit
    )

    return OrderListResponse(
        orders=[await build_order_response(session, o) for o in orders],
        total=len(orders),
        limit=limit,
    )


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Get order",
)
async def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Get a specific order.

    Args:
        order_id: Order ID.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        OrderResponse.

    Raises:
        HTTPException: If order not found.
    """
    service = BrokerService(session)
    order = await service.get_order(order_id, current_user.id)

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    return await build_order_response(session, order)


@router.post(
    "/orders/{order_id}/execute",
    response_model=OrderResponse,
    summary="Execute order",
)
async def execute_order(
    order_id: int,
    exec_data: OrderExecuteRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Record order execution.

    Args:
        order_id: Order ID.
        exec_data: Execution details.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Updated OrderResponse.

    Raises:
        HTTPException: If order not found or execution fails.
    """
    service = BrokerService(session)

    order = await service.execute_order(
        order_id=order_id,
        user_id=current_user.id,
        executed_price=exec_data.executed_price,
        executed_quantity=exec_data.executed_quantity,
        commission=exec_data.commission,
        slippage=exec_data.slippage,
    )

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    await session.commit()
    return await build_order_response(session, order)


@router.post(
    "/orders/{order_id}/cancel",
    response_model=OrderResponse,
    summary="Cancel order",
)
async def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderResponse:
    """Cancel a pending order.

    Args:
        order_id: Order ID.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Updated OrderResponse.

    Raises:
        HTTPException: If order not found or cannot be cancelled.
    """
    service = BrokerService(session)

    order = await service.cancel_order(order_id, current_user.id)

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found or cannot be cancelled",
        )

    await session.commit()
    return await build_order_response(session, order)


@router.post(
    "/positions",
    response_model=PositionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Open position",
)
async def open_position(
    pos_data: PositionUpdateRequest,
    order_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionResponse:
    """Open a new position from executed order.

    Args:
        pos_data: Position data.
        order_id: Order that opened position.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Created PositionResponse.

    Raises:
        HTTPException: If position creation fails.
    """
    service = BrokerService(session)

    # Get the order
    order = await service.get_order(order_id, current_user.id)
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    position = await service.open_position(
        user_id=current_user.id,
        broker_connection_id=order.broker_connection_id,
        order_id=order_id,
        direction=order.direction,
        entry_price=order.executed_price or order.entry_price,
        quantity=order.executed_quantity or order.quantity,
        stop_loss=order.stop_loss,
        take_profit=order.take_profit,
    )

    if not position:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to open position",
        )

    await session.commit()
    return await build_position_response(session, position)


@router.get(
    "/positions",
    response_model=PositionListResponse,
    summary="List positions",
)
async def list_positions(
    active_only: bool = True,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionListResponse:
    """List positions for current user.

    Args:
        active_only: Only return active positions.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        PositionListResponse with positions.
    """
    service = BrokerService(session)
    positions = await service.get_user_positions(current_user.id, active_only=active_only)

    return PositionListResponse(
        positions=[PositionResponse.model_validate(p) for p in positions],
        total=len(positions),
        active_only=active_only,
    )


@router.get(
    "/positions/{position_id}",
    response_model=PositionResponse,
    summary="Get position",
)
async def get_position(
    position_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionResponse:
    """Get a specific position.

    Args:
        position_id: Position ID.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        PositionResponse.

    Raises:
        HTTPException: If position not found.
    """
    from sqlalchemy import select, and_
    from models.broker import Position

    stmt = select(Position).where(
        and_(
            Position.id == position_id,
            Position.user_id == current_user.id,
        )
    )
    result = await session.execute(stmt)
    position = result.scalars().first()

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    return await build_position_response(session, position)


@router.patch(
    "/positions/{position_id}",
    response_model=PositionResponse,
    summary="Update position price",
)
async def update_position_price(
    position_id: int,
    update_data: PositionUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionResponse:
    """Update position with current market price.

    Args:
        position_id: Position ID.
        update_data: New price data.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Updated PositionResponse.

    Raises:
        HTTPException: If position not found or update fails.
    """
    service = BrokerService(session)

    position = await service.update_position_price(
        position_id, current_user.id, update_data.current_price
    )

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    await session.commit()
    return await build_position_response(session, position)


@router.post(
    "/positions/{position_id}/close",
    response_model=PositionResponse,
    summary="Close position",
)
async def close_position(
    position_id: int,
    close_price: float,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionResponse:
    """Close an open position.

    Args:
        position_id: Position ID.
        close_price: Price to close at.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Updated PositionResponse.

    Raises:
        HTTPException: If position not found or close fails.
    """
    service = BrokerService(session)

    position = await service.close_position(position_id, current_user.id, close_price)

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    await session.commit()
    return await build_position_response(session, position)


@router.get(
    "/stats/orders",
    response_model=OrderStatisticsResponse,
    summary="Get order statistics",
)
async def get_order_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> OrderStatisticsResponse:
    """Get order statistics for current user.

    Args:
        current_user: Authenticated user.
        session: Database session.

    Returns:
        OrderStatisticsResponse with statistics.
    """
    service = BrokerService(session)
    stats = await service.get_order_statistics(current_user.id)

    return OrderStatisticsResponse(**stats)


@router.get(
    "/stats/positions",
    response_model=PositionStatisticsResponse,
    summary="Get position statistics",
)
async def get_position_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PositionStatisticsResponse:
    """Get position statistics for current user.

    Args:
        current_user: Authenticated user.
        session: Database session.

    Returns:
        PositionStatisticsResponse with statistics.
    """
    service = BrokerService(session)
    stats = await service.get_position_statistics(current_user.id)

    return PositionStatisticsResponse(**stats)
