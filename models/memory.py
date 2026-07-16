"""Memory models for storing conversation context and semantic embeddings.

This module defines ORM models for:
- ConversationMemory: Stores individual memory entries from conversations
- MemoryCategory: Categorizes memories for better retrieval (e.g., patterns, rules, trades)
- MemoryEmbedding: Stores semantic embeddings for similarity search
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
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import Base


class MemoryCategoryType(str, Enum):
    """Category types for memory classification."""

    PATTERN = "pattern"  # Trading pattern observed
    RULE = "rule"  # User-defined trading rule
    TRADE = "trade"  # Trade history and outcome
    ANALYSIS = "analysis"  # Market analysis notes
    SIGNAL = "signal"  # Trading signal explanation
    MISTAKE = "mistake"  # Previous error to avoid
    GENERAL = "general"  # General information


class ConversationMemory(Base):
    """Store individual memory entries from user-AI conversations.

    Each memory entry captures important information that should be recalled
    in future conversations. Supports multiple categories and importance levels.
    """

    __tablename__ = "conversation_memory"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"), index=True)
    category: Mapped[MemoryCategoryType] = mapped_column(default=MemoryCategoryType.GENERAL)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[int] = mapped_column(default=5)  # 1-10, higher = more important
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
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
    user: Mapped["User"] = relationship("User", back_populates="memories")
    chat: Mapped["Chat"] = relationship("Chat", back_populates="memories")
    embeddings: Mapped[list["MemoryEmbedding"]] = relationship(
        "MemoryEmbedding",
        back_populates="memory",
        cascade="all, delete-orphan",
    )

    # Composite index for efficient queries
    __table_args__ = (
        Index("idx_user_category_active", "user_id", "category", "is_active"),
        Index("idx_user_importance", "user_id", "importance"),
    )

    def __repr__(self) -> str:
        """Return a string representation of the ConversationMemory instance."""
        return (
            f"<ConversationMemory id={self.id} user_id={self.user_id} "
            f"category={self.category} importance={self.importance}>"
        )


class MemoryEmbedding(Base):
    """Store semantic embeddings for memory entries.

    Embeddings enable similarity-based memory retrieval. Stores the vector
    representation of memory content for finding semantically similar memories.
    """

    __tablename__ = "memory_embeddings"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    memory_id: Mapped[int] = mapped_column(ForeignKey("conversation_memory.id"), index=True)
    embedding: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array as string
    model: Mapped[str] = mapped_column(default="openai-ada-002")  # Embedding model used
    dimension: Mapped[int] = mapped_column(default=1536)  # Vector dimension
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )

    # Relationships
    memory: Mapped["ConversationMemory"] = relationship(
        "ConversationMemory",
        back_populates="embeddings",
    )

    def __repr__(self) -> str:
        """Return a string representation of the MemoryEmbedding instance."""
        return (
            f"<MemoryEmbedding id={self.id} memory_id={self.memory_id} "
            f"model={self.model} dimension={self.dimension}>"
        )


class MemoryContext(Base):
    """Store memory context windows for efficient recall.

    Maintains pre-built context windows combining multiple related memories
    for rapid retrieval during conversation. Reduces compute cost of building
    context on-the-fly.
    """

    __tablename__ = "memory_context"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    memory_count: Mapped[int] = mapped_column(default=0)  # Number of memories in this context
    relevance_score: Mapped[float] = mapped_column(default=0.0)  # 0-1.0
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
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
    user: Mapped["User"] = relationship("User", back_populates="memory_contexts")

    def __repr__(self) -> str:
        """Return a string representation of the MemoryContext instance."""
        return (
            f"<MemoryContext id={self.id} user_id={self.user_id} "
            f"title={self.title} memories={self.memory_count}>"
        )
