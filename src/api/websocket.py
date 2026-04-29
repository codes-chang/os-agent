"""WebSocket connection manager for real-time chat.

This module provides the ConnectionManager class that handles
WebSocket connections for real-time agent interaction.
"""

import logging
from typing import List, Set, Optional

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manager for WebSocket connections.

    This class maintains active WebSocket connections and provides
    methods for broadcasting messages to connected clients.
    """

    def __init__(self) -> None:
        """Initialize the connection manager."""
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        """Accept a new WebSocket connection.

        Args:
            websocket: The WebSocket connection to accept
        """
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"New WebSocket connection. Total active: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection.

        Args:
            websocket: The WebSocket connection to remove
        """
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket disconnected. Total active: {len(self.active_connections)}")

    async def send_personal_message(self, message: dict, websocket: WebSocket) -> None:
        """Send a message to a specific WebSocket connection.

        Args:
            message: The message dictionary to send
            websocket: The specific WebSocket connection to send to
        """
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Error sending message to WebSocket: {e}")
            self.disconnect(websocket)

    async def broadcast(self, message: dict) -> None:
        """Broadcast a message to all active WebSocket connections.

        Args:
            message: The message dictionary to broadcast
        """
        disconnected: List[WebSocket] = []

        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting to connection: {e}")
                disconnected.append(connection)

        # Remove disconnected WebSockets
        for connection in disconnected:
            self.disconnect(connection)

    def get_connection_count(self) -> int:
        """Get the number of active connections.

        Returns:
            Number of active WebSocket connections
        """
        return len(self.active_connections)

    async def close_all(self) -> None:
        """Close all active WebSocket connections.

        This is typically called during application shutdown.
        """
        for connection in self.active_connections[:]:
            try:
                await connection.close()
            except Exception:
                pass
            self.disconnect(connection)

        logger.info("All WebSocket connections closed")


# Global connection manager instance
manager = ConnectionManager()


__all__ = ["ConnectionManager", "manager"]
