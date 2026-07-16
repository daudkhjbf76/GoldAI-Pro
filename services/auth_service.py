"""Authentication service for user registration, login, and token refresh."""
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.user import User
from utils.security import hash_password, verify_password
from utils.jwt_handler import create_access_token, create_refresh_token, verify_token
from utils.logger import get_logger

logger = get_logger(__name__)


class AuthService:
    """Service layer for authentication operations.

    Provides methods for user registration, login, token validation, and refresh.
    Uses dependency injection for database sessions.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initialize the authentication service with a database session.

        Args:
            session: AsyncSession for database operations.
        """
        self.session = session

    async def register_user(self, email: str, password: str) -> Optional[User]:
        """Register a new user with email and password.

        Args:
            email: User email address (must be unique).
            password: Plain-text password (will be hashed before storage).

        Returns:
            The newly created User instance, or None if registration fails.
        """
        try:
            # Check if user already exists
            stmt = select(User).where(User.email == email)
            result = await self.session.execute(stmt)
            existing_user = result.scalar_one_or_none()

            if existing_user:
                logger.warning("Registration failed: email %s already exists", email)
                return None

            # Create new user with hashed password
            hashed_pwd = hash_password(password)
            new_user = User(email=email, hashed_password=hashed_pwd)

            self.session.add(new_user)
            await self.session.flush()  # Get the new ID without committing
            logger.info("User registered successfully: %s (id=%s)", email, new_user.id)
            return new_user

        except Exception as exc:
            logger.exception("Error during user registration: %s", exc)
            return None

    async def authenticate_user(self, email: str, password: str) -> Optional[User]:
        """Authenticate a user by email and password.

        Args:
            email: User email address.
            password: Plain-text password to verify.

        Returns:
            The User instance if credentials are valid and active; None otherwise.
        """
        try:
            stmt = select(User).where(User.email == email)
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()

            if not user:
                logger.warning("Authentication failed: user %s not found", email)
                return None

            if not user.is_active:
                logger.warning("Authentication failed: user %s is inactive", email)
                return None

            if not verify_password(password, user.hashed_password):
                logger.warning("Authentication failed: invalid password for user %s", email)
                return None

            logger.info("User authenticated successfully: %s", email)
            return user

        except Exception as exc:
            logger.exception("Error during user authentication: %s", exc)
            return None

    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """Retrieve a user by ID.

        Args:
            user_id: The user's ID.

        Returns:
            The User instance if found and active; None otherwise.
        """
        try:
            stmt = select(User).where(User.id == user_id)
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()

            if user and not user.is_active:
                logger.warning("User %s is inactive", user_id)
                return None

            return user

        except Exception as exc:
            logger.exception("Error retrieving user %s: %s", user_id, exc)
            return None

    def create_tokens(self, user_id: int, email: str) -> Tuple[str, str]:
        """Create access and refresh tokens for a user.

        Args:
            user_id: The user's ID.
            email: The user's email.

        Returns:
            Tuple of (access_token, refresh_token).
        """
        data = {"sub": str(user_id), "email": email}
        access_token = create_access_token(data)
        refresh_token = create_refresh_token(data)
        return access_token, refresh_token

    async def refresh_access_token(self, refresh_token: str) -> Optional[Tuple[str, str]]:
        """Create new tokens using a valid refresh token.

        Args:
            refresh_token: The refresh token to validate.

        Returns:
            Tuple of (new_access_token, new_refresh_token) if valid; None if invalid/expired.
        """
        try:
            payload = verify_token(refresh_token, token_type="refresh")
            if not payload:
                logger.warning("Refresh token invalid or expired")
                return None

            user_id = int(payload.get("sub"))
            email = payload.get("email")

            user = await self.get_user_by_id(user_id)
            if not user:
                logger.warning("User not found for token refresh: %s", user_id)
                return None

            new_access, new_refresh = self.create_tokens(user_id, email)
            logger.info("Tokens refreshed for user %s", user_id)
            return new_access, new_refresh

        except Exception as exc:
            logger.exception("Error during token refresh: %s", exc)
            return None
