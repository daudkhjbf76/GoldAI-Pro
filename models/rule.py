"""Rule engine models for storing user-defined trading rules.

This module defines ORM models for:
- TradingRule: Individual trading rules created by users
- RuleCondition: Conditions that must be met for a rule to trigger
- RuleAction: Actions to take when a rule is triggered
- RuleExecution: History of rule executions and outcomes
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import (
    ForeignKey,
    Index,
    Text,
    DateTime,
    Float,
    Boolean,
    func,
    Enum as SQLEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class RuleType(str, Enum):
    """Types of trading rules."""

    ENTRY = "entry"  # Entry signal rules
    EXIT = "exit"  # Exit/take profit rules
    STOP_LOSS = "stop_loss"  # Stop loss rules
    POSITION_MANAGEMENT = "position_management"  # Position sizing, max trades, etc
    MARKET_FILTER = "market_filter"  # Market conditions to avoid
    GENERAL = "general"  # General guidelines


class RuleStatus(str, Enum):
    """Status of a rule."""

    ACTIVE = "active"  # Rule is active and used in decision making
    INACTIVE = "inactive"  # Rule exists but not used
    DRAFT = "draft"  # Rule is under development


class OperatorType(str, Enum):
    """Operators for rule conditions."""

    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    GREATER_EQUAL = "greater_equal"
    LESS_EQUAL = "less_equal"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    IN_LIST = "in_list"
    NOT_IN_LIST = "not_in_list"


class TradingRule(Base):
    """User-defined trading rule that constrains AI decision making.

    Each rule represents a constraint or guideline the AI should follow
    when making trading decisions. Rules can be combined to create
    complex trading strategies.
    """

    __tablename__ = "trading_rules"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rule_type: Mapped[RuleType] = mapped_column(default=RuleType.GENERAL)
    status: Mapped[RuleStatus] = mapped_column(default=RuleStatus.ACTIVE, index=True)
    
    # Rule definition
    condition_logic: Mapped[str] = mapped_column(
        default="AND",
    )  # AND or OR for combining conditions
    priority: Mapped[int] = mapped_column(default=0)  # 0 = lowest, higher = higher priority
    
    # Metadata
    is_enabled: Mapped[bool] = mapped_column(default=True, index=True)
    execution_count: Mapped[int] = mapped_column(default=0)
    success_count: Mapped[int] = mapped_column(default=0)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="trading_rules")
    conditions: Mapped[list["RuleCondition"]] = relationship(
        "RuleCondition",
        back_populates="rule",
        cascade="all, delete-orphan",
    )
    actions: Mapped[list["RuleAction"]] = relationship(
        "RuleAction",
        back_populates="rule",
        cascade="all, delete-orphan",
    )
    executions: Mapped[list["RuleExecution"]] = relationship(
        "RuleExecution",
        back_populates="rule",
        cascade="all, delete-orphan",
    )

    # Composite index for efficient user rule lookup
    __table_args__ = (
        Index("idx_user_rule_type_active", "user_id", "rule_type", "is_enabled"),
        Index("idx_user_status", "user_id", "status"),
    )

    def __repr__(self) -> str:
        """Return a string representation of the TradingRule instance."""
        return (
            f"<TradingRule id={self.id} user_id={self.user_id} name={self.name} "
            f"type={self.rule_type} status={self.status}>"
        )


class RuleCondition(Base):
    """A condition that must be met for a rule to apply.

    Rules can have multiple conditions combined with AND/OR logic.
    Examples: price > 1.2000, RSI < 30, trend is bullish
    """

    __tablename__ = "rule_conditions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("trading_rules.id"), index=True)
    
    # Condition definition
    field_name: Mapped[str] = mapped_column(nullable=False)  # e.g., "price", "rsi", "trend"
    operator: Mapped[OperatorType] = mapped_column(default=OperatorType.EQUALS)
    value: Mapped[str] = mapped_column(Text, nullable=False)  # Stored as string, type depends on field
    
    # Metadata
    order: Mapped[int] = mapped_column(default=0)  # For ordering conditions
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # Relationships
    rule: Mapped["TradingRule"] = relationship("TradingRule", back_populates="conditions")

    def __repr__(self) -> str:
        """Return a string representation of the RuleCondition instance."""
        return (
            f"<RuleCondition id={self.id} rule_id={self.rule_id} "
            f"field={self.field_name} operator={self.operator}>"
        )


class RuleAction(Base):
    """An action to take when a rule is triggered.

    Actions define what the AI should do when all rule conditions are met.
    Examples: "generate BUY signal", "increase position size", "check for confirmation"
    """

    __tablename__ = "rule_actions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("trading_rules.id"), index=True)
    
    # Action definition
    action_type: Mapped[str] = mapped_column(nullable=False)  # e.g., "signal", "check", "skip"
    description: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Metadata
    priority: Mapped[int] = mapped_column(default=0)
    order: Mapped[int] = mapped_column(default=0)  # For ordering actions
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # Relationships
    rule: Mapped["TradingRule"] = relationship("TradingRule", back_populates="actions")

    def __repr__(self) -> str:
        """Return a string representation of the RuleAction instance."""
        return (
            f"<RuleAction id={self.id} rule_id={self.rule_id} "
            f"type={self.action_type} priority={self.priority}>"
        )


class RuleExecution(Base):
    """History of when a rule was executed and its outcome.

    Tracks rule executions for debugging, validation, and learning.
    """

    __tablename__ = "rule_executions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("trading_rules.id"), index=True)
    
    # Execution context
    chat_id: Mapped[Optional[int]] = mapped_column(ForeignKey("chats.id"), nullable=True, index=True)
    signal_context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON context when rule fired
    
    # Execution outcome
    was_triggered: Mapped[bool] = mapped_column(default=False)  # Did conditions match?
    conditions_met: Mapped[int] = mapped_column(default=0)  # How many conditions were satisfied
    total_conditions: Mapped[int] = mapped_column(default=0)  # Total conditions in rule
    
    # Result
    result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Execution result/output
    success: Mapped[bool] = mapped_column(default=False)  # Did execution succeed?
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )

    # Relationships
    rule: Mapped["TradingRule"] = relationship("TradingRule", back_populates="executions")
    chat: Mapped[Optional["Chat"]] = relationship("Chat")

    def __repr__(self) -> str:
        """Return a string representation of the RuleExecution instance."""
        return (
            f"<RuleExecution id={self.id} rule_id={self.rule_id} "
            f"triggered={self.was_triggered} success={self.success}>"
        )
