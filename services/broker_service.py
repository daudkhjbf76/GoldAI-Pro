"""Broker API service for order management and position tracking.

Provides abstraction over broker APIs:
- Connection management
- Order creation and cancellation
- Position tracking and updates
- P&L calculation
"""

import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from sqlalchemy import select, and_, func as sql_func
from sqlalchemy.ext.asyncio import AsyncSession

from models.broker import (
    BrokerConnection,
    Order,
    OrderExecution,
    Position,
    BrokerType,
    OrderType,
    OrderDirection,
    OrderStatus,
)

logger = logging.getLogger(__name__)


class BrokerService:
    """Service for broker connectivity and order management.

    Handles:
    - Broker connection CRUD
    - Order creation, cancellation, tracking
    - Position management
    - P&L calculation
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initialize broker service.

        Args:
            session: Async database session.
        """
        self.session = session

    async def create_broker_connection(
        self,
        user_id: int,
        broker_type: BrokerType,
        connection_name: str,
        api_key: str,
        api_secret: str,
        account_id: str,
        account_type: str = "demo",
    ) -> Optional[BrokerConnection]:
        """Create a new broker connection for a user.

        Args:
            user_id: User ID.
            broker_type: Type of broker (OANDA, METATRADER, etc).
            connection_name: Human-readable name for this connection.
            api_key: API key (should be encrypted before storing).
            api_secret: API secret (should be encrypted before storing).
            account_id: Broker account ID.
            account_type: "live" or "demo".

        Returns:
            Created BrokerConnection or None on error.
        """
        try:
            connection = BrokerConnection(
                user_id=user_id,
                broker_type=broker_type,
                connection_name=connection_name,
                api_key=api_key,
                api_secret=api_secret,
                account_id=account_id,
                account_type=account_type,
                is_active=True,
            )
            self.session.add(connection)
            await self.session.flush()
            logger.info(
                "Created broker connection %s for user %s",
                connection_name,
                user_id,
            )
            return connection
        except Exception as e:
            logger.error("Failed to create broker connection: %s", e)
            await self.session.rollback()
            return None

    async def get_broker_connection(
        self, connection_id: int, user_id: int
    ) -> Optional[BrokerConnection]:
        """Get a broker connection.

        Args:
            connection_id: Connection ID.
            user_id: User ID for authorization.

        Returns:
            BrokerConnection or None if not found/unauthorized.
        """
        stmt = select(BrokerConnection).where(
            and_(
                BrokerConnection.id == connection_id,
                BrokerConnection.user_id == user_id,
                BrokerConnection.is_active == True,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_user_connections(self, user_id: int) -> List[BrokerConnection]:
        """List all active broker connections for a user.

        Args:
            user_id: User ID.

        Returns:
            List of BrokerConnection objects.
        """
        stmt = select(BrokerConnection).where(
            and_(
                BrokerConnection.user_id == user_id,
                BrokerConnection.is_active == True,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def create_order(
        self,
        user_id: int,
        broker_connection_id: int,
        order_type: str | OrderType,
        direction: str | OrderDirection,
        entry_price: float,
        quantity: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        signal_id: Optional[int] = None,
        reason: Optional[str] = None,
    ) -> Optional[Order]:
        """Create a new order.

        Args:
            user_id: User ID.
            broker_connection_id: Broker connection to use.
            order_type: Order type (MARKET, LIMIT, STOP, etc).
            direction: BUY or SELL.
            entry_price: Entry price for limit/stop orders.
            quantity: Quantity of gold to trade.
            stop_loss: Optional stop loss price.
            take_profit: Optional take profit price.
            signal_id: Optional reference to AI signal.
            reason: Why this order was placed.

        Returns:
            Created Order or None on error.
        """
        try:
            # Handle string to enum conversion
            if isinstance(order_type, str):
                order_type = OrderType(order_type)
            if isinstance(direction, str):
                direction = OrderDirection(direction)

            order = Order(
                user_id=user_id,
                broker_connection_id=broker_connection_id,
                order_type=order_type,
                direction=direction,
                entry_price=entry_price,
                quantity=quantity,
                stop_loss=stop_loss,
                take_profit=take_profit,
                signal_id=signal_id,
                reason=reason,
                status=OrderStatus.PENDING,
                is_active=True,
            )
            self.session.add(order)
            await self.session.flush()
            logger.info(
                "Created %s order for user %s: %s %s @ %s",
                direction.value,
                user_id,
                quantity,
                "XAUUSD",
                entry_price,
            )
            return order
        except Exception as e:
            logger.error("Failed to create order: %s", e)
            await self.session.rollback()
            return None

    async def get_order(self, order_id: int, user_id: int) -> Optional[Order]:
        """Get an order by ID.

        Args:
            order_id: Order ID.
            user_id: User ID for authorization.

        Returns:
            Order or None if not found/unauthorized.
        """
        stmt = select(Order).where(
            and_(
                Order.id == order_id,
                Order.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_user_orders(
        self,
        user_id: int,
        status: Optional[OrderStatus] = None,
        limit: int = 100,
    ) -> List[Order]:
        """List orders for a user.

        Args:
            user_id: User ID.
            status: Optional status filter.
            limit: Maximum results.

        Returns:
            List of Order objects.
        """
        conditions = [Order.user_id == user_id]
        if status:
            conditions.append(Order.status == status)

        stmt = (
            select(Order)
            .where(and_(*conditions))
            .order_by(Order.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def execute_order(
        self,
        order_id: int,
        user_id: int,
        executed_price: float,
        executed_quantity: float,
        commission: float = 0.0,
        slippage: float = 0.0,
    ) -> Optional[Order]:
        """Record order execution.

        Args:
            order_id: Order ID.
            user_id: User ID for authorization.
            executed_price: Price order was executed at.
            executed_quantity: Quantity executed.
            commission: Commission charged.
            slippage: Difference from entry price.

        Returns:
            Updated Order or None on error.
        """
        try:
            order = await self.get_order(order_id, user_id)
            if not order:
                logger.warning("Order %s not found for user %s", order_id, user_id)
                return None

            # Create execution record
            execution = OrderExecution(
                order_id=order_id,
                executed_quantity=executed_quantity,
                executed_price=executed_price,
                execution_cost=executed_quantity * executed_price,
                commission=commission,
                slippage=slippage,
                execution_type="partial" if executed_quantity < order.quantity else "full",
            )
            self.session.add(execution)

            # Update order
            order.executed_price = executed_price
            order.executed_quantity = executed_quantity
            order.execution_cost = executed_quantity * executed_price
            order.commission = commission
            order.slippage = slippage
            order.status = (
                OrderStatus.CLOSED
                if executed_quantity == order.quantity
                else OrderStatus.OPEN
            )
            order.executed_at = datetime.now(timezone.utc)

            await self.session.flush()
            logger.info("Executed order %s: %s units @ %s", order_id, executed_quantity, executed_price)
            return order
        except Exception as e:
            logger.error("Failed to execute order: %s", e)
            await self.session.rollback()
            return None

    async def cancel_order(
        self,
        order_id: int,
        user_id: int,
        reason: Optional[str] = None,
    ) -> Optional[Order]:
        """Cancel a pending order.

        Args:
            order_id: Order ID.
            user_id: User ID for authorization.
            reason: Cancellation reason.

        Returns:
            Updated Order or None on error.
        """
        try:
            order = await self.get_order(order_id, user_id)
            if not order:
                logger.warning("Order %s not found for user %s", order_id, user_id)
                return None

            if order.status not in [OrderStatus.PENDING, OrderStatus.OPEN]:
                logger.warning(
                    "Cannot cancel order %s with status %s",
                    order_id,
                    order.status,
                )
                return None

            order.status = OrderStatus.CANCELLED
            order.reason = reason or "User cancelled"
            order.updated_at = datetime.now(timezone.utc)

            await self.session.flush()
            logger.info("Cancelled order %s", order_id)
            return order
        except Exception as e:
            logger.error("Failed to cancel order: %s", e)
            await self.session.rollback()
            return None

    async def get_position(self, position_id: int, user_id: int) -> Optional[Position]:
        """Get a position by ID for a given user.

        Args:
            position_id: Position ID.
            user_id: User ID for authorization.

        Returns:
            Position or None if not found.
        """
        stmt = select(Position).where(
            and_(
                Position.id == position_id,
                Position.user_id == user_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def open_position(
        self,
        user_id: int,
        broker_connection_id: int,
        order_id: int,
        direction: OrderDirection,
        entry_price: float,
        quantity: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
    ) -> Optional[Position]:
        """Open a new position from executed order.

        Args:
            user_id: User ID.
            broker_connection_id: Broker connection.
            order_id: Order that opened position.
            direction: BUY or SELL.
            entry_price: Entry price.
            quantity: Position size.
            stop_loss: Stop loss price.
            take_profit: Take profit price.

        Returns:
            Created Position or None on error.
        """
        try:
            position = Position(
                user_id=user_id,
                broker_connection_id=broker_connection_id,
                order_id=order_id,
                direction=direction,
                entry_price=entry_price,
                current_price=entry_price,
                quantity=quantity,
                stop_loss=stop_loss,
                take_profit=take_profit,
                profit_loss=0.0,
                profit_loss_percent=0.0,
                is_active=True,
                opened_at=datetime.now(timezone.utc),
            )
            self.session.add(position)
            await self.session.flush()
            logger.info(
                "Opened %s position for user %s: %s units @ %s",
                direction.value,
                user_id,
                quantity,
                entry_price,
            )
            return position
        except Exception as e:
            logger.error("Failed to open position: %s", e)
            await self.session.rollback()
            return None

    async def update_position_price(
        self,
        position_id: int,
        user_id: int,
        current_price: float,
    ) -> Optional[Position]:
        """Update position with current market price.

        Recalculates P&L.

        Args:
            position_id: Position ID.
            user_id: User ID for authorization.
            current_price: Current market price.

        Returns:
            Updated Position or None on error.
        """
        try:
            stmt = select(Position).where(
                and_(
                    Position.id == position_id,
                    Position.user_id == user_id,
                    Position.is_active == True,
                )
            )
            result = await self.session.execute(stmt)
            position = result.scalars().first()

            if not position:
                logger.warning("Position %s not found for user %s", position_id, user_id)
                return None

            position.current_price = current_price

            # Calculate P&L
            if position.direction == OrderDirection.BUY:
                price_diff = current_price - position.entry_price
            else:  # SELL
                price_diff = position.entry_price - current_price

            position.profit_loss = price_diff * position.quantity
            position.profit_loss_percent = (price_diff / position.entry_price * 100)

            await self.session.flush()
            return position
        except Exception as e:
            logger.error("Failed to update position price: %s", e)
            await self.session.rollback()
            return None

    async def close_position(
        self,
        position_id: int,
        user_id: int,
        close_price: float,
    ) -> Optional[Position]:
        """Close an open position.

        Args:
            position_id: Position ID.
            user_id: User ID for authorization.
            close_price: Price position was closed at.

        Returns:
            Updated Position or None on error.
        """
        try:
            stmt = select(Position).where(
                and_(
                    Position.id == position_id,
                    Position.user_id == user_id,
                    Position.is_active == True,
                )
            )
            result = await self.session.execute(stmt)
            position = result.scalars().first()

            if not position:
                logger.warning("Position %s not found for user %s", position_id, user_id)
                return None

            # Calculate final P&L
            if position.direction == OrderDirection.BUY:
                price_diff = close_price - position.entry_price
            else:  # SELL
                price_diff = position.entry_price - close_price

            position.profit_loss = price_diff * position.quantity
            position.profit_loss_percent = (price_diff / position.entry_price * 100)
            position.is_active = False
            position.closed_at = datetime.now(timezone.utc)

            await self.session.flush()
            logger.info("Closed position %s with P&L: %s", position_id, position.profit_loss)
            return position
        except Exception as e:
            logger.error("Failed to close position: %s", e)
            await self.session.rollback()
            return None

    async def get_user_positions(
        self,
        user_id: int,
        active_only: bool = True,
    ) -> List[Position]:
        """Get all positions for a user.

        Args:
            user_id: User ID.
            active_only: Only return active positions.

        Returns:
            List of Position objects.
        """
        conditions = [Position.user_id == user_id]
        if active_only:
            conditions.append(Position.is_active == True)

        stmt = (
            select(Position)
            .where(and_(*conditions))
            .order_by(Position.opened_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_order_statistics(self, user_id: int) -> Dict[str, Any]:
        """Calculate order statistics for a user.

        Args:
            user_id: User ID.

        Returns:
            Dictionary with statistics.
        """
        stmt = select(Order).where(Order.user_id == user_id)
        result = await self.session.execute(stmt)
        orders = result.scalars().all()

        if not orders:
            return {
                "total_orders": 0,
                "executed_orders": 0,
                "cancelled_orders": 0,
                "total_executed_cost": 0.0,
                "total_commission": 0.0,
                "avg_slippage": 0.0,
            }

        executed = [o for o in orders if o.status == OrderStatus.CLOSED]
        cancelled = [o for o in orders if o.status == OrderStatus.CANCELLED]

        total_cost = sum(o.execution_cost or 0 for o in executed)
        total_commission = sum(o.commission or 0 for o in executed)
        avg_slippage = (
            sum(o.slippage or 0 for o in executed) / len(executed)
            if executed
            else 0.0
        )

        return {
            "total_orders": len(orders),
            "executed_orders": len(executed),
            "cancelled_orders": len(cancelled),
            "pending_orders": len([o for o in orders if o.status == OrderStatus.PENDING]),
            "total_executed_cost": total_cost,
            "total_commission": total_commission,
            "avg_slippage": avg_slippage,
        }

    async def get_position_statistics(self, user_id: int) -> Dict[str, Any]:
        """Calculate position statistics for a user.

        Args:
            user_id: User ID.

        Returns:
            Dictionary with statistics.
        """
        positions = await self.get_user_positions(user_id, active_only=False)

        if not positions:
            return {
                "total_positions": 0,
                "open_positions": 0,
                "closed_positions": 0,
                "total_profit_loss": 0.0,
                "winning_positions": 0,
                "losing_positions": 0,
                "avg_profit_loss": 0.0,
            }

        open_positions = [p for p in positions if p.is_active]
        closed = [p for p in positions if not p.is_active]
        winning = [p for p in closed if p.profit_loss and p.profit_loss > 0]
        losing = [p for p in closed if p.profit_loss and p.profit_loss < 0]

        total_pnl = sum(p.profit_loss or 0 for p in closed)
        avg_pnl = total_pnl / len(closed) if closed else 0.0

        return {
            "total_positions": len(positions),
            "open_positions": len(open_positions),
            "closed_positions": len(closed),
            "total_profit_loss": total_pnl,
            "winning_positions": len(winning),
            "losing_positions": len(losing),
            "win_rate": len(winning) / len(closed) if closed else 0.0,
            "avg_profit_loss": avg_pnl,
        }
