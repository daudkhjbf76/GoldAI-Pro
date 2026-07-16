"""Trading service to connect validated signals with broker execution flows.

This module provides a bridging service between AI-generated trading signals and
broker order/position management. It keeps signal semantics separate from broker
order lifecycle operations while ensuring user rules and validation are respected
before placing live simulated or real orders.
"""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from models.broker import OrderStatus, OrderDirection, Position
from models.signal import SignalType, SignalStatus
from services.broker_service import BrokerService
from services.signal_service import SignalService
from config.settings import settings
from sqlalchemy import select
from models.user import User

logger = logging.getLogger(__name__)


class TradingService:
    """Service that coordinates signals and broker execution workflows."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize the trading service with a database session.

        Args:
            session: Async SQLAlchemy session.
        """
        self.session = session
        self.signal_service = SignalService(session)
        self.broker_service = BrokerService(session)

    async def place_order_for_signal(
        self,
        signal_id: int,
        user_id: int,
        broker_connection_id: int,
        quantity: float,
        order_type: str = "market",
        entry_price: Optional[float] = None,
        reason: Optional[str] = None,
        pass_rate_threshold: Optional[float] = None,
    ):
        """Place a broker order for a validated AI signal.

        Args:
            signal_id: ID of the trading signal to execute.
            user_id: ID of the user placing the order.
            broker_connection_id: Broker connection to use.
            quantity: Quantity of XAUUSD to trade.
            order_type: Broker order type.
            entry_price: Optional entry price override.
            reason: Optional textual reason for the order.

        Returns:
            Persisted Order object or None on failure.
        """
        if quantity <= 0:
            logger.warning("Invalid quantity for signal order placement: %s", quantity)
            return None

        signal = await self.signal_service.get_signal(signal_id, user_id)
        if not signal:
            logger.warning("Signal %s not found for user %s", signal_id, user_id)
            return None

        if signal.status != SignalStatus.PENDING:
            logger.warning(
                "Cannot place order for signal %s with status %s",
                signal_id,
                signal.status,
            )
            return None

        validation = await self.signal_service.validate_signal(signal.id, user_id)
        if validation.get("error"):
            logger.warning("Signal validation failed for signal %s: %s", signal_id, validation.get("error"))
            return None

        # Determine required pass rate: explicit override -> user's preference -> app default
        if pass_rate_threshold is not None:
            required_pass_rate = pass_rate_threshold
        else:
            # Try to load user's saved preference
            try:
                stmt = select(User).where(User.id == user_id)
                result = await self.session.execute(stmt)
                user = result.scalar_one_or_none()
                if user and hasattr(user, "signal_pass_rate_threshold"):
                    required_pass_rate = float(user.signal_pass_rate_threshold)
                else:
                    required_pass_rate = settings.SIGNAL_MIN_PASS_RATE
            except Exception:
                required_pass_rate = settings.SIGNAL_MIN_PASS_RATE

        if validation.get("total_rules", 0) > 0 and validation.get("pass_rate", 0.0) < required_pass_rate:
            logger.warning(
                "Signal %s failed rule validation with pass_rate %s (required %s)",
                signal_id,
                validation.get("pass_rate"),
                required_pass_rate,
            )
            return None

        order_entry_price = entry_price if entry_price is not None else signal.entry_price
        direction = OrderDirection.BUY if signal.signal_type == SignalType.BUY else OrderDirection.SELL
        order_reason = reason or f"Order placed from signal {signal_id}"

        order = await self.broker_service.create_order(
            user_id=user_id,
            broker_connection_id=broker_connection_id,
            order_type=order_type,
            direction=direction,
            entry_price=order_entry_price,
            quantity=quantity,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            signal_id=signal.id,
            reason=order_reason,
        )

        if not order:
            logger.error("Failed to create broker order for signal %s", signal_id)
            return None

        return order

    async def auto_place_order_for_signal(
        self,
        signal_id: int,
        user_id: int,
        broker_connection_id: int,
        quantity: float | None = None,
        risk_percent: float | None = None,
        account_balance: float | None = None,
        confidence_threshold: float = 75.0,
        order_type: str = "market",
        entry_price: float | None = None,
        reason: str | None = None,
        pass_rate_threshold: float | None = None,
    ):
        """Automatically place an order for a signal when it meets confidence and validation thresholds.

        This helper supports two sizing modes:
        - explicit quantity: caller provides quantity
        - risk-based sizing: caller provides risk_percent and account_balance. Quantity is
          calculated as: risk_amount / stop_distance, where risk_amount = account_balance * (risk_percent/100)

        Args:
            signal_id: ID of the trading signal.
            user_id: ID of the user.
            broker_connection_id: Broker connection to use.
            quantity: Explicit quantity to place. If provided, used directly.
            risk_percent: Percent of account to risk (e.g., 1.0 for 1%). Required if quantity not provided.
            account_balance: Account balance to compute risk_amount. Required if quantity not provided.
            confidence_threshold: Minimum confidence_score required to auto-place.
            order_type: Broker order type.
            entry_price: Optional override entry price.
            reason: Optional textual reason.

        Returns:
            Created Order or None on failure.
        """
        # Fetch signal and validate
        signal = await self.signal_service.get_signal(signal_id, user_id)
        if not signal:
            logger.warning("Signal %s not found for user %s", signal_id, user_id)
            return None

        # Check confidence threshold
        if signal.confidence_score < confidence_threshold:
            logger.info(
                "Signal %s confidence %s below threshold %s", signal_id, signal.confidence_score, confidence_threshold
            )
            return None

        # Validate rules
        validation = await self.signal_service.validate_signal(signal.id, user_id)
        if validation.get("error"):
            logger.warning("Signal validation failed for signal %s: %s", signal_id, validation.get("error"))
            return None

        # Determine required pass rate: explicit override -> user's preference -> app default
        if pass_rate_threshold is not None:
            required_pass_rate = pass_rate_threshold
        else:
            try:
                stmt = select(User).where(User.id == user_id)
                result = await self.session.execute(stmt)
                user = result.scalar_one_or_none()
                if user and hasattr(user, "signal_pass_rate_threshold"):
                    required_pass_rate = float(user.signal_pass_rate_threshold)
                else:
                    required_pass_rate = settings.SIGNAL_MIN_PASS_RATE
            except Exception:
                required_pass_rate = settings.SIGNAL_MIN_PASS_RATE

        if validation.get("total_rules", 0) > 0 and validation.get("pass_rate", 0.0) < required_pass_rate:
            logger.warning(
                "Signal %s failed rule validation with pass_rate %s (required %s)",
                signal_id,
                validation.get("pass_rate"),
                required_pass_rate,
            )
            return None

        # Determine quantity
        final_quantity: float | None = None
        if quantity is not None:
            final_quantity = quantity
        else:
            # Need risk_percent and account_balance
            if risk_percent is None or account_balance is None:
                logger.warning(
                    "Either explicit quantity or both risk_percent and account_balance must be provided"
                )
                return None

            # Compute risk amount
            risk_amount = account_balance * (risk_percent / 100.0)
            stop_price = signal.stop_loss
            entry = entry_price if entry_price is not None else signal.entry_price
            stop_distance = abs(entry - stop_price)
            if stop_distance <= 0:
                logger.warning("Invalid stop distance for signal %s: entry=%s stop=%s", signal_id, entry, stop_price)
                return None

            # quantity as units of XAU (simple calculation; no margin/leverage considered)
            final_quantity = risk_amount / stop_distance
            if final_quantity <= 0:
                logger.warning("Computed non-positive quantity for signal %s: %s", signal_id, final_quantity)
                return None

        # Place order using existing flow
        order = await self.place_order_for_signal(
            signal_id=signal_id,
            user_id=user_id,
            broker_connection_id=broker_connection_id,
            quantity=final_quantity,
            order_type=order_type,
            entry_price=entry_price,
            reason=reason,
        )

        return order

    async def execute_signal_order(
        self,
        order_id: int,
        user_id: int,
        executed_price: float,
        executed_quantity: float,
        commission: float = 0.0,
        slippage: float = 0.0,
    ):
        """Execute an existing order and update the related signal and position.

        Args:
            order_id: ID of the order to execute.
            user_id: ID of the user executing the order.
            executed_price: Price at which the order executed.
            executed_quantity: Quantity executed.
            commission: Commission charged on execution.
            slippage: Slippage amount.

        Returns:
            Updated Order object or None if execution fails.
        """
        order = await self.broker_service.execute_order(
            order_id=order_id,
            user_id=user_id,
            executed_price=executed_price,
            executed_quantity=executed_quantity,
            commission=commission,
            slippage=slippage,
        )
        if not order:
            return None

        if order.signal_id:
            signal = await self.signal_service.get_signal(order.signal_id, user_id)
            if signal:
                await self.signal_service.update_signal_status(
                    signal_id=signal.id,
                    user_id=user_id,
                    status=SignalStatus.TRIGGERED,
                )

        if order.status == OrderStatus.CLOSED and order.executed_price is not None and order.executed_quantity is not None:
            await self.broker_service.open_position(
                user_id=user_id,
                broker_connection_id=order.broker_connection_id,
                order_id=order.id,
                direction=order.direction,
                entry_price=order.executed_price,
                quantity=order.executed_quantity,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
            )

        return order

    async def close_signal_position(
        self,
        signal_id: int,
        position_id: int,
        user_id: int,
        close_price: float,
        notes: Optional[str] = None,
    ) -> Optional[Position]:
        """Close an active position linked to a trading signal."""
        position = await self.broker_service.get_position(position_id, user_id)
        if not position:
            logger.warning("Position %s not found for user %s", position_id, user_id)
            return None

        if not position.is_active:
            logger.warning("Position %s is already closed", position_id)
            return None

        if position.order_id is None:
            logger.warning("Position %s does not have an associated order", position_id)
            return None

        order = await self.broker_service.get_order(position.order_id, user_id)
        if not order or order.signal_id != signal_id:
            logger.warning(
                "Position %s order does not match signal %s",
                position_id,
                signal_id,
            )
            return None

        closed_position = await self.broker_service.close_position(position_id, user_id, close_price)
        if not closed_position:
            return None

        signal = await self.signal_service.update_signal_status(signal_id, user_id, SignalStatus.CLOSED)
        if signal:
            await self.signal_service.record_execution(
                signal_id=signal_id,
                user_id=user_id,
                order_id=order.id,
                filled_price=close_price,
                filled_quantity=closed_position.quantity,
                pnl=closed_position.profit_loss,
                notes=notes or "Position closed from signal",
            )

        return closed_position
