"""ORM models for market structure analysis events.

Defines events such as Break of Structure (BOS), CHOCH, Liquidity Zones,
Order Blocks, and Fair Value Gaps. These are stored so the AI Trainer and
Reasoning Engine can reference and persist user-labeled structures.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Text, String, Float, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from models.base import Base


class StructureType(str):
    """Simple namespace for structure type strings."""


class MarketStructureEvent(Base):
    """Represents a detected market structure event.

    Attributes:
        id: Primary key
        event_type: e.g., 'BOS', 'CHOCH', 'liquidity', 'order_block', 'fvg'
        timeframe: e.g., '1m', '5m', '1h'
        start_time: Event start timestamp (for structures spanning candles)
        end_time: Optional end timestamp
        high: Optional float representing relevant high price
        low: Optional float representing relevant low price
        confidence: Optional float (0-1) indicating detection confidence
        notes: Optional JSON/text blob with details
    """
    __tablename__ = "market_structure_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    high: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    low: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationship to candlesticks if needed in future
    # candlestick_id: Mapped[Optional[int]] = mapped_column(ForeignKey("candlesticks.id"), nullable=True)
    # candlestick = relationship("Candlestick")


class LiquidityZone(Base):
    """Represents a liquidity area (buy/sell clusters).

    Stores zone bounds and optional strength metrics.
    """
    __tablename__ = "liquidity_zones"

    id: Mapped[int] = mapped_column(primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False)
    top: Mapped[float] = mapped_column(Float, nullable=False)
    bottom: Mapped[float] = mapped_column(Float, nullable=False)
    strength: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class OrderBlock(Base):
    """Represents a potential order block identified in price action."""
    __tablename__ = "order_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False)
    top: Mapped[float] = mapped_column(Float, nullable=False)
    bottom: Mapped[float] = mapped_column(Float, nullable=False)
    bullish: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class FairValueGap(Base):
    """Represents a fair value gap (FVG) between candles."""
    __tablename__ = "fair_value_gaps"

    id: Mapped[int] = mapped_column(primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    top: Mapped[float] = mapped_column(Float, nullable=False)
    bottom: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
