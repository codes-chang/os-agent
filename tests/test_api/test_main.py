"""Tests for the FastAPI main application."""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from src.api.main import app, pending_confirmations, servers
from src.api.schemas import ChatRequest, ServerInfo


@pytest.fixture
def client():
    """Create a test client for the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def clear_state():
    """Clear global state before each test."""
    pending_confirmations.clear()
    servers.clear()
    yield
    pending_confirmations.clear()
    servers.clear()


class TestHealthEndpoint:
    """Tests for /health endpoint."""

    def test_health_check(self, client):
        """Test health check returns healthy status."""
        response = client.get("/health")
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "healthy"
        assert data["version"] == "0.1.0"
        assert "timestamp" in data


class TestChatEndpoint:
    """Tests for /api/v1/chat endpoint."""

    @patch("src.api.main.run_agent_async")
    async def test_chat_success(self, mock_run_agent, client, clear_state):
        """Test successful chat request processing."""
        # Mock the agent response
        mock_run_agent.return_value = {
            "final_response": "Disk usage is at 45%",
            "intent": "disk_monitor",
            "intent_confidence": 0.93,
            "intent_reasoning": "Rule parser matched disk usage request",
            "risk_level": "SAFE",
            "confirmation_required": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "user_confirmed": False,
            "tool_results": [],
            "execution_plan": [],
            "error": None,
        }

        response = client.post(
            "/api/v1/chat",
            json={
                "message": "Check disk usage",
                "session_id": "test-session-123",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["response"] == "Disk usage is at 45%"
        assert data["intent"] == "disk_monitor"
        assert data["intent_confidence"] == 0.93
        assert data["intent_reasoning"] == "Rule parser matched disk usage request"
        assert data["risk_level"] == "SAFE"
        assert data["confirmation_required"] is False
        assert data["needs_clarification"] is False
        assert data["resolution_source"] == "intent_parser"
        assert data["session_id"] == "test-session-123"

    @patch("src.api.main.run_agent_async")
    async def test_chat_without_session_id(self, mock_run_agent, client, clear_state):
        """Test chat request generates session ID if not provided."""
        mock_run_agent.return_value = {
            "final_response": "OK",
            "intent": "unknown",
            "risk_level": "SAFE",
            "confirmation_required": False,
            "user_confirmed": False,
            "tool_results": [],
            "execution_plan": [],
            "error": None,
        }

        response = client.post(
            "/api/v1/chat",
            json={"message": "hello"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "session_id" in data
        assert len(data["session_id"]) > 0

    @patch("src.api.main.run_agent_async")
    async def test_chat_with_confirmation_required(self, mock_run_agent, client, clear_state):
        """Test chat request that requires confirmation."""
        mock_run_agent.return_value = {
            "final_response": "This operation requires confirmation",
            "intent": "user_delete",
            "risk_level": "HIGH",
            "confirmation_required": True,
            "user_confirmed": False,
            "tool_results": [],
            "execution_plan": [{"action": "delete_user", "username": "testuser"}],
            "error": None,
        }

        response = client.post(
            "/api/v1/chat",
            json={
                "message": "Delete user testuser",
                "session_id": "confirm-session",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["confirmation_required"] is True
        assert data["risk_level"] == "HIGH"

        # Check that confirmation was stored
        assert "confirm-session" in pending_confirmations


class TestConfirmationEndpoint:
    """Tests for /api/v1/confirm endpoint."""

    def test_confirm_operation_success(self, client, clear_state):
        """Test confirming an operation."""
        # Set up a pending confirmation
        pending_confirmations["test-session"] = {
            "result": {"intent": "user_delete"},
            "expires_at": datetime.now().timestamp() + 300,
        }

        response = client.post(
            "/api/v1/confirm",
            json={
                "session_id": "test-session",
                "confirmed": True,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["execution_started"] is True

    def test_confirm_operation_cancel(self, client, clear_state):
        """Test cancelling an operation."""
        pending_confirmations["test-session"] = {
            "result": {"intent": "user_delete"},
            "expires_at": datetime.now().timestamp() + 300,
        }

        response = client.post(
            "/api/v1/confirm",
            json={
                "session_id": "test-session",
                "confirmed": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["execution_started"] is False

    def test_confirm_no_pending(self, client, clear_state):
        """Test confirming when no pending confirmation exists."""
        response = client.post(
            "/api/v1/confirm",
            json={
                "session_id": "nonexistent",
                "confirmed": True,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False

    def test_confirm_expired(self, client, clear_state):
        """Test confirming an expired confirmation."""
        pending_confirmations["expired-session"] = {
            "result": {"intent": "user_delete"},
            "expires_at": datetime.now().timestamp() - 100,  # Expired
        }

        response = client.post(
            "/api/v1/confirm",
            json={
                "session_id": "expired-session",
                "confirmed": True,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is False
        assert "expired" in data["message"].lower()


class TestServersEndpoints:
    """Tests for server management endpoints."""

    def test_list_servers_empty(self, client, clear_state):
        """Test listing servers when none are configured."""
        response = client.get("/api/v1/servers")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_server(self, client, clear_state):
        """Test creating a new server configuration."""
        response = client.post(
            "/api/v1/servers",
            json={
                "hostname": "test-server.local",
                "port": 22,
                "username": "admin",
                "name": "Test Server",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["hostname"] == "test-server.local"
        assert data["username"] == "admin"
        assert data["name"] == "Test Server"
        assert "id" in data

    def test_create_server_without_name(self, client, clear_state):
        """Test creating a server without a friendly name."""
        response = client.post(
            "/api/v1/servers",
            json={
                "hostname": "test-server.local",
                "username": "admin",
            },
        )

        assert response.status_code == 200
        data = response.json()
        # Name should default to hostname
        assert data["name"] == "test-server.local"

    def test_list_servers_with_servers(self, client, clear_state):
        """Test listing servers after creating some."""
        # Create two servers
        client.post(
            "/api/v1/servers",
            json={"hostname": "server1.local", "username": "admin"},
        )
        client.post(
            "/api/v1/servers",
            json={"hostname": "server2.local", "username": "admin"},
        )

        response = client.get("/api/v1/servers")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2

    def test_delete_server(self, client, clear_state):
        """Test deleting a server."""
        # Create a server
        create_response = client.post(
            "/api/v1/servers",
            json={"hostname": "to-delete.local", "username": "admin"},
        )
        server_id = create_response.json()["id"]

        # Delete it
        delete_response = client.delete(f"/api/v1/servers/{server_id}")
        assert delete_response.status_code == 204

        # Verify it's gone
        list_response = client.get("/api/v1/servers")
        assert len(list_response.json()) == 0

    def test_delete_nonexistent_server(self, client, clear_state):
        """Test deleting a server that doesn't exist."""
        response = client.delete("/api/v1/servers/nonexistent-id")
        assert response.status_code == 404


class TestVoiceEndpoint:
    """Tests for voice transcription endpoint."""

    def test_transcribe_voice(self, client, clear_state):
        """Test voice transcription endpoint."""
        response = client.post(
            "/api/v1/voice/transcribe",
            files={"audio_data": ("test.wav", b"fake-audio-bytes", "audio/wav")},
            data={"language": "en"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "text" in data
        assert "confidence" in data
        assert data["language"] == "en"


class TestWebsocket:
    """Tests for WebSocket endpoint."""

    @pytest.mark.asyncio
    @patch("src.api.main.run_agent_async")
    async def test_websocket_connection(self, mock_run_agent):
        """Test WebSocket connection and message exchange."""
        from fastapi.testclient import TestClient

        mock_run_agent.return_value = {
            "final_response": "Test response",
            "intent": "unknown",
            "risk_level": "SAFE",
            "confirmation_required": False,
            "tool_results": [],
            "error": None,
        }

        with TestClient(app) as client:
            with client.websocket_connect("/ws/chat") as websocket:
                # Send a message
                websocket.send_json({
                    "message": "Hello",
                    "session_id": "ws-session",
                })

                # Receive acknowledgment
                ack = websocket.receive_json()
                assert ack["type"] == "ack"

                # Receive response
                response = websocket.receive_json()
                assert response["type"] == "response"
                assert response["response"] == "Test response"
