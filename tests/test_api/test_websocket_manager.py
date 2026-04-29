"""Tests for the WebSocket connection manager."""

import importlib.util
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest


MODULE_PATH = Path(__file__).resolve().parents[2] / "src" / "api" / "websocket.py"
MODULE_SPEC = importlib.util.spec_from_file_location("test_api_websocket_module", MODULE_PATH)
websocket_module = importlib.util.module_from_spec(MODULE_SPEC)
assert MODULE_SPEC.loader is not None
MODULE_SPEC.loader.exec_module(websocket_module)

ConnectionManager = websocket_module.ConnectionManager


@pytest.mark.asyncio
async def test_connect_accepts_and_tracks_websocket():
    """Connecting a client should accept the socket and store it."""
    manager = ConnectionManager()
    websocket = MagicMock()
    websocket.accept = AsyncMock()

    await manager.connect(websocket)

    websocket.accept.assert_awaited_once()
    assert manager.active_connections == [websocket]


def test_disconnect_removes_known_websocket():
    """Disconnect should remove tracked websockets without errors."""
    manager = ConnectionManager()
    websocket = MagicMock()
    manager.active_connections.append(websocket)

    manager.disconnect(websocket)

    assert manager.active_connections == []


@pytest.mark.asyncio
async def test_send_personal_message_disconnects_failed_websocket():
    """A socket that fails to send should be removed from the pool."""
    manager = ConnectionManager()
    websocket = MagicMock()
    websocket.send_json = AsyncMock(side_effect=RuntimeError("broken"))
    manager.active_connections.append(websocket)

    await manager.send_personal_message({"type": "ping"}, websocket)

    assert websocket not in manager.active_connections


@pytest.mark.asyncio
async def test_broadcast_keeps_healthy_connections_and_prunes_failed_ones():
    """Broadcast should continue past failures and clean up broken sockets."""
    manager = ConnectionManager()
    healthy = MagicMock()
    healthy.send_json = AsyncMock()
    broken = MagicMock()
    broken.send_json = AsyncMock(side_effect=RuntimeError("broken"))
    manager.active_connections.extend([healthy, broken])

    await manager.broadcast({"type": "response"})

    healthy.send_json.assert_awaited_once_with({"type": "response"})
    assert healthy in manager.active_connections
    assert broken not in manager.active_connections


@pytest.mark.asyncio
async def test_close_all_closes_every_connection_and_clears_state():
    """Shutdown should close every tracked WebSocket connection."""
    manager = ConnectionManager()
    first = MagicMock()
    first.close = AsyncMock()
    second = MagicMock()
    second.close = AsyncMock()
    manager.active_connections.extend([first, second])

    await manager.close_all()

    first.close.assert_awaited_once()
    second.close.assert_awaited_once()
    assert manager.get_connection_count() == 0
