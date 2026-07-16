"""Chat service for managing conversations and messages."""
from typing import Optional, List

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.chat import Chat, ChatMessage, MessageRole
from utils.logger import get_logger

logger = get_logger(__name__)


class ChatService:
    """Service layer for chat operations.

    Handles creation of chat sessions, sending messages, retrieving chat history,
    and related conversation management tasks.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initialize chat service with a database session.

        Args:
            session: AsyncSession for database operations.
        """
        self.session = session

    async def create_chat(self, user_id: int, title: str, description: Optional[str] = None) -> Optional[Chat]:
        """Create a new chat session for a user.

        Args:
            user_id: ID of the user creating the chat.
            title: Chat session title.
            description: Optional chat description.

        Returns:
            The newly created Chat instance, or None if creation fails.
        """
        try:
            chat = Chat(user_id=user_id, title=title, description=description)
            self.session.add(chat)
            await self.session.flush()
            logger.info("Chat created: id=%s, user_id=%s, title=%s", chat.id, user_id, title)
            return chat
        except Exception as exc:
            logger.exception("Error creating chat: %s", exc)
            return None

    async def get_chat(self, chat_id: int, user_id: int) -> Optional[Chat]:
        """Retrieve a chat session by ID, ensuring it belongs to the user.

        Args:
            chat_id: ID of the chat to retrieve.
            user_id: ID of the user (for authorization check).

        Returns:
            The Chat instance if found and belongs to user; None otherwise.
        """
        try:
            stmt = (
                select(Chat)
                .where(Chat.id == chat_id, Chat.user_id == user_id)
                .options(selectinload(Chat.messages))
            )
            result = await self.session.execute(stmt)
            chat = result.scalar_one_or_none()
            return chat
        except Exception as exc:
            logger.exception("Error retrieving chat %s: %s", chat_id, exc)
            return None

    async def get_user_chats(self, user_id: int, limit: int = 50, offset: int = 0) -> List[Chat]:
        """Retrieve all chat sessions for a user with pagination.

        Args:
            user_id: ID of the user.
            limit: Maximum number of chats to return (default 50).
            offset: Number of chats to skip (default 0).

        Returns:
            List of Chat instances for the user.
        """
        try:
            stmt = (
                select(Chat)
                .where(Chat.user_id == user_id)
                .order_by(desc(Chat.updated_at))
                .limit(limit)
                .offset(offset)
            )
            result = await self.session.execute(stmt)
            chats = result.scalars().all()
            logger.debug("Retrieved %d chats for user %s", len(chats), user_id)
            return chats
        except Exception as exc:
            logger.exception("Error retrieving chats for user %s: %s", user_id, exc)
            return []

    async def add_message(
        self,
        chat_id: int,
        role: MessageRole,
        content: str,
        extra_data: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> Optional[ChatMessage]:
        """Add a message to a chat session.

        Args:
            chat_id: ID of the chat.
            role: Role of the message sender (user/assistant/system).
            content: Message content.
            extra_data: Optional metadata (typically JSON).
            user_id: Optional user ID for authorization check.

        Returns:
            The newly created ChatMessage instance, or None if creation fails.
        """
        try:
            # If user_id provided, verify chat belongs to user (authorization)
            if user_id is not None:
                stmt = select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id)
                result = await self.session.execute(stmt)
                chat = result.scalar_one_or_none()
                if not chat:
                    logger.warning("Unauthorized message add: chat_id=%s, user_id=%s", chat_id, user_id)
                    return None

            message = ChatMessage(chat_id=chat_id, role=role, content=content, extra_data=extra_data)
            self.session.add(message)
            await self.session.flush()

            # Update chat's updated_at timestamp
            stmt = select(Chat).where(Chat.id == chat_id)
            result = await self.session.execute(stmt)
            chat = result.scalar_one_or_none()
            if chat:
                chat.updated_at = message.created_at

            logger.debug("Message added to chat %s: role=%s", chat_id, role)
            return message
        except Exception as exc:
            logger.exception("Error adding message to chat %s: %s", chat_id, exc)
            return None

    async def get_chat_messages(self, chat_id: int, user_id: int, limit: int = 100) -> List[ChatMessage]:
        """Retrieve messages from a chat session with pagination.

        Args:
            chat_id: ID of the chat.
            user_id: ID of the user (for authorization check).
            limit: Maximum number of messages to return (default 100).

        Returns:
            List of ChatMessage instances, ordered by creation time.
        """
        try:
            # Verify chat belongs to user
            stmt = select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id)
            result = await self.session.execute(stmt)
            if not result.scalar_one_or_none():
                logger.warning("Unauthorized message retrieval: chat_id=%s, user_id=%s", chat_id, user_id)
                return []

            # Retrieve messages
            stmt = (
                select(ChatMessage)
                .where(ChatMessage.chat_id == chat_id)
                .order_by(ChatMessage.created_at)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            messages = result.scalars().all()
            logger.debug("Retrieved %d messages from chat %s", len(messages), chat_id)
            return messages
        except Exception as exc:
            logger.exception("Error retrieving messages for chat %s: %s", chat_id, exc)
            return []

    async def update_chat_title(self, chat_id: int, user_id: int, new_title: str) -> Optional[Chat]:
        """Update the title of a chat session.

        Args:
            chat_id: ID of the chat.
            user_id: ID of the user (for authorization).
            new_title: New chat title.

        Returns:
            The updated Chat instance, or None if update fails.
        """
        try:
            stmt = select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id)
            result = await self.session.execute(stmt)
            chat = result.scalar_one_or_none()

            if not chat:
                logger.warning("Cannot update: chat not found or unauthorized (chat_id=%s, user_id=%s)", chat_id, user_id)
                return None

            chat.title = new_title
            logger.info("Chat title updated: id=%s, new_title=%s", chat_id, new_title)
            return chat
        except Exception as exc:
            logger.exception("Error updating chat %s title: %s", chat_id, exc)
            return None

    async def delete_chat(self, chat_id: int, user_id: int) -> bool:
        """Delete a chat session (soft delete via is_active flag).

        Args:
            chat_id: ID of the chat to delete.
            user_id: ID of the user (for authorization).

        Returns:
            True if deletion successful, False otherwise.
        """
        try:
            stmt = select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id)
            result = await self.session.execute(stmt)
            chat = result.scalar_one_or_none()

            if not chat:
                logger.warning("Cannot delete: chat not found or unauthorized (chat_id=%s, user_id=%s)", chat_id, user_id)
                return False

            chat.is_active = False
            logger.info("Chat deleted (soft): id=%s, user_id=%s", chat_id, user_id)
            return True
        except Exception as exc:
            logger.exception("Error deleting chat %s: %s", chat_id, exc)
            return False
