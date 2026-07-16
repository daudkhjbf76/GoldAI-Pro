"""Pydantic schemas for rule API endpoints.

Defines request/response models for rule management API with proper validation.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from models.rule import RuleType, RuleStatus, OperatorType


# Rule Condition Schemas
class RuleConditionCreate(BaseModel):
    """Request model for creating a rule condition."""

    field_name: str = Field(..., min_length=1, max_length=100)
    operator: OperatorType
    value: str = Field(..., min_length=1, max_length=500)
    order: int = Field(default=0, ge=0)


class RuleConditionResponse(BaseModel):
    """Response model for a rule condition."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    field_name: str
    operator: str
    value: str
    order: int
    created_at: datetime


# Rule Action Schemas
class RuleActionCreate(BaseModel):
    """Request model for creating a rule action."""

    action_type: str = Field(..., min_length=1, max_length=50)
    description: str = Field(..., min_length=1, max_length=500)
    priority: int = Field(default=0, ge=0)
    order: int = Field(default=0, ge=0)


class RuleActionResponse(BaseModel):
    """Response model for a rule action."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    action_type: str
    description: str
    priority: int
    order: int
    created_at: datetime


# Trading Rule Schemas
class TradingRuleCreate(BaseModel):
    """Request model for creating a trading rule."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    rule_type: RuleType = Field(default=RuleType.GENERAL)
    priority: int = Field(default=0, ge=0, le=100)
    status: RuleStatus = Field(default=RuleStatus.ACTIVE)


class TradingRuleUpdate(BaseModel):
    """Request model for updating a trading rule."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    rule_type: Optional[RuleType] = None
    priority: Optional[int] = Field(None, ge=0, le=100)
    status: Optional[RuleStatus] = None
    is_enabled: Optional[bool] = None


class TradingRuleResponse(BaseModel):
    """Response model for a trading rule."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: Optional[str]
    rule_type: str
    status: str
    condition_logic: str
    priority: int
    is_enabled: bool
    execution_count: int
    success_count: int
    created_at: datetime
    updated_at: datetime


class TradingRuleDetailResponse(TradingRuleResponse):
    """Detailed response model for a trading rule including conditions and actions."""

    conditions: list[RuleConditionResponse] = []
    actions: list[RuleActionResponse] = []


# Rule Execution Schemas
class RuleExecutionResponse(BaseModel):
    """Response model for a rule execution record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    chat_id: Optional[int]
    was_triggered: bool
    conditions_met: int
    total_conditions: int
    result: Optional[str]
    success: bool
    error_message: Optional[str]
    executed_at: datetime


# Rule Performance Schemas
class RulePerformanceResponse(BaseModel):
    """Response model for rule performance metrics."""

    rule_id: int
    name: str
    type: str
    total_executions: int
    triggered_count: int
    success_count: int
    success_rate: float
    priority: int
    is_enabled: bool


# List Response Schemas
class RuleListResponse(BaseModel):
    """Response model for listing rules."""

    rules: list[TradingRuleResponse]
    total: int
    limit: int
    offset: int


class RuleConditionListResponse(BaseModel):
    """Response model for listing rule conditions."""

    conditions: list[RuleConditionResponse]
    total: int


class RuleActionListResponse(BaseModel):
    """Response model for listing rule actions."""

    actions: list[RuleActionResponse]
    total: int
