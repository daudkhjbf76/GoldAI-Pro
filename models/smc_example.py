"""ORM model for storing user-labeled SMC examples.

These examples are used by the AI Trainer to learn user rules and labels.
Each example optionally references a candlestick and stores a label set by the user.
Supports tagging and versioning for trainer workflows.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, Integer, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from models.base import Base


class SMCExample(Base):
    """Represents a user-labeled example for Smart Money Concepts training.

    Responsibilities:
        - Store user-provided labels for candles/price-action
        - Track tags for categorization
        - Support simple versioning (each new version is a new row linked by parent_id)

    Attributes:
        id: primary key
        user_id: optional reference to user who labeled the example
        candlestick_id: optional reference to a Candlestick (if applicable)
        timeframe: timeframe string (e.g., '5m')
        label: the user label, e.g., 'BOS', 'FAKE_BOS', 'LIQUIDITY', 'VALID_ENTRY'
        notes: optional free text notes provided by user
        tags: optional comma-separated tags
        version: integer version counter (starts at 1)
        parent_id: optional reference to previous version's example id
        version_notes: optional notes for version change
        created_at: timestamp when example was created
        updated_at: timestamp of last update
    """

    __tablename__ = "smc_examples"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    candlestick_id: Mapped[Optional[int]] = mapped_column(ForeignKey("candlesticks.id"), nullable=True)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tags: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # comma-separated tags
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("smc_examples.id"), nullable=True)
    version_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), server_onupdate=func.now())

    # relationships
    user = relationship("User")
    candlestick = relationship("Candlestick")
    parent = relationship("SMCExample", remote_side=[id], backref="children", uselist=False)
