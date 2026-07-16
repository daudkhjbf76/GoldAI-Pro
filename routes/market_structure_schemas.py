"""Pydantic schemas for market structure endpoints."""
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict


class MarketStructureEventResponse(BaseModel):
    id: int
    event_type: str
    timeframe: str
    start_time: datetime
    end_time: Optional[datetime]
    high: Optional[float]
    low: Optional[float]
    confidence: Optional[float]
    notes: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LiquidityZoneResponse(BaseModel):
    id: int
    timeframe: str
    top: float
    bottom: float
    strength: Optional[float]
    notes: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FVGResponse(BaseModel):
    id: int
    timeframe: str
    start_time: datetime
    top: float
    bottom: float
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderBlockResponse(BaseModel):
    id: int
    timeframe: str
    top: float
    bottom: float
    bullish: bool
    notes: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SessionInfo(BaseModel):
    name: str
    count: int
    start_time: datetime
    end_time: datetime

    model_config = ConfigDict(from_attributes=True)


class DetectRequest(BaseModel):
    timeframe: str
    lookback: Optional[int] = 50
    # Optional session filter: ASIA, LONDON, NEW_YORK
    session: Optional[str] = None
