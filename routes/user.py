"""User preferences routes.

Endpoints to get and update per-user preferences such as signal rule pass rate
threshold used by the trading service.
"""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from models.user import User
from database.connection import get_session
from routes.dependencies import get_current_user
from routes.schemas import (
    UserPreferencesResponse,
    UserPreferencesUpdate,
)

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("/me/preferences", response_model=UserPreferencesResponse)
async def get_my_preferences(
    current_user: User = Depends(get_current_user),
) -> UserPreferencesResponse:
    """Return the current user's stored preferences."""
    # current_user is the ORM user instance so map attributes directly
    return UserPreferencesResponse(
        signal_pass_rate_threshold=current_user.signal_pass_rate_threshold
    )


@router.put("/me/preferences", response_model=UserPreferencesResponse)
async def update_my_preferences(
    prefs: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> UserPreferencesResponse:
    """Update the current user's preferences.

    Only the signal_pass_rate_threshold is handled here for Phase 6.
    """
    # Fetch fresh user row for update
    stmt = select(User).where(User.id == current_user.id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if prefs.signal_pass_rate_threshold is not None:
        user.signal_pass_rate_threshold = prefs.signal_pass_rate_threshold

    await session.flush()
    await session.refresh(user)
    await session.commit()

    return UserPreferencesResponse(signal_pass_rate_threshold=user.signal_pass_rate_threshold)
