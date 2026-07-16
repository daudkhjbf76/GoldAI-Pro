"""Tests for chat system including models, service, and API routes."""
import pytest
from httpx import AsyncClient

from backend.app import app
from models.chat import MessageRole


@pytest.mark.asyncio
class TestChatEndpoints:
    """Test chat API endpoints."""

    async def test_create_chat_success(self, override_get_session) -> None:
        """Verify that POST /api/v1/chats creates a new chat."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "chatuser@example.com", "password": "SecurePassword123!"},
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "chatuser@example.com", "password": "SecurePassword123!"},
            )

            access_token = login_response.json()["access_token"]

            # Create chat
            response = await client.post(
                "/api/v1/chats",
                json={"title": "Test Chat", "description": "A test chat session"},
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Test Chat"
        assert data["description"] == "A test chat session"
        assert data["is_active"] is True
        assert "id" in data

    async def test_list_user_chats(self, override_get_session) -> None:
        """Verify that GET /api/v1/chats lists user's chats."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "listchats@example.com", "password": "SecurePassword123!"},
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "listchats@example.com", "password": "SecurePassword123!"},
            )

            access_token = login_response.json()["access_token"]

            # Create multiple chats
            for i in range(3):
                await client.post(
                    "/api/v1/chats",
                    json={"title": f"Chat {i+1}"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )

            # List chats
            response = await client.get(
                "/api/v1/chats",
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3
        assert all(chat["is_active"] is True for chat in data)

    async def test_get_chat_with_messages(self, override_get_session) -> None:
        """Verify that GET /api/v1/chats/{id} returns chat with messages."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "getchat@example.com", "password": "SecurePassword123!"},
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "getchat@example.com", "password": "SecurePassword123!"},
            )

            access_token = login_response.json()["access_token"]

            # Create chat
            create_response = await client.post(
                "/api/v1/chats",
                json={"title": "Message Test Chat"},
                headers={"Authorization": f"Bearer {access_token}"},
            )

            chat_id = create_response.json()["id"]

            # Send a message
            await client.post(
                f"/api/v1/chats/{chat_id}/messages",
                json={"content": "Hello, AI!", "metadata": None},
                headers={"Authorization": f"Bearer {access_token}"},
            )

            # Get chat with messages
            response = await client.get(
                f"/api/v1/chats/{chat_id}",
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == chat_id
        assert data["title"] == "Message Test Chat"
        assert len(data["messages"]) == 1
        assert data["messages"][0]["content"] == "Hello, AI!"
        assert data["messages"][0]["role"] == "user"

    async def test_send_message_to_chat(self, override_get_session) -> None:
        """Verify that POST /api/v1/chats/{id}/messages sends a message."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "sendmsg@example.com", "password": "SecurePassword123!"},
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "sendmsg@example.com", "password": "SecurePassword123!"},
            )

            access_token = login_response.json()["access_token"]

            # Create chat
            create_response = await client.post(
                "/api/v1/chats",
                json={"title": "Send Message Chat"},
                headers={"Authorization": f"Bearer {access_token}"},
            )

            chat_id = create_response.json()["id"]

            # Send message
            response = await client.post(
                f"/api/v1/chats/{chat_id}/messages",
                json={"content": "This is a test message", "metadata": '{"type": "test"}'},
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 201
        data = response.json()
        assert data["chat_id"] == chat_id
        assert data["content"] == "This is a test message"
        assert data["role"] == "user"

    async def test_send_message_unauthorized(self, override_get_session) -> None:
        """Verify that messages cannot be sent to someone else's chat."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Create two users
            await client.post(
                "/api/v1/auth/register",
                json={"email": "user1@example.com", "password": "SecurePassword123!"},
            )

            await client.post(
                "/api/v1/auth/register",
                json={"email": "user2@example.com", "password": "SecurePassword123!"},
            )

            # User 1 logs in and creates chat
            login1 = await client.post(
                "/api/v1/auth/login",
                json={"email": "user1@example.com", "password": "SecurePassword123!"},
            )

            token1 = login1.json()["access_token"]

            create_response = await client.post(
                "/api/v1/chats",
                json={"title": "User1 Chat"},
                headers={"Authorization": f"Bearer {token1}"},
            )

            chat_id = create_response.json()["id"]

            # User 2 logs in and tries to send message to user1's chat
            login2 = await client.post(
                "/api/v1/auth/login",
                json={"email": "user2@example.com", "password": "SecurePassword123!"},
            )

            token2 = login2.json()["access_token"]

            response = await client.post(
                f"/api/v1/chats/{chat_id}/messages",
                json={"content": "Hacked!"},
                headers={"Authorization": f"Bearer {token2}"},
            )

        assert response.status_code == 404

    async def test_update_chat_title(self, override_get_session) -> None:
        """Verify that PATCH /api/v1/chats/{id} updates chat title."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "updatechat@example.com", "password": "SecurePassword123!"},
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "updatechat@example.com", "password": "SecurePassword123!"},
            )

            access_token = login_response.json()["access_token"]

            # Create chat
            create_response = await client.post(
                "/api/v1/chats",
                json={"title": "Old Title"},
                headers={"Authorization": f"Bearer {access_token}"},
            )

            chat_id = create_response.json()["id"]

            # Update title
            response = await client.patch(
                f"/api/v1/chats/{chat_id}",
                json={"title": "New Title"},
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "New Title"

    async def test_delete_chat(self, override_get_session) -> None:
        """Verify that DELETE /api/v1/chats/{id} deletes a chat."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Register and login
            await client.post(
                "/api/v1/auth/register",
                json={"email": "deletechat@example.com", "password": "SecurePassword123!"},
            )

            login_response = await client.post(
                "/api/v1/auth/login",
                json={"email": "deletechat@example.com", "password": "SecurePassword123!"},
            )

            access_token = login_response.json()["access_token"]

            # Create chat
            create_response = await client.post(
                "/api/v1/chats",
                json={"title": "Chat to Delete"},
                headers={"Authorization": f"Bearer {access_token}"},
            )

            chat_id = create_response.json()["id"]

            # Delete chat
            response = await client.delete(
                f"/api/v1/chats/{chat_id}",
                headers={"Authorization": f"Bearer {access_token}"},
            )

        assert response.status_code == 204

    async def test_get_chat_requires_auth(self, override_get_session) -> None:
        """Verify that chat endpoints require authentication."""
        async with AsyncClient(app=app, base_url="http://testserver") as client:
            # Try to list chats without token
            response = await client.get("/api/v1/chats")

        assert response.status_code == 401
