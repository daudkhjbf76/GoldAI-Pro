"""Pydantic schemas for market data API endpoints.

Defines request/response models for market data with proper validation.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from models.market import Timeframe, PriceSource


# Market Price Schemas
class MarketPriceCreate(BaseModel):
    """Request model for recording a market price."""

    bid: float = Field(..., gt=0)
    ask: float = Field(..., gt=0)
    bid_volume: Optional[float] = Field(None, ge=0)
    ask_volume: Optional[float] = Field(None, ge=0)
    source: PriceSource = Field(default=PriceSource.LIVE)


class MarketPriceResponse(BaseModel):
    """Response model for market price."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    bid: float
    ask: float
    mid: float
    bid_volume: Optional[float]
    ask_volume: Optional[float]
    source: str
    recorded_at: datetime
    created_at: datetime


# Candlestick Schemas
class CandlestickCreate(BaseModel):
    """Request model for creating a candlestick."""

    timeframe: Timeframe
    open_price: float = Field(..., gt=0)
    high_price: float = Field(..., gt=0)
    low_price: float = Field(..., gt=0)
    close_price: float = Field(..., gt=0)
    volume: Optional[float] = Field(None, ge=0)
    candle_time: datetime


class CandlestickResponse(BaseModel):
    """Response model for candlestick."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    timeframe: str
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: Optional[float]
    pip_range: Optional[float]
    body_size: Optional[float]
    upper_wick: Optional[float]
    lower_wick: Optional[float]
    candle_time: datetime
    recorded_at: datetime
    created_at: datetime


# Market Update Schemas
class MarketUpdateCreate(BaseModel):
    """Request model for recording a market update."""

    event_type: str = Field(..., min_length=1, max_length=50)
    description: str = Field(..., min_length=1, max_length=500)
    price_at_event: float = Field(..., gt=0)
    reference_price: float = Field(..., gt=0)
    severity: int = Field(default=5, ge=1, le=10)
    related_candlestick_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=500)


class MarketUpdateResponse(BaseModel):
    """Response model for market update."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    description: str
    price_at_event: float
    reference_price: float
    price_change: float
    price_change_percent: float
    severity: int
    related_candlestick_id: Optional[int]
    notes: Optional[str]
    occurred_at: datetime
    recorded_at: datetime
    created_at: datetime


# List Response Schemas
class MarketPriceListResponse(BaseModel):
    """Response model for listing market prices."""

    prices: list[MarketPriceResponse]
    total: int
    limit: int
    offset: int


class CandlestickListResponse(BaseModel):
    """Response model for listing candlesticks."""

    candlesticks: list[CandlestickResponse]
    total: int
    timeframe: str


class MarketUpdateListResponse(BaseModel):
    """Response model for listing market updates."""

    updates: list[MarketUpdateResponse]
    total: int
    limit: int


# Statistics Response
class PriceStatisticsResponse(BaseModel):
    """Response model for price statistics."""

    timeframe: str
    total_candles: int
    highest_price: Optional[float] = None
    lowest_price: Optional[float] = None
    latest_close: Optional[float] = None
    average_close: Optional[float] = None
    average_range: Optional[float] = None
    latest_candlestick: Optional[dict] = None
    error: Optional[str] = None
