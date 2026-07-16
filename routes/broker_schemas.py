"""Pydantic schemas for broker API endpoints.

Validates request/response data for broker operations.
"""

from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, Field


class BrokerConnectionCreate(BaseModel):
    """Schema for creating broker connection."""
    broker_type: str = Field(..., description="Broker type: oanda, metatrader, etc")
    connection_name: str = Field(..., description="Human-readable name")
    api_key: str = Field(..., description="Broker API key")
    api_secret: str = Field(..., description="Broker API secret")
    account_id: str = Field(..., description="Broker account ID")
    account_type: str = Field("demo", description="live or demo")


class BrokerConnectionResponse(BaseModel):
    """Schema for broker connection response."""
    id: int
    user_id: int
    broker_type: str
    connection_name: str
    account_id: str
    account_type: str
    is_active: bool
    last_sync: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderCreate(BaseModel):
    """Schema for creating an order."""
    broker_connection_id: int = Field(..., description="Broker connection to use")
    order_type: str = Field(..., description="market, limit, stop, stop_limit")
    direction: str = Field(..., description="buy or sell")
    entry_price: float = Field(..., description="Entry price")
    quantity: float = Field(..., description="Quantity of gold")
    stop_loss: Optional[float] = Field(None, description="Stop loss price")
    take_profit: Optional[float] = Field(None, description="Take profit price")
    signal_id: Optional[int] = Field(None, description="Reference to AI signal")
    reason: Optional[str] = Field(None, description="Why this order was placed")


class OrderFromSignalRequest(BaseModel):
    """Schema for placing a broker order from an AI-generated signal."""
    broker_connection_id: int = Field(..., description="Broker connection to use")
    quantity: float = Field(..., gt=0, description="Quantity of gold to trade")
    order_type: str = Field("market", description="Order type such as market, limit, stop")
    entry_price: Optional[float] = Field(None, description="Optional override entry price")
    reason: Optional[str] = Field(None, description="Reason for placing the order")
    # Optional override for minimum rule pass rate required to allow placement (0-100). If omitted, app default used.
    pass_rate_threshold: Optional[float] = Field(None, ge=0, le=100)


class OrderExecutionResponse(BaseModel):
    """Schema for order execution."""
    id: int
    order_id: int
    executed_quantity: float
    executed_price: float
    execution_cost: float
    commission: float
    slippage: float
    execution_type: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderResponse(BaseModel):
    """Schema for order response."""
    id: int
    user_id: int
    broker_connection_id: int
    broker_order_id: Optional[str]
    signal_id: Optional[int]
    order_type: str
    direction: str
    symbol: str
    entry_price: float
    quantity: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    status: str
    executed_price: Optional[float]
    executed_quantity: Optional[float]
    execution_cost: Optional[float]
    commission: Optional[float]
    slippage: Optional[float]
    reason: Optional[str]
    notes: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    executed_at: Optional[datetime]
    closed_at: Optional[datetime]
    executions: List[OrderExecutionResponse] = []

    model_config = ConfigDict(from_attributes=True)


class OrderListResponse(BaseModel):
    """Schema for order list response."""
    orders: List[OrderResponse]
    total: int
    limit: int = 100


class OrderExecuteRequest(BaseModel):
    """Schema for order execution request."""
    executed_price: float = Field(..., description="Price executed at")
    executed_quantity: float = Field(..., description="Quantity executed")
    commission: float = Field(0.0, description="Commission charged")
    slippage: float = Field(0.0, description="Slippage from entry")


class PositionResponse(BaseModel):
    """Schema for position response."""
    id: int
    user_id: int
    broker_connection_id: int
    broker_position_id: Optional[str]
    order_id: Optional[int]
    symbol: str
    direction: str
    entry_price: float
    current_price: float
    quantity: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    profit_loss: Optional[float]
    profit_loss_percent: Optional[float]
    commission: Optional[float]
    margin_required: Optional[float]
    is_active: bool
    opened_at: datetime
    closed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PositionListResponse(BaseModel):
    """Schema for position list response."""
    positions: List[PositionResponse]
    total: int
    active_only: bool = True


class PositionUpdateRequest(BaseModel):
    """Schema for updating position."""
    current_price: float = Field(..., description="Current market price")


class OrderStatisticsResponse(BaseModel):
    """Schema for order statistics."""
    total_orders: int
    executed_orders: int
    cancelled_orders: int
    pending_orders: int
    total_executed_cost: float
    total_commission: float
    avg_slippage: float


class PositionStatisticsResponse(BaseModel):
    """Schema for position statistics."""
    total_positions: int
    open_positions: int
    closed_positions: int
    total_profit_loss: float
    winning_positions: int
    losing_positions: int
    win_rate: float
    avg_profit_loss: float
