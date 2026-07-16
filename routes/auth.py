"""Authentication API routes for user registration, login, and token refresh."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import get_session
from services.auth_service import AuthService
from routes.schemas import (
    UserRegisterRequest,
    UserLoginRequest,
    TokenResponse,
    TokenRefreshRequest,
    UserResponse,
)
from routes.dependencies import get_auth_service, get_current_user
from models.user import User
from utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: UserRegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> UserResponse:
    """Register a new user account.

    Args:
        request: Registration request with email and password.
        auth_service: Injected authentication service.

    Returns:
        UserResponse with the newly created user's information.

    Raises:
        HTTPException 400: If email already exists or request is invalid.
    """
    user = await auth_service.register_user(request.email, request.password)

    if not user:
        logger.warning("Registration failed for email: %s", request.email)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Registration failed (email may already exist)",
        )

    return UserResponse(
        id=user.id,
        email=user.email,
        is_active=user.is_active,
        is_admin=user.is_admin,
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    request: UserLoginRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Authenticate a user and return access and refresh tokens.

    Args:
        request: Login request with email and password.
        auth_service: Injected authentication service.

    Returns:
        TokenResponse with access_token and refresh_token.

    Raises:
        HTTPException 401: If credentials are invalid.
    """
    user = await auth_service.authenticate_user(request.email, request.password)

    if not user:
        logger.warning("Login failed for email: %s", request.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    access_token, refresh_token = auth_service.create_tokens(user.id, user.email)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    request: TokenRefreshRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Refresh an access token using a valid refresh token.

    Args:
        request: Refresh request with the current refresh token.
        auth_service: Injected authentication service.

    Returns:
        TokenResponse with new access_token and refresh_token.

    Raises:
        HTTPException 401: If refresh token is invalid or expired.
    """
    result = await auth_service.refresh_access_token(request.refresh_token)

    if not result:
        logger.warning("Token refresh failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    access_token, new_refresh_token = result

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: User = Depends(get_current_user)) -> UserResponse:
    """Get the current authenticated user's information.

    Args:
        current_user: The authenticated user (from JWT token).

    Returns:
        UserResponse with the authenticated user's information.
    """
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        is_active=current_user.is_active,
        is_admin=current_user.is_admin,
    )
