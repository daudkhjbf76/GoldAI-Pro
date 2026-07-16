"""Chat API routes for managing conversations and messages."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.chat_service import ChatService
from routes.dependencies import get_current_user
from routes.chat_schemas import (
    CreateChatRequest,
    SendMessageRequest,
    ChatSchema,
    ChatWithMessagesSchema,
    MessageResponse,
)
from models.user import User
from models.chat import MessageRole
from utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/chats", tags=["Chat"])


@router.post("", response_model=ChatSchema, status_code=status.HTTP_201_CREATED)
async def create_chat(
    request: CreateChatRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatSchema:
    """Create a new chat session for the current user.

    Args:
        request: Request with chat title and optional description.
        current_user: The authenticated user creating the chat.
        session: Injected database session.

    Returns:
        ChatSchema with the newly created chat.

    Raises:
        HTTPException 400: If chat creation fails.
    """
    chat_service = ChatService(session)
    chat = await chat_service.create_chat(current_user.id, request.title, request.description)

    if not chat:
        logger.warning("Failed to create chat for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create chat session",
        )

    return ChatSchema(
        id=chat.id,
        title=chat.title,
        description=chat.description,
        is_active=chat.is_active,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
    )


@router.get("", response_model=List[ChatSchema])
async def list_user_chats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(50, ge=1, le=100, description="Max chats to return"),
    offset: int = Query(0, ge=0, description="Number of chats to skip"),
) -> List[ChatSchema]:
    """List all chat sessions for the current user.

    Args:
        current_user: The authenticated user.
        session: Injected database session.
        limit: Maximum number of results (max 100).
        offset: Number of results to skip (pagination).

    Returns:
        List of ChatSchema instances for the user.
    """
    chat_service = ChatService(session)
    chats = await chat_service.get_user_chats(current_user.id, limit=limit, offset=offset)

    return [
        ChatSchema(
            id=chat.id,
            title=chat.title,
            description=chat.description,
            is_active=chat.is_active,
            created_at=chat.created_at,
            updated_at=chat.updated_at,
        )
        for chat in chats
    ]


@router.get("/{chat_id}", response_model=ChatWithMessagesSchema)
async def get_chat(
    chat_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatWithMessagesSchema:
    """Retrieve a specific chat with all its messages.

    Args:
        chat_id: ID of the chat to retrieve.
        current_user: The authenticated user (must own the chat).
        session: Injected database session.

    Returns:
        ChatWithMessagesSchema with chat and all messages.

    Raises:
        HTTPException 404: If chat not found or unauthorized.
    """
    chat_service = ChatService(session)
    chat = await chat_service.get_chat(chat_id, current_user.id)

    if not chat:
        logger.warning("Chat not found or unauthorized: chat_id=%s, user_id=%s", chat_id, current_user.id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )

    return ChatWithMessagesSchema(
        id=chat.id,
        title=chat.title,
        description=chat.description,
        is_active=chat.is_active,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
        messages=[
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "metadata": msg.metadata,
                "created_at": msg.created_at,
            }
            for msg in chat.messages
        ],
    )


@router.post("/{chat_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    chat_id: int,
    request: SendMessageRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MessageResponse:
    """Send a message in a chat session.

    Args:
        chat_id: ID of the chat to send message to.
        request: Request with message content and optional metadata.
        current_user: The authenticated user sending the message.
        session: Injected database session.

    Returns:
        MessageResponse with the newly created message.

    Raises:
        HTTPException 404: If chat not found or unauthorized.
        HTTPException 400: If message send fails.
    """
    chat_service = ChatService(session)

    # Verify chat exists and belongs to user
    chat = await chat_service.get_chat(chat_id, current_user.id)
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )

    # Add user message
    message = await chat_service.add_message(
        chat_id,
        MessageRole.USER,
        request.content,
        request.extra_data,
        current_user.id,
    )

    if not message:
        logger.warning("Failed to send message to chat %s", chat_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to send message",
        )

    logger.info("Message sent to chat %s by user %s", chat_id, current_user.id)

    return MessageResponse(
        id=message.id,
        chat_id=message.chat_id,
        role=message.role,
        content=message.content,
        created_at=message.created_at,
    )


@router.patch("/{chat_id}", response_model=ChatSchema)
async def update_chat_title(
    chat_id: int,
    request: CreateChatRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ChatSchema:
    """Update the title of a chat session.

    Args:
        chat_id: ID of the chat to update.
        request: Request with new title.
        current_user: The authenticated user (must own the chat).
        session: Injected database session.

    Returns:
        ChatSchema with updated chat information.

    Raises:
        HTTPException 404: If chat not found or unauthorized.
        HTTPException 400: If update fails.
    """
    chat_service = ChatService(session)
    chat = await chat_service.update_chat_title(chat_id, current_user.id, request.title)

    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )

    return ChatSchema(
        id=chat.id,
        title=chat.title,
        description=chat.description,
        is_active=chat.is_active,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
    )


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(
    chat_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a chat session (soft delete).

    Args:
        chat_id: ID of the chat to delete.
        current_user: The authenticated user (must own the chat).
        session: Injected database session.

    Raises:
        HTTPException 404: If chat not found or unauthorized.
    """
    chat_service = ChatService(session)
    success = await chat_service.delete_chat(chat_id, current_user.id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )

    logger.info("Chat deleted: id=%s, user_id=%s", chat_id, current_user.id)
