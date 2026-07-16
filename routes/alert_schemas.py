"""Pydantic schemas for alert API routes."""
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class AlertChannel(str, Enum):
    """Supported alert channels."""

    EMAIL = "email"
    TELEGRAM = "telegram"
    PUSH = "push"


class SendAlertRequest(BaseModel):
    channel: AlertChannel
    message: str = Field(..., min_length=1)
    subject: Optional[str] = None
    recipient: Optional[str] = None
    chat_id: Optional[str] = None
    device_token: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AlertResponse(BaseModel):
    success: bool
    channel: str
    message: str
    metadata: dict

    model_config = ConfigDict(from_attributes=True)


class AlertLogResponse(BaseModel):
    id: int
    channel: str
    target: Optional[str]
    subject: Optional[str]
    message: str
    status: str
    metadata: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    channel: str = Field(..., min_length=3, max_length=32)
    min_confidence: Optional[float] = Field(None, ge=0, le=100)
    min_pass_rate: Optional[float] = Field(None, ge=0, le=100)


class AlertRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    channel: str
    enabled: bool
    min_confidence: Optional[float]
    min_pass_rate: Optional[float]
    created_at: Optional[datetime]


class AlertTriggerRequest(BaseModel):
    message: str = Field(..., min_length=1)
    subject: Optional[str] = None
    target: Optional[str] = None
