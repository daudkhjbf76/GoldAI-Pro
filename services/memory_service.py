"""Memory service for managing conversation memory and semantic retrieval.

This module implements the business logic for:
- Storing and retrieving conversation memories
- Categorizing memories by type
- Managing memory importance and lifecycle
- Retrieving relevant memories for context
"""

import json
import logging
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models.memory import ConversationMemory, MemoryCategoryType, MemoryContext

logger = logging.getLogger(__name__)


class MemoryService:
    """Service for managing conversation memory operations.

    Handles CRUD operations for memories, context windows, and memory retrieval.
    """

    def __init__(self, session: AsyncSession):
        """Initialize MemoryService with a database session.

        Args:
            session: AsyncSession for database operations.
        """
        self.session = session

    async def create_memory(
        self,
        user_id: int,
        chat_id: int,
        content: str,
        category: MemoryCategoryType = MemoryCategoryType.GENERAL,
        importance: int = 5,
    ) -> Optional[ConversationMemory]:
        """Create a new conversation memory entry.

        Args:
            user_id: ID of the user.
            chat_id: ID of the chat session.
            content: Memory content.
            category: Category of the memory (pattern, rule, trade, etc).
            importance: Importance level (1-10, default 5).

        Returns:
            The newly created ConversationMemory instance, or None on error.
        """
        try:
            # Validate importance is in range
            importance = max(1, min(10, importance))

            memory = ConversationMemory(
                user_id=user_id,
                chat_id=chat_id,
                content=content,
                category=category,
                importance=importance,
            )
            self.session.add(memory)
            await self.session.flush()
            await self.session.refresh(memory)

            logger.info(
                "Memory created: id=%s, user_id=%s, chat_id=%s, category=%s",
                memory.id,
                user_id,
                chat_id,
                category,
            )
            return memory
        except Exception as exc:
            logger.exception("Error creating memory for user %s: %s", user_id, exc)
            return None

    async def get_memory(
        self,
        memory_id: int,
        user_id: int,
    ) -> Optional[ConversationMemory]:
        """Retrieve a specific memory by ID.

        Args:
            memory_id: ID of the memory to retrieve.
            user_id: ID of the user (for authorization).

        Returns:
            The ConversationMemory instance, or None if not found or unauthorized.
        """
        try:
            stmt = select(ConversationMemory).where(
                and_(
                    ConversationMemory.id == memory_id,
                    ConversationMemory.user_id == user_id,
                    ConversationMemory.is_active == True,
                )
            )
            result = await self.session.execute(stmt)
            memory = result.scalar_one_or_none()
            return memory
        except Exception as exc:
            logger.exception("Error retrieving memory %s: %s", memory_id, exc)
            return None

    async def list_memories(
        self,
        user_id: int,
        chat_id: Optional[int] = None,
        category: Optional[MemoryCategoryType] = None,
        min_importance: int = 1,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ConversationMemory]:
        """List memories for a user with optional filters.

        Args:
            user_id: ID of the user.
            chat_id: Optional filter by chat session.
            category: Optional filter by memory category.
            min_importance: Minimum importance level (1-10).
            limit: Maximum number of results.
            offset: Number of results to skip.

        Returns:
            List of ConversationMemory instances matching the filters.
        """
        try:
            conditions = [
                ConversationMemory.user_id == user_id,
                ConversationMemory.is_active == True,
                ConversationMemory.importance >= min_importance,
            ]

            if chat_id is not None:
                conditions.append(ConversationMemory.chat_id == chat_id)

            if category is not None:
                conditions.append(ConversationMemory.category == category)

            stmt = (
                select(ConversationMemory)
                .where(and_(*conditions))
                .order_by(ConversationMemory.importance.desc())
                .limit(limit)
                .offset(offset)
            )

            result = await self.session.execute(stmt)
            memories = result.scalars().all()
            return memories
        except Exception as exc:
            logger.exception("Error listing memories for user %s: %s", user_id, exc)
            return []

    async def update_memory(
        self,
        memory_id: int,
        user_id: int,
        content: Optional[str] = None,
        importance: Optional[int] = None,
        category: Optional[MemoryCategoryType] = None,
    ) -> Optional[ConversationMemory]:
        """Update an existing memory entry.

        Args:
            memory_id: ID of the memory to update.
            user_id: ID of the user (for authorization).
            content: New content (optional).
            importance: New importance level (optional).
            category: New category (optional).

        Returns:
            The updated ConversationMemory instance, or None on error.
        """
        try:
            memory = await self.get_memory(memory_id, user_id)
            if not memory:
                logger.warning("Unauthorized update: memory_id=%s, user_id=%s", memory_id, user_id)
                return None

            if content is not None:
                memory.content = content

            if importance is not None:
                memory.importance = max(1, min(10, importance))

            if category is not None:
                memory.category = category

            await self.session.flush()
            await self.session.refresh(memory)
            logger.info("Memory updated: id=%s, user_id=%s", memory_id, user_id)
            return memory
        except Exception as exc:
            logger.exception("Error updating memory %s: %s", memory_id, exc)
            return None

    async def delete_memory(
        self,
        memory_id: int,
        user_id: int,
        soft_delete: bool = True,
    ) -> bool:
        """Delete a memory entry (soft or hard delete).

        Args:
            memory_id: ID of the memory to delete.
            user_id: ID of the user (for authorization).
            soft_delete: If True, mark as inactive instead of deleting.

        Returns:
            True if deletion successful, False otherwise.
        """
        try:
            memory = await self.get_memory(memory_id, user_id)
            if not memory:
                logger.warning("Unauthorized delete: memory_id=%s, user_id=%s", memory_id, user_id)
                return False

            if soft_delete:
                memory.is_active = False
                await self.session.flush()
            else:
                await self.session.delete(memory)
                await self.session.flush()

            logger.info("Memory deleted: id=%s, user_id=%s, soft=%s", memory_id, user_id, soft_delete)
            return True
        except Exception as exc:
            logger.exception("Error deleting memory %s: %s", memory_id, exc)
            return False

    async def get_high_importance_memories(
        self,
        user_id: int,
        chat_id: Optional[int] = None,
        limit: int = 10,
    ) -> list[ConversationMemory]:
        """Retrieve high-importance memories for context building.

        Args:
            user_id: ID of the user.
            chat_id: Optional filter by chat session.
            limit: Maximum number of memories to retrieve.

        Returns:
            List of high-importance ConversationMemory instances.
        """
        try:
            return await self.list_memories(
                user_id=user_id,
                chat_id=chat_id,
                min_importance=7,  # High importance threshold
                limit=limit,
            )
        except Exception as exc:
            logger.exception("Error retrieving high-importance memories: %s", exc)
            return []

    async def get_memories_by_category(
        self,
        user_id: int,
        category: MemoryCategoryType,
        limit: int = 20,
    ) -> list[ConversationMemory]:
        """Retrieve all memories in a specific category.

        Args:
            user_id: ID of the user.
            category: Memory category to filter.
            limit: Maximum number of memories.

        Returns:
            List of ConversationMemory instances in the category.
        """
        try:
            return await self.list_memories(
                user_id=user_id,
                category=category,
                limit=limit,
            )
        except Exception as exc:
            logger.exception("Error retrieving memories by category %s: %s", category, exc)
            return []

    async def get_recent_memories(
        self,
        user_id: int,
        chat_id: Optional[int] = None,
        limit: int = 10,
    ) -> list[ConversationMemory]:
        """Retrieve recently created memories.

        Args:
            user_id: ID of the user.
            chat_id: Optional filter by chat session.
            limit: Maximum number of memories.

        Returns:
            List of recently created ConversationMemory instances.
        """
        try:
            conditions = [
                ConversationMemory.user_id == user_id,
                ConversationMemory.is_active == True,
            ]

            if chat_id is not None:
                conditions.append(ConversationMemory.chat_id == chat_id)

            stmt = (
                select(ConversationMemory)
                .where(and_(*conditions))
                .order_by(ConversationMemory.created_at.desc())
                .limit(limit)
            )

            result = await self.session.execute(stmt)
            memories = result.scalars().all()
            return memories
        except Exception as exc:
            logger.exception("Error retrieving recent memories: %s", exc)
            return []

    async def build_memory_context(
        self,
        user_id: int,
        chat_id: Optional[int] = None,
        max_memories: int = 15,
    ) -> str:
        """Build a context string from relevant memories.

        Combines high-importance and recent memories into a formatted string
        for inclusion in LLM prompts.

        Args:
            user_id: ID of the user.
            chat_id: Optional filter by chat session.
            max_memories: Maximum memories to include.

        Returns:
            Formatted context string combining important and recent memories.
        """
        try:
            # Get high-importance memories
            important = await self.get_high_importance_memories(
                user_id=user_id,
                chat_id=chat_id,
                limit=max_memories // 2,
            )

            # Get recent memories
            recent = await self.get_recent_memories(
                user_id=user_id,
                chat_id=chat_id,
                limit=max_memories // 2,
            )

            # Deduplicate by memory ID
            seen_ids = set()
            combined = []
            for memory in important + recent:
                if memory.id not in seen_ids:
                    combined.append(memory)
                    seen_ids.add(memory.id)

            if not combined:
                return ""

            # Format context
            context_lines = [
                "== RELEVANT MEMORIES ==",
            ]

            for i, memory in enumerate(combined, 1):
                context_lines.append(
                    f"{i}. [{memory.category.value}] (importance: {memory.importance}/10) {memory.content}"
                )

            context = "\n".join(context_lines)
            logger.debug("Built memory context with %d memories for user %s", len(combined), user_id)
            return context
        except Exception as exc:
            logger.exception("Error building memory context: %s", exc)
            return ""

    async def get_memory_stats(self, user_id: int) -> dict:
        """Get memory statistics for a user.

        Args:
            user_id: ID of the user.

        Returns:
            Dictionary with memory counts by category and importance.
        """
        try:
            stats = {
                "total": 0,
                "by_category": {},
                "by_importance": {},
            }

            # Get all active memories
            stmt = select(ConversationMemory).where(
                and_(
                    ConversationMemory.user_id == user_id,
                    ConversationMemory.is_active == True,
                )
            )
            result = await self.session.execute(stmt)
            memories = result.scalars().all()

            stats["total"] = len(memories)

            # Count by category
            for memory in memories:
                category = memory.category.value
                stats["by_category"][category] = stats["by_category"].get(category, 0) + 1

            # Count by importance
            for memory in memories:
                importance = memory.importance
                stats["by_importance"][importance] = stats["by_importance"].get(importance, 0) + 1

            logger.debug("Memory stats retrieved for user %s: %s", user_id, stats)
            return stats
        except Exception as exc:
            logger.exception("Error getting memory stats: %s", exc)
            return {"total": 0, "by_category": {}, "by_importance": {}}
