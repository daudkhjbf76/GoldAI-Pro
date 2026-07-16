"""Pydantic schemas for chat-related API requests and responses."""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field

from models.chat import MessageRole


class ChatMessageSchema(BaseModel):
    """Schema for a single chat message."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Message ID")
    role: MessageRole = Field(..., description="Message sender role (user/assistant/system)")
    content: str = Field(..., description="Message content")
    extra_data: Optional[str] = Field(None, description="Optional metadata (JSON)")
    created_at: datetime = Field(..., description="Message creation timestamp")


class ChatSchema(BaseModel):
    """Schema for a full chat session."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Chat ID")
    title: str = Field(..., description="Chat session title")
    description: Optional[str] = Field(None, description="Chat description")
    is_active: bool = Field(..., description="Whether chat is active")
    created_at: datetime = Field(..., description="Chat creation timestamp")
    updated_at: datetime = Field(..., description="Chat last update timestamp")


class ChatWithMessagesSchema(ChatSchema):
    """Schema for a chat session with all its messages."""

    messages: List[ChatMessageSchema] = Field(default=[], description="List of messages in this chat")


class CreateChatRequest(BaseModel):
    """Schema for creating a new chat session."""

    title: str = Field(..., min_length=1, max_length=255, description="Chat session title")
    description: Optional[str] = Field(None, max_length=1000, description="Optional chat description")


class SendMessageRequest(BaseModel):
    """Schema for sending a message in a chat."""

    content: str = Field(..., min_length=1, description="Message content")
    extra_data: Optional[str] = Field(None, description="Optional message metadata (JSON)")


class MessageResponse(BaseModel):
    """Schema for a message response after sending."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Message ID")
    chat_id: int = Field(..., description="Chat ID this message belongs to")
    role: MessageRole = Field(..., description="Message sender role")
    content: str = Field(..., description="Message content")
    created_at: datetime = Field(..., description="Message creation timestamp")
