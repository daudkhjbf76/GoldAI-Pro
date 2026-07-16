"""Pydantic schemas for memory API endpoints."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict

from models.memory import MemoryCategoryType


class CreateMemoryRequest(BaseModel):
    """Schema for creating a new memory."""

    content: str = Field(..., min_length=1, description="Memory content")
    category: MemoryCategoryType = Field(
        default=MemoryCategoryType.GENERAL,
        description="Memory category (pattern, rule, trade, etc)",
    )
    importance: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Importance level (1-10, higher = more important)",
    )


class UpdateMemoryRequest(BaseModel):
    """Schema for updating an existing memory."""

    content: Optional[str] = Field(None, min_length=1, description="Memory content")
    category: Optional[MemoryCategoryType] = Field(None, description="Memory category")
    importance: Optional[int] = Field(None, ge=1, le=10, description="Importance level")


class MemoryResponse(BaseModel):
    """Schema for a memory response."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Memory ID")
    user_id: int = Field(..., description="User ID")
    chat_id: int = Field(..., description="Chat session ID")
    category: MemoryCategoryType = Field(..., description="Memory category")
    content: str = Field(..., description="Memory content")
    importance: int = Field(..., description="Importance level (1-10)")
    is_active: bool = Field(..., description="Is memory active")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class MemoryStatsResponse(BaseModel):
    """Schema for memory statistics response."""

    total: int = Field(..., description="Total active memories")
    by_category: dict[str, int] = Field(..., description="Memory count by category")
    by_importance: dict[str, int] = Field(..., description="Memory count by importance level")


class MemoryContextResponse(BaseModel):
    """Schema for memory context response."""

    context: str = Field(..., description="Formatted memory context string")
    memory_count: int = Field(..., description="Number of memories included in context")
