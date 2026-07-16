"""Tests for authentication service and API routes."""
import pytest
from httpx import AsyncClient

from backend.app import app
from utils.security import hash_password, verify_password
from utils.jwt_handler import create_access_token, create_refresh_token, verify_token


class TestPasswordHashing:
    """Test password hashing and verification utilities."""

    def test_hash_password_creates_valid_hash(self) -> None:
        """Verify that hash_password creates a valid bcrypt hash."""
        password = "SecurePassword123!"
        hashed = hash_password(password)

        assert hashed != password
        assert len(hashed) > 0
        assert verify_password(password, hashed)

    def test_verify_password_rejects_wrong_password(self) -> None:
        """Verify that verify_password rejects incorrect passwords."""
        password = "CorrectPassword"
        wrong_password = "WrongPassword"
        hashed = hash_password(password)

        assert not verify_password(wrong_password, hashed)


class TestJWTHandler:
    """Test JWT token creation, verification, and refresh."""

    def test_create_access_token_returns_valid_token(self) -> None:
        """Verify that access tokens are created and can be decoded."""
        data = {"sub": "1", "email": "test@example.com"}
        token = create_access_token(data)

        assert isinstance(token, str)
        assert len(token) > 0

        payload = verify_token(token, token_type="access")
        assert payload is not None
        assert payload.get("sub") == "1"
        assert payload.get("email") == "test@example.com"

    def test_create_refresh_token_returns_valid_token(self) -> None:
        """Verify that refresh tokens are created and can be decoded."""
        data = {"sub": "1", "email": "test@example.com"}
        token = create_refresh_token(data)

        assert isinstance(token, str)
        payload = verify_token(token, token_type="refresh")
        assert payload is not None
        assert payload.get("sub") == "1"

    def test_verify_token_rejects_wrong_type(self) -> None:
        """Verify that token type validation works correctly."""
        data = {"sub": "1", "email": "test@example.com"}
        access_token = create_access_token(data)

        # Try to verify as refresh token (wrong type)
        payload = verify_token(access_token, token_type="refresh")
        assert payload is None

    def test_verify_token_returns_none_for_invalid_token(self) -> None:
        """Verify that invalid tokens are rejected."""
        payload = verify_token("invalid.token.here", token_type="access")
        assert payload is None


@pytest.mark.asyncio
class TestAuthEndpoints:
    """Test authentication API endpoints."""

    async def test_register_creates_user(self, override_get_session) -> None:
        """Verify that POST /api/v1/auth/register creates a new user."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "newuser@example.com",
                    "password": "SecurePassword123!",
                },
            )

        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert "id" in data
        assert data["is_active"] is True

    async def test_register_rejects_duplicate_email(self, override_get_session) -> None:
        """Verify that registering with an existing email fails."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register first user
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "duplicate@example.com",
                    "password": "SecurePassword123!",
                },
            )

            # Try to register with same email
            response = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "duplicate@example.com",
                    "password": "AnotherPassword123!",
                },
            )

        assert response.status_code == 400

    async def test_login_returns_tokens(self, override_get_session) -> None:
        """Verify that POST /api/v1/auth/login returns valid tokens."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register user
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "logintest@example.com",
                    "password": "SecurePassword123!",
                },
            )

            # Login
            response = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "logintest@example.com",
                    "password": "SecurePassword123!",
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_rejects_invalid_credentials(self, override_get_session) -> None:
        """Verify that login fails with incorrect password."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register user
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "credtest@example.com",
                    "password": "SecurePassword123!",
                },
            )

            # Try to login with wrong password
            response = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "credtest@example.com",
                    "password": "WrongPassword123!",
                },
            )

        assert response.status_code == 401

    async def test_get_current_user_requires_token(self, override_get_session) -> None:
        """Verify that GET /api/v1/auth/me requires a valid token."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Call without token
            response = await client.get("/api/v1/auth/me")

        assert response.status_code == 401

    async def test_get_current_user_with_valid_token(self, override_get_session) -> None:
        """Verify that GET /api/v1/auth/me returns user info with valid token."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "metest@example.com",
                    "password": "SecurePassword123!",
                },
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "metest@example.com",
                    "password": "SecurePassword123!",
                },
            )

            access_token = login_response.json()["access_token"]

            # Get current user
            response = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "metest@example.com"
