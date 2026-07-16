"""Pydantic data models for authentication requests and responses."""
from pydantic import BaseModel, EmailStr, ConfigDict, Field


class UserRegisterRequest(BaseModel):
    """Schema for user registration request."""

    email: EmailStr = Field(..., description="User email address")
    password: str = Field(..., min_length=8, description="Password (minimum 8 characters)")


class UserLoginRequest(BaseModel):
    """Schema for user login request."""

    email: EmailStr = Field(..., description="User email address")
    password: str = Field(..., description="User password")


class TokenRefreshRequest(BaseModel):
    """Schema for token refresh request."""

    refresh_token: str = Field(..., description="Refresh token to exchange for new access token")


class TokenResponse(BaseModel):
    """Schema for token response (both login and refresh)."""

    access_token: str = Field(..., description="JWT access token")
    refresh_token: str = Field(..., description="JWT refresh token")
    token_type: str = Field(default="bearer", description="Token type")


class UserResponse(BaseModel):
    """Schema for user information response."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="User ID")
    email: str = Field(..., description="User email")
    is_active: bool = Field(..., description="Whether the user account is active")
    is_admin: bool = Field(..., description="Whether the user is an administrator")


class UserPreferencesResponse(BaseModel):
    """Schema for returning user preferences like rule pass thresholds."""

    signal_pass_rate_threshold: float = Field(..., description="Minimum rule pass rate (0-100)")


class UserPreferencesUpdate(BaseModel):
    """Schema for updating user preferences."""

    signal_pass_rate_threshold: float | None = Field(None, description="Minimum rule pass rate (0-100)")
