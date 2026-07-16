"""User ORM model for authentication and user management in GoldAI."""
from datetime import datetime
from typing import Optional

from sqlalchemy import String, DateTime, Boolean, func, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from config.settings import settings

from models.base import Base


class User(Base):
    """User model representing a GoldAI application user.

    Stores user account information including email, hashed password,
    and administrative status. All passwords are hashed with bcrypt
    and are never stored in plain text.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Per-user preferences
    # Minimum rule pass rate required to allow signal-based order placement (0-100)
    signal_pass_rate_threshold: Mapped[float] = mapped_column(Float, default=settings.SIGNAL_MIN_PASS_RATE)

    # Relationships
    memories: Mapped[list["ConversationMemory"]] = relationship(
        "ConversationMemory",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    memory_contexts: Mapped[list["MemoryContext"]] = relationship(
        "MemoryContext",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    trading_rules: Mapped[list["TradingRule"]] = relationship(
        "TradingRule",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    signals: Mapped[list["TradingSignal"]] = relationship(
        "TradingSignal",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        """Return a string representation of the User instance."""
        return f"<User id={self.id} email={self.email} active={self.is_active}>"
