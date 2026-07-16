"""API routes for memory management.

Endpoints for creating, retrieving, updating, and deleting conversation memories.
All endpoints require authentication and support memory filtering and retrieval.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from database.connection import get_session
from routes.dependencies import get_current_user
from routes.memory_schemas import (
    CreateMemoryRequest,
    UpdateMemoryRequest,
    MemoryResponse,
    MemoryStatsResponse,
    MemoryContextResponse,
)
from models.user import User
from models.memory import MemoryCategoryType
from services.memory_service import MemoryService
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/memory",
    tags=["memory"],
)


@router.post(
    "/{chat_id}",
    response_model=MemoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new memory",
    description="Store a memory from the current conversation for future context.",
)
async def create_memory(
    chat_id: int,
    request: CreateMemoryRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MemoryResponse:
    """Create a new conversation memory.

    Args:
        chat_id: ID of the chat session.
        request: Memory creation request.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        The created memory.

    Raises:
        HTTPException: If memory creation fails.
    """
    try:
        memory_service = MemoryService(session)

        memory = await memory_service.create_memory(
            user_id=current_user.id,
            chat_id=chat_id,
            content=request.content,
            category=request.category,
            importance=request.importance,
        )

        if not memory:
            logger.warning("Failed to create memory for user %s", current_user.id)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create memory",
            )

        await session.commit()
        logger.info("Memory created: id=%s, user_id=%s", memory.id, current_user.id)
        return MemoryResponse.model_validate(memory)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error creating memory: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get(
    "",
    response_model=list[MemoryResponse],
    summary="List user memories",
    description="Retrieve all memories for the current user with optional filters.",
)
async def list_memories(
    chat_id: Optional[int] = None,
    category: Optional[MemoryCategoryType] = None,
    min_importance: int = 1,
    limit: int = 100,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MemoryResponse]:
    """List memories for the current user.

    Args:
        chat_id: Optional filter by chat session.
        category: Optional filter by category.
        min_importance: Minimum importance level.
        limit: Maximum results to return.
        offset: Number of results to skip.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        List of memories matching the filters.
    """
    try:
        memory_service = MemoryService(session)

        memories = await memory_service.list_memories(
            user_id=current_user.id,
            chat_id=chat_id,
            category=category,
            min_importance=min_importance,
            limit=limit,
            offset=offset,
        )

        logger.info("Listed %d memories for user %s", len(memories), current_user.id)
        return [MemoryResponse.model_validate(m) for m in memories]
    except Exception as exc:
        logger.exception("Error listing memories: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get(
    "/{memory_id}",
    response_model=MemoryResponse,
    summary="Get a specific memory",
    description="Retrieve details of a specific memory.",
)
async def get_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MemoryResponse:
    """Retrieve a specific memory by ID.

    Args:
        memory_id: ID of the memory.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        The memory details.

    Raises:
        HTTPException: If memory not found.
    """
    try:
        memory_service = MemoryService(session)

        memory = await memory_service.get_memory(
            memory_id=memory_id,
            user_id=current_user.id,
        )

        if not memory:
            logger.warning("Memory not found: id=%s, user_id=%s", memory_id, current_user.id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Memory not found",
            )

        return MemoryResponse.model_validate(memory)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error retrieving memory: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.patch(
    "/{memory_id}",
    response_model=MemoryResponse,
    summary="Update a memory",
    description="Update an existing memory's content or metadata.",
)
async def update_memory(
    memory_id: int,
    request: UpdateMemoryRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MemoryResponse:
    """Update a memory entry.

    Args:
        memory_id: ID of the memory.
        request: Update request.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        The updated memory.

    Raises:
        HTTPException: If update fails.
    """
    try:
        memory_service = MemoryService(session)

        memory = await memory_service.update_memory(
            memory_id=memory_id,
            user_id=current_user.id,
            content=request.content,
            importance=request.importance,
            category=request.category,
        )

        if not memory:
            logger.warning("Memory not found or unauthorized: id=%s", memory_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Memory not found",
            )

        await session.commit()
        logger.info("Memory updated: id=%s, user_id=%s", memory_id, current_user.id)
        return MemoryResponse.model_validate(memory)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error updating memory: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a memory",
    description="Delete a memory (soft delete by default).",
)
async def delete_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Delete a memory entry.

    Args:
        memory_id: ID of the memory.
        current_user: Authenticated user.
        session: Database session.

    Raises:
        HTTPException: If deletion fails.
    """
    try:
        memory_service = MemoryService(session)

        deleted = await memory_service.delete_memory(
            memory_id=memory_id,
            user_id=current_user.id,
        )

        if not deleted:
            logger.warning("Memory not found or unauthorized: id=%s", memory_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Memory not found",
            )

        await session.commit()
        logger.info("Memory deleted: id=%s, user_id=%s", memory_id, current_user.id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error deleting memory: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get(
    "/stats/summary",
    response_model=MemoryStatsResponse,
    summary="Get memory statistics",
    description="Retrieve statistics about current user's memories.",
)
async def get_memory_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MemoryStatsResponse:
    """Get memory statistics for current user.

    Args:
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Memory statistics.
    """
    try:
        memory_service = MemoryService(session)

        stats = await memory_service.get_memory_stats(user_id=current_user.id)

        # Convert importance keys to strings for JSON compatibility
        importance_stats = {str(key): value for key, value in stats["by_importance"].items()}

        logger.info("Memory stats retrieved for user %s", current_user.id)
        return MemoryStatsResponse(
            total=stats["total"],
            by_category=stats["by_category"],
            by_importance=importance_stats,
        )
    except Exception as exc:
        logger.exception("Error retrieving memory stats: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@router.get(
    "/context/{chat_id}",
    response_model=MemoryContextResponse,
    summary="Build memory context",
    description="Build a formatted context from relevant memories for LLM prompt injection.",
)
async def build_memory_context(
    chat_id: int,
    max_memories: int = 15,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MemoryContextResponse:
    """Build memory context for a chat session.

    Args:
        chat_id: ID of the chat session.
        max_memories: Maximum memories to include.
        current_user: Authenticated user.
        session: Database session.

    Returns:
        Formatted memory context.
    """
    try:
        memory_service = MemoryService(session)

        context = await memory_service.build_memory_context(
            user_id=current_user.id,
            chat_id=chat_id,
            max_memories=max_memories,
        )

        # Count memories included
        memory_count = context.count("\n") - 1 if context else 0

        logger.info("Memory context built for user %s: %d memories", current_user.id, memory_count)
        return MemoryContextResponse(
            context=context,
            memory_count=memory_count,
        )
    except Exception as exc:
        logger.exception("Error building memory context: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )
