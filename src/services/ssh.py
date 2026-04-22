"""SSH client pool for remote command execution.

This module provides async SSH client functionality using asyncssh,
including connection pooling and error handling.
"""

from __future__ import annotations

import asyncio
import os
import time
import logging
from typing import List, Optional, Dict, Any, TypedDict
from contextlib import asynccontextmanager

try:
    import asyncssh
except ImportError:
    class _AsyncSSHError(Exception):
        """Fallback asyncssh error."""

    class _AsyncSSHUnavailableModule:
        Error = _AsyncSSHError
        SSHClientConnection = Any

        @staticmethod
        async def connect(*args, **kwargs):
            raise _AsyncSSHError("asyncssh is not installed in this environment")

        @staticmethod
        def read_private_key(path: str):
            raise _AsyncSSHError("asyncssh is not installed in this environment")

    asyncssh = _AsyncSSHUnavailableModule()


logger = logging.getLogger(__name__)


def _is_local_wsl_target(host: str) -> bool:
    """Return True when the target host should fall back to local WSL execution."""
    normalized = (host or "").strip().lower()
    return normalized in {"localhost", "127.0.0.1", "::1"}


async def _execute_via_wsl(
    command: str,
    timeout: int,
) -> SSHResult:
    """Execute a Linux command inside the local Ubuntu WSL distro.

    This is a pragmatic fallback for Windows environments where WSL SSH is
    running but localhost port forwarding is unavailable.
    """
    distro = os.environ.get("WSL_DISTRO_NAME", "Ubuntu")
    start_time = time.time()

    try:
        proc = await asyncio.create_subprocess_exec(
            "wsl",
            "-d",
            distro,
            "--",
            "bash",
            "-lc",
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            duration_ms = int((time.time() - start_time) * 1000)
            return SSHResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"WSL command timed out after {timeout}s",
                command=command,
                duration_ms=duration_ms,
            )

        duration_ms = int((time.time() - start_time) * 1000)
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")

        return SSHResult(
            success=proc.returncode == 0,
            exit_code=proc.returncode,
            stdout=stdout,
            stderr=stderr,
            command=command,
            duration_ms=duration_ms,
        )

    except FileNotFoundError:
        duration_ms = int((time.time() - start_time) * 1000)
        return SSHResult(
            success=False,
            exit_code=-1,
            stdout="",
            stderr="WSL is not available on this machine",
            command=command,
            duration_ms=duration_ms,
        )
    except Exception as e:
        duration_ms = int((time.time() - start_time) * 1000)
        return SSHResult(
            success=False,
            exit_code=-1,
            stdout="",
            stderr=f"WSL execution failed: {str(e)}",
            command=command,
            duration_ms=duration_ms,
        )


class SSHError(Exception):
    """Base exception for SSH-related errors."""
    pass


class SSHConnectionError(SSHError):
    """Exception raised when SSH connection fails."""
    pass


class SSHExecutionError(SSHError):
    """Exception raised when SSH command execution fails."""
    pass


# Re-export SSHResult from graph.state for convenience
from src.graph.state import SSHResult


class SSHClient:
    """Async SSH client for executing remote commands.

    This client handles SSH connections and command execution with proper
    error handling and timeout management.

    Attributes:
        host: The SSH server hostname or IP address
        port: The SSH server port
        username: Username for authentication
        password: Password for authentication (optional if using key)
        key_path: Path to SSH private key file (optional)
        timeout: Connection timeout in seconds
        command_timeout: Default command execution timeout in seconds
    """

    def __init__(
        self,
        host: str,
        port: int = 22,
        username: str = "",
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        timeout: int = 10,
        command_timeout: int = 30,
    ):
        """Initialize SSH client.

        Args:
            host: SSH server hostname or IP
            port: SSH server port (default: 22)
            username: Authentication username
            password: Authentication password (optional)
            key_path: Path to SSH private key (optional)
            timeout: Connection timeout in seconds (default: 10)
            command_timeout: Command execution timeout in seconds (default: 30)
        """
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.key_path = key_path
        self.timeout = timeout
        self.command_timeout = command_timeout
        self._conn: Optional[asyncssh.SSHClientConnection] = None
        self._is_connected = False

    async def connect(self) -> bool:
        """Establish SSH connection to the server.

        Returns:
            True if connection successful, False otherwise

        Raises:
            SSHConnectionError: If connection fails
        """
        try:
            # Prepare connection parameters
            client_keys = None
            if self.key_path:
                # Expand ~ to user home directory
                import os
                expanded_path = os.path.expanduser(self.key_path)
                # Only try to read the key if the file exists
                if os.path.exists(expanded_path):
                    try:
                        client_keys = [asyncssh.read_private_key(expanded_path)]
                    except Exception as e:
                        # Key file exists but can't be read, fall back to password
                        logger.warning(f"Failed to read SSH key {expanded_path}: {e}, using password")

            # Attempt connection
            self._conn = await asyncio.wait_for(
                asyncssh.connect(
                    host=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    client_keys=client_keys,
                    known_hosts=None,  # Disable host key checking for flexibility
                    connect_timeout=self.timeout,
                ),
                timeout=self.timeout,
            )
            self._is_connected = True
            return True

        except asyncio.TimeoutError:
            self._is_connected = False
            raise SSHConnectionError(
                f"Connection to {self.host}:{self.port} timed out after {self.timeout}s"
            )
        except asyncssh.Error as e:
            self._is_connected = False
            raise SSHConnectionError(f"SSH connection failed: {str(e)}")
        except Exception as e:
            self._is_connected = False
            raise SSHConnectionError(f"Connection failed: {str(e)}")

    async def execute(
        self,
        command: str,
        timeout: Optional[int] = None,
    ) -> SSHResult:
        """Execute a command on the remote server.

        Args:
            command: The command to execute
            timeout: Optional timeout override in seconds

        Returns:
            SSHResult containing execution status and output
        """
        if not self._is_connected or self._conn is None:
            # Try to connect if not already connected
            try:
                await self.connect()
            except SSHConnectionError as e:
                if _is_local_wsl_target(self.host):
                    logger.warning(
                        "SSH connection to %s failed (%s); falling back to local WSL execution",
                        self.host,
                        e,
                    )
                    return await _execute_via_wsl(
                        command=command,
                        timeout=timeout if timeout is not None else self.command_timeout,
                    )
                return SSHResult(
                    success=False,
                    exit_code=-1,
                    stdout="",
                    stderr=f"Connection failed: {str(e)}",
                    command=command,
                    duration_ms=0,
                )

        cmd_timeout = timeout if timeout is not None else self.command_timeout
        start_time = time.time()

        try:
            # Execute command with timeout
            result = await asyncio.wait_for(
                self._conn.run(command, check=False),
                timeout=cmd_timeout,
            )

            duration_ms = int((time.time() - start_time) * 1000)

            return SSHResult(
                success=result.exit_status == 0,
                exit_code=result.exit_status,
                stdout=result.stdout,
                stderr=result.stderr,
                command=command,
                duration_ms=duration_ms,
            )

        except asyncio.TimeoutError:
            duration_ms = int((time.time() - start_time) * 1000)
            return SSHResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {cmd_timeout}s",
                command=command,
                duration_ms=duration_ms,
            )
        except asyncssh.Error as e:
            duration_ms = int((time.time() - start_time) * 1000)
            return SSHResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"SSH execution error: {str(e)}",
                command=command,
                duration_ms=duration_ms,
            )
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            return SSHResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Unexpected error: {str(e)}",
                command=command,
                duration_ms=duration_ms,
            )

    async def execute_many(
        self,
        commands: List[str],
        timeout: Optional[int] = None,
    ) -> List[SSHResult]:
        """Execute multiple commands sequentially.

        Args:
            commands: List of commands to execute
            timeout: Optional timeout for each command

        Returns:
            List of SSHResult objects
        """
        results = []
        for command in commands:
            result = await self.execute(command, timeout)
            results.append(result)
        return results

    async def close(self) -> None:
        """Close the SSH connection."""
        if self._conn:
            self._conn.close()
            await self._conn.wait_closed()
            self._conn = None
        self._is_connected = False

    async def __aenter__(self):
        """Async context manager entry."""
        try:
            await self.connect()
        except SSHConnectionError:
            # Connection failed, but we'll still enter the context
            # so execute() can return appropriate error
            pass
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
        return False


class SSHClientPool:
    """Pool of reusable SSH client connections.

    This class manages a pool of SSH clients to avoid the overhead
    of creating new connections for each command.

    Attributes:
        host: The SSH server hostname or IP address
        port: The SSH server port
        username: Username for authentication
        password: Password for authentication
        key_path: Path to SSH private key file
        max_connections: Maximum number of connections to maintain
        connection_timeout: Timeout for establishing connections
        command_timeout: Default timeout for command execution
    """

    def __init__(
        self,
        host: str,
        port: int = 22,
        username: str = "",
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        max_connections: int = 5,
        connection_timeout: int = 10,
        command_timeout: int = 30,
    ):
        """Initialize SSH client pool.

        Args:
            host: SSH server hostname or IP
            port: SSH server port (default: 22)
            username: Authentication username
            password: Authentication password (optional)
            key_path: Path to SSH private key (optional)
            max_connections: Maximum pool size (default: 5)
            connection_timeout: Connection timeout in seconds (default: 10)
            command_timeout: Command execution timeout in seconds (default: 30)
        """
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.key_path = key_path
        self.max_connections = max_connections
        self.connection_timeout = connection_timeout
        self.command_timeout = command_timeout

        self._pool: asyncio.Queue[SSHClient] = asyncio.Queue(max_connections)
        self._initialized = False
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Initialize the connection pool.

        Creates initial connections up to max_connections.
        Connection failures are handled gracefully - the pool
        will still be usable but may have fewer connections.
        """
        if self._initialized:
            return

        async with self._lock:
            if self._initialized:
                return

            # Create connection clients (don't connect yet)
            for _ in range(self.max_connections):
                client = SSHClient(
                    host=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    key_path=self.key_path,
                    timeout=self.connection_timeout,
                    command_timeout=self.command_timeout,
                )
                try:
                    await self._pool.put(client)
                except asyncio.QueueFull:
                    break

            self._initialized = True

    async def acquire(self) -> SSHClient:
        """Acquire a client from the pool.

        Returns:
            An SSHClient instance

        Note:
            The client may not be connected. The execute method
            will handle connection automatically.
        """
        if not self._initialized:
            await self.initialize()

        try:
            client = await asyncio.wait_for(
                self._pool.get(),
                timeout=self.connection_timeout,
            )
            return client
        except asyncio.TimeoutError:
            # Pool exhausted, create a temporary client
            return SSHClient(
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                key_path=self.key_path,
                timeout=self.connection_timeout,
                command_timeout=self.command_timeout,
            )

    async def release(self, client: SSHClient) -> None:
        """Release a client back to the pool.

        Args:
            client: The SSHClient to release
        """
        if self._pool.full():
            # Pool is full, close the client
            await client.close()
        else:
            # Return client to pool
            try:
                await self._pool.put(client)
            except asyncio.QueueFull:
                await client.close()

    async def execute(
        self,
        command: str,
        timeout: Optional[int] = None,
    ) -> SSHResult:
        """Execute a command using a pooled client.

        Args:
            command: The command to execute
            timeout: Optional timeout override

        Returns:
            SSHResult containing execution status and output
        """
        client = await self.acquire()
        try:
            return await client.execute(command, timeout)
        finally:
            await self.release(client)

    async def execute_many(
        self,
        commands: List[str],
        timeout: Optional[int] = None,
    ) -> List[SSHResult]:
        """Execute multiple commands using the pool.

        Commands are executed sequentially using a single client
        from the pool for better efficiency.

        Args:
            commands: List of commands to execute
            timeout: Optional timeout for each command

        Returns:
            List of SSHResult objects
        """
        client = await self.acquire()
        try:
            return await client.execute_many(commands, timeout)
        finally:
            await self.release(client)

    async def close(self) -> None:
        """Close all connections in the pool and clean up."""
        async with self._lock:
            # Drain the pool and close all clients
            while not self._pool.empty():
                try:
                    client = self._pool.get_nowait()
                    await client.close()
                except asyncio.QueueEmpty:
                    break

            self._initialized = False


# Global pool instance
_global_pool: Optional[SSHClientPool] = None
_pool_lock = asyncio.Lock()


async def get_ssh_pool() -> SSHClientPool:
    """Get or create the global SSH client pool.

    The global pool is configured using application settings.

    Returns:
        The global SSHClientPool instance
    """
    global _global_pool

    if _global_pool is None:
        async with _pool_lock:
            if _global_pool is None:
                from src.utils.config import settings

                _global_pool = SSHClientPool(
                    host=settings.ssh.host or "localhost",
                    port=settings.ssh.port or 22,
                    username=settings.ssh.username or "",
                    password=settings.ssh.password,
                    key_path=settings.ssh.key_path,
                    max_connections=1,  # Use single connection for stability
                    connection_timeout=settings.ssh.connection_timeout,
                    command_timeout=settings.ssh.command_timeout,
                )
                await _global_pool.initialize()

    return _global_pool


async def close_ssh_pool() -> None:
    """Close the global SSH client pool.

    This should be called when shutting down the application.
    """
    global _global_pool

    if _global_pool is not None:
        await _global_pool.close()
        _global_pool = None
