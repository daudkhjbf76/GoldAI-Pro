"""Market data models for XAUUSD trading.

This module defines ORM models for:
- MarketPrice: Real-time market price data
- Candlestick: OHLCV candlestick data for various timeframes
- MarketUpdate: Market event/update tracking
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import (
    ForeignKey,
    Index,
    DateTime,
    Float,
    String,
    Integer,
    func,
    Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class Timeframe(str, Enum):
    """Candlestick timeframes."""

    M1 = "1m"  # 1 minute
    M5 = "5m"  # 5 minutes
    M15 = "15m"  # 15 minutes
    H1 = "1h"  # 1 hour
    H4 = "4h"  # 4 hours
    D1 = "1d"  # 1 day
    W1 = "1w"  # 1 week


class PriceSource(str, Enum):
    """Source of market price data."""

    LIVE = "live"  # Real-time feed
    HISTORICAL = "historical"  # Historical data
    SIMULATED = "simulated"  # Backtesting data


class MarketPrice(Base):
    """Current and historical market price for XAUUSD.

    Stores price snapshots with bid/ask/mid levels.
    """

    __tablename__ = "market_prices"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    
    # Price levels
    bid: Mapped[float]  # Bid price
    ask: Mapped[float]  # Ask price
    mid: Mapped[float]  # Mid price (bid + ask) / 2
    
    # Volume info
    bid_volume: Mapped[Optional[float]] = mapped_column(nullable=True)  # Bid side volume
    ask_volume: Mapped[Optional[float]] = mapped_column(nullable=True)  # Ask side volume
    
    # Metadata
    source: Mapped[PriceSource] = mapped_column(default=PriceSource.LIVE)
    
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # Composite index for efficient queries
    __table_args__ = (
        Index("idx_price_recorded_at", "recorded_at"),
        Index("idx_price_source", "source"),
    )

    def __repr__(self) -> str:
        """Return a string representation of the MarketPrice instance."""
        return (
            f"<MarketPrice bid={self.bid} ask={self.ask} mid={self.mid} "
            f"recorded_at={self.recorded_at}>"
        )


class Candlestick(Base):
    """OHLCV candlestick data for XAUUSD at various timeframes.

    Stores open, high, low, close, volume for each candlestick.
    """

    __tablename__ = "candlesticks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    
    # Candlestick definition
    timeframe: Mapped[Timeframe] = mapped_column(index=True)
    
    # OHLCV data
    open_price: Mapped[float]
    high_price: Mapped[float]
    low_price: Mapped[float]
    close_price: Mapped[float]
    volume: Mapped[Optional[float]] = mapped_column(nullable=True)  # Trading volume
    
    # Additional metrics
    pip_range: Mapped[Optional[float]] = mapped_column(nullable=True)  # High - Low
    body_size: Mapped[Optional[float]] = mapped_column(nullable=True)  # |Close - Open|
    upper_wick: Mapped[Optional[float]] = mapped_column(nullable=True)  # High - Open/Close
    lower_wick: Mapped[Optional[float]] = mapped_column(nullable=True)  # Open/Close - Low
    
    # Timestamps
    candle_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )  # Start time of candle
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )  # When data was recorded
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # Composite indexes for efficient queries
    __table_args__ = (
        Index("idx_candle_timeframe_time", "timeframe", "candle_time"),
        Index("idx_candle_recorded", "recorded_at", "timeframe"),
    )

    def __repr__(self) -> str:
        """Return a string representation of the Candlestick instance."""
        return (
            f"<Candlestick {self.timeframe} O={self.open_price} "
            f"H={self.high_price} L={self.low_price} C={self.close_price} "
            f"time={self.candle_time}>"
        )


class MarketUpdate(Base):
    """Market event or update for tracking significant price movements.

    Records market events like gap opens, spike highs/lows, or significant
    price movements for analysis and training.
    """

    __tablename__ = "market_updates"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    
    # Update details
    event_type: Mapped[str] = mapped_column(nullable=False)  # e.g., "gap_open", "spike_high"
    description: Mapped[str] = mapped_column(nullable=False)
    
    # Price context
    price_at_event: Mapped[float]
    reference_price: Mapped[float]  # Previous price for comparison
    price_change: Mapped[float]  # Change from reference
    price_change_percent: Mapped[float]  # Percentage change
    
    # Severity (e.g., how unusual/significant)
    severity: Mapped[int] = mapped_column(default=5)  # 1-10 scale
    
    # Metadata
    related_candlestick_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("candlesticks.id"),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(nullable=True)
    
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # Relationships
    candlestick: Mapped[Optional["Candlestick"]] = relationship("Candlestick")

    # Composite index for event lookup
    __table_args__ = (
        Index("idx_update_event_type", "event_type", "occurred_at"),
        Index("idx_update_occurred", "occurred_at"),
    )

    def __repr__(self) -> str:
        """Return a string representation of the MarketUpdate instance."""
        return (
            f"<MarketUpdate type={self.event_type} price={self.price_at_event} "
            f"change={self.price_change_percent}% severity={self.severity}>"
        )
