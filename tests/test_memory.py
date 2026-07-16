"""Comprehensive tests for memory system functionality.

Tests cover:
- Memory CRUD operations
- Category and importance filtering
- Context building
- Memory statistics
- Authorization checks
"""

import pytest
from httpx import AsyncClient

from backend.app import app


class TestMemoryEndpoints:
    """Test suite for memory API endpoints."""

    @pytest.mark.asyncio
    async def test_create_memory_success(self, test_session, override_get_session):
        """Test successful memory creation."""
        # Create and authenticate user
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Register user
            reg_response = await client.post(
                "/api/v1/auth/register",
                json={"email": "memory@example.com", "password": "SecurePass123!"},
            )
            assert reg_response.status_code == 201

            # Login
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "memory@example.com", "password": "SecurePass123!"},
            )
            assert login_response.status_code == 200
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat first
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Memory Test Chat"},
                headers=headers,
            )
            assert chat_response.status_code == 201
            chat_id = chat_response.json()["id"]

            # Create memory
            response = await client.post(
                f"/api/v1/memory/{chat_id}",
                json={
                    "content": "BOS detected at level 1.2500",
                    "category": "pattern",
                    "importance": 8,
                },
                headers=headers,
            )

            assert response.status_code == 201
            data = response.json()
            assert data["content"] == "BOS detected at level 1.2500"
            assert data["category"] == "pattern"
            assert data["importance"] == 8
            assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_list_memories(self, test_session, override_get_session):
        """Test listing memories with filters."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "list@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "list@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "List Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            # Create multiple memories
            for i in range(3):
                await client.post(
                    f"/api/v1/memory/{chat_id}",
                    json={
                        "content": f"Memory {i}",
                        "category": "pattern" if i % 2 == 0 else "rule",
                        "importance": 5 + i,
                    },
                    headers=headers,
                )

            # List all memories
            response = await client.get(
                "/api/v1/memory",
                headers=headers,
            )

            assert response.status_code == 200
            memories = response.json()
            assert len(memories) == 3

            # List filtered by category
            response = await client.get(
                "/api/v1/memory?category=pattern",
                headers=headers,
            )
            assert response.status_code == 200
            memories = response.json()
            assert len(memories) == 2

            # List filtered by min importance
            response = await client.get(
                "/api/v1/memory?min_importance=7",
                headers=headers,
            )
            assert response.status_code == 200
            memories = response.json()
            assert len(memories) == 1

    @pytest.mark.asyncio
    async def test_get_memory(self, test_session, override_get_session):
        """Test retrieving a specific memory."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "get@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "get@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat and memory
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Get Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            create_response = await client.post(
                f"/api/v1/memory/{chat_id}",
                json={
                    "content": "Liquidity at 1.2400",
                    "category": "signal",
                    "importance": 9,
                },
                headers=headers,
            )
            memory_id = create_response.json()["id"]

            # Get memory
            response = await client.get(
                f"/api/v1/memory/{memory_id}",
                headers=headers,
            )

            assert response.status_code == 200
            data = response.json()
            assert data["id"] == memory_id
            assert data["content"] == "Liquidity at 1.2400"
            assert data["category"] == "signal"

    @pytest.mark.asyncio
    async def test_update_memory(self, test_session, override_get_session):
        """Test updating a memory."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "update@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "update@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat and memory
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Update Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            create_response = await client.post(
                f"/api/v1/memory/{chat_id}",
                json={
                    "content": "Original content",
                    "category": "trade",
                    "importance": 5,
                },
                headers=headers,
            )
            memory_id = create_response.json()["id"]

            # Update memory
            response = await client.patch(
                f"/api/v1/memory/{memory_id}",
                json={
                    "content": "Updated content",
                    "importance": 8,
                },
                headers=headers,
            )

            assert response.status_code == 200
            data = response.json()
            assert data["content"] == "Updated content"
            assert data["importance"] == 8

    @pytest.mark.asyncio
    async def test_delete_memory(self, test_session, override_get_session):
        """Test deleting a memory."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "delete@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "delete@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat and memory
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Delete Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            create_response = await client.post(
                f"/api/v1/memory/{chat_id}",
                json={
                    "content": "To be deleted",
                    "category": "general",
                    "importance": 3,
                },
                headers=headers,
            )
            memory_id = create_response.json()["id"]

            # Delete memory
            response = await client.delete(
                f"/api/v1/memory/{memory_id}",
                headers=headers,
            )

            assert response.status_code == 204

            # Verify it's marked as inactive
            get_response = await client.get(
                "/api/v1/memory",
                headers=headers,
            )
            memories = get_response.json()
            # Should not appear in active list after soft delete
            assert len(memories) == 0

    @pytest.mark.asyncio
    async def test_memory_authorization(self, test_session, override_get_session):
        """Test memory authorization checks."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Create two users
            await client.post(
                "/api/v1/auth/register",
                json={"email": "auth1@example.com", "password": "SecurePass123!"},
            )
            await client.post(
                "/api/v1/auth/register",
                json={"email": "auth2@example.com", "password": "SecurePass123!"},
            )

            # Login both users
            login1 = await client.post(
                "/api/v1/auth/login",
                json={"email": "auth1@example.com", "password": "SecurePass123!"},
            )
            token1 = login1.json()["access_token"]

            login2 = await client.post(
                "/api/v1/auth/login",
                json={"email": "auth2@example.com", "password": "SecurePass123!"},
            )
            token2 = login2.json()["access_token"]

            # User 1 creates chat and memory
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Auth Test Chat"},
                headers={"Authorization": f"Bearer {token1}"},
            )
            chat_id = chat_response.json()["id"]

            create_response = await client.post(
                f"/api/v1/memory/{chat_id}",
                json={
                    "content": "User 1 memory",
                    "category": "rule",
                    "importance": 5,
                },
                headers={"Authorization": f"Bearer {token1}"},
            )
            memory_id = create_response.json()["id"]

            # User 2 tries to access User 1's memory
            response = await client.get(
                f"/api/v1/memory/{memory_id}",
                headers={"Authorization": f"Bearer {token2}"},
            )

            assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_memory_stats(self, test_session, override_get_session):
        """Test memory statistics retrieval."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "stats@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "stats@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Stats Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            # Create memories with different categories
            for category in ["pattern", "rule", "trade"]:
                for importance in [5, 7, 9]:
                    await client.post(
                        f"/api/v1/memory/{chat_id}",
                        json={
                            "content": f"{category} {importance}",
                            "category": category,
                            "importance": importance,
                        },
                        headers=headers,
                    )

            # Get stats
            response = await client.get(
                "/api/v1/memory/stats/summary",
                headers=headers,
            )

            assert response.status_code == 200
            stats = response.json()
            assert stats["total"] == 9
            assert stats["by_category"]["pattern"] == 3
            assert stats["by_category"]["rule"] == 3
            assert stats["by_category"]["trade"] == 3
            assert stats["by_importance"]["5"] == 3
            assert stats["by_importance"]["7"] == 3
            assert stats["by_importance"]["9"] == 3

    @pytest.mark.asyncio
    async def test_memory_context_building(self, test_session, override_get_session):
        """Test memory context building for LLM prompts."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "context@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "context@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Context Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            # Create memories
            for i in range(5):
                await client.post(
                    f"/api/v1/memory/{chat_id}",
                    json={
                        "content": f"Memory content {i}",
                        "category": "pattern",
                        "importance": 5 + i,
                    },
                    headers=headers,
                )

            # Build context
            response = await client.get(
                f"/api/v1/memory/context/{chat_id}",
                headers=headers,
            )

            assert response.status_code == 200
            data = response.json()
            assert "RELEVANT MEMORIES" in data["context"]
            assert data["memory_count"] > 0
            assert "Memory content" in data["context"]

    @pytest.mark.asyncio
    async def test_importance_validation(self, test_session, override_get_session):
        """Test importance level validation."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "importance@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "importance@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Importance Test Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            # Try to create memory with invalid importance (should be clamped)
            response = await client.post(
                f"/api/v1/memory/{chat_id}",
                json={
                    "content": "Test memory",
                    "importance": 15,  # Out of range
                },
                headers=headers,
            )

            # Request should fail validation
            assert response.status_code == 422  # Validation error

    @pytest.mark.asyncio
    async def test_empty_memory_context(self, test_session, override_get_session):
        """Test memory context building with no memories."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            # Setup
            await client.post(
                "/api/v1/auth/register",
                json={"email": "empty@example.com", "password": "SecurePass123!"},
            )
            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "empty@example.com", "password": "SecurePass123!"},
            )
            token = login_response.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # Create chat (no memories)
            chat_response = await client.post(
                "/api/v1/chats",
                json={"title": "Empty Context Chat"},
                headers=headers,
            )
            chat_id = chat_response.json()["id"]

            # Build context with no memories
            response = await client.get(
                f"/api/v1/memory/context/{chat_id}",
                headers=headers,
            )

            assert response.status_code == 200
            data = response.json()
            assert data["context"] == ""
            assert data["memory_count"] == 0
