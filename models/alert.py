"""Alert models for persisting notification activity."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class AlertLog(Base):
    """Records alert delivery attempts and their outcome."""

    __tablename__ = "alert_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    target: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    subject: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User")

    def __repr__(self) -> str:
        """Return a string representation of the AlertLog."""
        return (
            f"<AlertLog id={self.id} channel={self.channel} target={self.target} "
            f"status={self.status} created_at={self.created_at}>"
        )


class AlertRule(Base):
    """User-configurable alert rule defining when and how to send alerts.

    Simple rule engine: matches on signal attributes (confidence >= threshold,
    pass_rate >= threshold) or scheduled time. Stored rules can be triggered
    manually or by a scheduler.
    """

    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True)
    min_confidence: Mapped[Optional[float]] = mapped_column(nullable=True)
    min_pass_rate: Mapped[Optional[float]] = mapped_column(nullable=True)
    schedule_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User")

    def __repr__(self) -> str:
        """Return a string representation of the AlertRule."""
        return f"<AlertRule id={self.id} user_id={self.user_id} name={self.name} channel={self.channel} enabled={self.enabled}>"
