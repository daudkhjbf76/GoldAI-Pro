"""ORM models for broker integration and order management.

Models for:
- Broker connections and API credentials
- Orders (BUY/SELL)
- Positions
- Execution history
"""

from datetime import datetime
from typing import Optional, List
from enum import Enum

from sqlalchemy import (
    String,
    Float,
    Integer,
    DateTime,
    Boolean,
    Enum as SQLEnum,
    ForeignKey,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class BrokerType(str, Enum):
    """Supported broker platforms."""
    OANDA = "oanda"
    METATRADER = "metatrader"
    INTERACTIVE_BROKERS = "interactive_brokers"
    SIMULATED = "simulated"


class OrderType(str, Enum):
    """Order types."""
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderDirection(str, Enum):
    """Order direction."""
    BUY = "buy"
    SELL = "sell"


class OrderStatus(str, Enum):
    """Order lifecycle status."""
    PENDING = "pending"  # Created, awaiting execution
    OPEN = "open"  # Partially or fully executed
    CLOSED = "closed"  # Fully executed
    CANCELLED = "cancelled"  # User cancelled
    REJECTED = "rejected"  # Broker rejected
    EXPIRED = "expired"  # Time-based expiry


class BrokerConnection(Base):
    """Broker API connection configuration.

    Stores encrypted API credentials and connection metadata.
    One connection per broker per user.
    """
    __tablename__ = "broker_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    broker_type: Mapped[BrokerType] = mapped_column(SQLEnum(BrokerType))
    connection_name: Mapped[str] = mapped_column(String(128))
    api_key: Mapped[str] = mapped_column(String(256))  # Encrypted
    api_secret: Mapped[str] = mapped_column(String(256))  # Encrypted
    account_id: Mapped[str] = mapped_column(String(128))
    account_type: Mapped[str] = mapped_column(String(32), default="demo")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_sync: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", back_populates="broker_connections")
    orders: Mapped[List["Order"]] = relationship(back_populates="broker_connection", cascade="all, delete-orphan")
    positions: Mapped[List["Position"]] = relationship(back_populates="broker_connection", cascade="all, delete-orphan")


class Order(Base):
    """Trading order to be executed on broker.

    Tracks order lifecycle from creation through execution/cancellation.
    """
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    broker_connection_id: Mapped[int] = mapped_column(ForeignKey("broker_connections.id"))
    broker_order_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    signal_id: Mapped[Optional[int]] = mapped_column(ForeignKey("trading_signals.id"), nullable=True)
    order_type: Mapped[OrderType] = mapped_column(SQLEnum(OrderType))
    direction: Mapped[OrderDirection] = mapped_column(SQLEnum(OrderDirection))
    symbol: Mapped[str] = mapped_column(String(32), default="XAUUSD")
    entry_price: Mapped[float] = mapped_column(Float)
    quantity: Mapped[float] = mapped_column(Float)
    stop_loss: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    take_profit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[OrderStatus] = mapped_column(SQLEnum(OrderStatus), default=OrderStatus.PENDING)
    executed_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    executed_quantity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    execution_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # executed_quantity * executed_price
    commission: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    slippage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # executed_price - entry_price for market orders
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Relationships
    user = relationship("User", back_populates="orders")
    broker_connection = relationship("BrokerConnection", back_populates="orders")
    executions: Mapped[List["OrderExecution"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderExecution(Base):
    """Partial or full execution of an order.

    An order may be filled in multiple executions.
    """
    __tablename__ = "order_executions"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    executed_quantity: Mapped[float] = mapped_column(Float)
    executed_price: Mapped[float] = mapped_column(Float)
    execution_cost: Mapped[float] = mapped_column(Float)  # quantity * price
    commission: Mapped[float] = mapped_column(Float, default=0.0)
    slippage: Mapped[float] = mapped_column(Float, default=0.0)  # executed_price - order_entry_price
    execution_type: Mapped[str] = mapped_column(String(32))  # "partial" or "full"
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationship
    order = relationship("Order", back_populates="executions")


class Position(Base):
    """Open trading position on broker.

    Tracks active positions with current P&L and metrics.
    """
    __tablename__ = "positions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    broker_connection_id: Mapped[int] = mapped_column(ForeignKey("broker_connections.id"))
    broker_position_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orders.id"), nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), default="XAUUSD")
    direction: Mapped[OrderDirection] = mapped_column(SQLEnum(OrderDirection))
    entry_price: Mapped[float] = mapped_column(Float)
    current_price: Mapped[float] = mapped_column(Float)
    quantity: Mapped[float] = mapped_column(Float)
    stop_loss: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    take_profit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    profit_loss: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # Current unrealized P&L
    profit_loss_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # P&L percentage
    commission: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    margin_required: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", back_populates="positions")
    broker_connection = relationship("BrokerConnection", back_populates="positions")


# Add relationships to User model
from models.user import User
User.broker_connections = relationship("BrokerConnection", back_populates="user")
User.orders = relationship("Order", back_populates="user")
User.positions = relationship("Position", back_populates="user")

