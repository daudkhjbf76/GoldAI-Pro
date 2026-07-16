"""Alert delivery tracking model for audit and retry logic."""
from __future__ import annotations

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship

from database.base import Base


class AlertDelivery(Base):
    """Track individual alert delivery attempts for audit and retry.
    
    Attributes:
        id: primary key
        alert_rule_id: FK to AlertRule
        status: delivery status (pending, sent, failed, retried, delivered)
        channel: delivery channel (telegram, email, push, webhook)
        message: the alert message content
        recipient: target recipient email/phone/chat_id/webhook
        attempt_count: number of delivery attempts
        last_error: last error message on failure
        sent_at: timestamp when alert was sent
        created_at: created timestamp
        updated_at: last updated timestamp
    """
    __tablename__ = "alert_deliveries"

    id = Column(Integer, primary_key=True, index=True)
    alert_rule_id = Column(Integer, ForeignKey("alert_rules.id"), nullable=False, index=True)
    status = Column(String(50), default="pending", index=True)  # pending, sent, failed, retried, delivered
    channel = Column(String(50), nullable=False)  # telegram, email, push, webhook
    message = Column(Text, nullable=False)
    recipient = Column(String(255), nullable=True)
    attempt_count = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    alert_rule = relationship("AlertRule", back_populates="deliveries")

    def __repr__(self) -> str:
        """Return string representation."""
        return f"<AlertDelivery id={self.id} rule={self.alert_rule_id} status={self.status} channel={self.channel}>"
