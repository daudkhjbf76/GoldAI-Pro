"""Dependency injection utilities for FastAPI routes.

Provides commonly used dependencies like database sessions and current user
so routes can access them through FastAPI's dependency system.
"""
from typing import Optional

from fastapi import Depends, HTTPException, status, Header
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.auth_service import AuthService
from utils.jwt_handler import verify_token
from models.user import User
from utils.logger import get_logger

logger = get_logger(__name__)


async def get_auth_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    """Provide an AuthService instance with an active database session.

    Args:
        session: Injected AsyncSession from database connection.

    Returns:
        AuthService instance ready to use.
    """
    return AuthService(session)


async def get_current_user(
    authorization: Optional[str] = Header(None),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Extract and validate the current user from the Authorization header.

    Args:
        authorization: HTTP Authorization header value (Bearer <token>).
        session: Injected AsyncSession for database lookup.

    Returns:
        The User instance if token is valid; raises HTTPException otherwise.

    Raises:
        HTTPException: If token is missing, invalid, or user not found.
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Extract token from "Bearer <token>" format
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = parts[1]

    # Verify and decode token
    payload = verify_token(token, token_type="access")
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Extract user ID from token
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identifier",
        )

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user identifier in token",
        )

    # Fetch user from database
    auth_service = AuthService(session)
    user = await auth_service.get_user_by_id(user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    return user
