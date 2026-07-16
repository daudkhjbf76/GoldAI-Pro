"""Chat models for conversation management in GoldAI."""
from datetime import datetime
from typing import Optional, TYPE_CHECKING

from sqlalchemy import String, DateTime, Boolean, ForeignKey, Text, func, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from models.base import Base

if TYPE_CHECKING:
    from models.memory import ConversationMemory


class MessageRole(str, enum.Enum):
    """Enum for message sender role in a conversation."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Chat(Base):
    """Chat session model representing a conversation between user and AI.
    
    Each chat session tracks the topic, when it was created/updated, and whether
    it's currently active. Users can have multiple chat sessions.
    """

    __tablename__ = "chats"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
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

    # Relationship to messages
    messages: Mapped[list["ChatMessage"]] = relationship(
        "ChatMessage",
        back_populates="chat",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    memories: Mapped[list["ConversationMemory"]] = relationship(
        "ConversationMemory",
        back_populates="chat",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        """Return a string representation of the Chat instance."""
        return f"<Chat id={self.id} user_id={self.user_id} title={self.title}>"


class ChatMessage(Base):
    """Individual message in a chat conversation.

    Stores the content, sender role (user/assistant/system), and timestamp.
    Each message belongs to a specific chat session.
    """

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"), index=True)
    role: Mapped[MessageRole] = mapped_column(SQLEnum(MessageRole))
    content: Mapped[str] = mapped_column(Text)
    extra_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )

    # Relationship back to chat
    chat: Mapped["Chat"] = relationship("Chat", back_populates="messages")

    def __repr__(self) -> str:
        """Return a string representation of the ChatMessage instance."""
        return f"<ChatMessage id={self.id} chat_id={self.chat_id} role={self.role}>"
