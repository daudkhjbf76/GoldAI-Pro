"""JWT token generation, validation, and claim management for GoldAI."""
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

import jwt

from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)

# Secrets and algorithms - these should be configured via environment
SECRET_KEY = settings.SECRET_KEY
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token with optional custom expiration.

    Args:
        data: Dictionary of claims to encode in the token.
        expires_delta: Optional custom expiration duration; defaults to 30 minutes.

    Returns:
        A JWT token string.

    Raises:
        ValueError: If encoding fails.
    """
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire, "type": "access"})

    try:
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt
    except Exception as exc:
        logger.exception("Failed to create access token: %s", exc)
        raise ValueError("Token encoding failed") from exc


def create_refresh_token(data: Dict[str, Any]) -> str:
    """Create a JWT refresh token for obtaining new access tokens.

    Args:
        data: Dictionary of claims (typically user_id) to encode in the token.

    Returns:
        A JWT refresh token string.

    Raises:
        ValueError: If encoding fails.
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})

    try:
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt
    except Exception as exc:
        logger.exception("Failed to create refresh token: %s", exc)
        raise ValueError("Token encoding failed") from exc


def verify_token(token: str, token_type: str = "access") -> Optional[Dict[str, Any]]:
    """Verify and decode a JWT token, checking its type and expiration.

    Args:
        token: The JWT token string to verify.
        token_type: Expected token type ("access" or "refresh").

    Returns:
        Dictionary of token claims if valid; None if invalid or expired.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        # Verify token type matches
        if payload.get("type") != token_type:
            logger.warning("Token type mismatch: expected %s, got %s", token_type, payload.get("type"))
            return None

        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        return None
    except jwt.InvalidTokenError as exc:
        logger.warning("Invalid token: %s", exc)
        return None
    except Exception as exc:
        logger.exception("Unexpected error verifying token: %s", exc)
        return None
