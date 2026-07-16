"""Pydantic schemas for signal API endpoints.

Defines request/response models for signal management API with proper validation.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from models.signal import SignalType, SignalStatus, SignalConfidence


# Signal Validation Schemas
class SignalValidationResponse(BaseModel):
    """Response model for signal validation results."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    signal_id: int
    rule_id: Optional[int]
    rule_name: str
    passed: bool
    message: str
    impact_on_confidence: float
    created_at: datetime


# Signal Execution Schemas
class SignalExecutionCreate(BaseModel):
    """Request model for recording signal execution."""

    filled_price: Optional[float] = None
    filled_quantity: Optional[float] = None
    pnl: Optional[float] = None
    notes: Optional[str] = None


class SignalExecutionResponse(BaseModel):
    """Response model for signal execution."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    signal_id: int
    order_id: Optional[str]
    filled_price: Optional[float]
    filled_quantity: Optional[float]
    pnl: Optional[float]
    pnl_percent: Optional[float]
    was_profitable: Optional[bool]
    notes: Optional[str]
    executed_at: datetime
    closed_at: Optional[datetime]


class SignalPositionCloseRequest(BaseModel):
    """Schema for closing a position linked to a signal."""

    close_price: float = Field(..., description="Price at which to close the position")
    notes: Optional[str] = Field(None, description="Optional notes about the close event")


# Trading Signal Schemas
class TradingSignalCreate(BaseModel):
    """Request model for creating a trading signal."""

    signal_type: SignalType
    entry_price: float = Field(..., gt=0)
    stop_loss: float = Field(..., gt=0)
    take_profit: float = Field(..., gt=0)
    confidence_score: float = Field(..., ge=0, le=100)
    reasoning: str = Field(..., min_length=10, max_length=2000)
    market_structure: Optional[str] = Field(None, max_length=1000)
    chat_id: Optional[int] = None


class TradingSignalUpdate(BaseModel):
    """Request model for updating a trading signal."""

    status: Optional[SignalStatus] = None
    confidence_score: Optional[float] = Field(None, ge=0, le=100)
    reasoning: Optional[str] = Field(None, min_length=10, max_length=2000)


class TradingSignalResponse(BaseModel):
    """Response model for a trading signal."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    chat_id: Optional[int]
    signal_type: str
    status: str
    entry_price: float
    stop_loss: float
    take_profit: float
    risk_reward_ratio: float
    confidence_score: float
    confidence_level: str
    reasoning: str
    market_structure: Optional[str]
    rules_satisfied: int
    total_rules_checked: int
    is_active: bool
    generated_at: datetime
    triggered_at: Optional[datetime]
    closed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class TradingSignalDetailResponse(TradingSignalResponse):
    """Detailed response with validations and executions."""

    validations: list[SignalValidationResponse] = []
    executions: list[SignalExecutionResponse] = []


# Signal Statistics
class SignalStatsResponse(BaseModel):
    """Response model for signal statistics."""

    total_signals: int
    buy_signals: int
    sell_signals: int
    triggered_signals: int
    pending_signals: int
    average_confidence: float
    average_risk_reward_ratio: float
    total_executions: int
    profitable_executions: int
    losing_executions: int
    win_rate: float
    total_pnl: float
    average_pnl: float
    average_pnl_percent: float


# List Response Schemas
class SignalListResponse(BaseModel):
    """Response model for listing signals."""

    signals: list[TradingSignalResponse]
    total: int
    limit: int
    offset: int


class SignalDashboardHistoryResponse(BaseModel):
    """Response model for dashboard history and summary."""

    model_config = ConfigDict(from_attributes=True)

    summary: SignalStatsResponse
    history: list[TradingSignalDetailResponse]
    total: int
    limit: int
    offset: int


class SignalValidationResultResponse(BaseModel):
    """Response model for signal validation results."""

    signal_id: int
    rules_passed: int
    total_rules: int
    pass_rate: float


class AutoPlaceRequest(BaseModel):
    """Request model for auto-placing an order from a validated signal.

    Either quantity must be provided, or both risk_percent and account_balance must be provided
    to compute the position size.
    """

    broker_connection_id: int
    # Explicit quantity in XAU units (ounces). If provided, used directly.
    quantity: Optional[float] = Field(None, gt=0)
    # Risk-based sizing: percentage of account to risk (e.g., 1.0 for 1%)
    risk_percent: Optional[float] = Field(None, gt=0)
    # Account balance used to compute risk_amount (required when using risk_percent)
    account_balance: Optional[float] = Field(None, gt=0)
    # Minimum confidence required to auto-place
    confidence_threshold: Optional[float] = Field(75.0, ge=0, le=100)
    order_type: str = Field("market")
    entry_price: Optional[float] = None
    reason: Optional[str] = None
    # Optional override for minimum rule pass rate required to allow placement (0-100). If omitted, app default used.
    pass_rate_threshold: Optional[float] = Field(None, ge=0, le=100)
