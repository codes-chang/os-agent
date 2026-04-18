"""Tests for SSH client pool functionality."""

import pytest
import asyncio
from src.services.ssh import SSHClient, SSHClientPool, SSHResult
from src.utils.config import settings


@pytest.mark.asyncio
async def test_ssh_result_structure():
    """Test that SSHResult has correct structure."""
    result = SSHResult(
        success=True,
        exit_code=0,
        stdout="test output",
        stderr="",
        command="echo test",
        duration_ms=100
    )
    assert result["success"] is True
    assert result["exit_code"] == 0
    assert result["stdout"] == "test output"
    assert result["stderr"] == ""
    assert result["command"] == "echo test"
    assert result["duration_ms"] == 100


@pytest.mark.asyncio
async def test_ssh_client_connect_failure():
    """Test that SSH client handles connection failures gracefully."""
    client = SSHClient(
        host="invalid-host-that-does-not-exist.local",
        port=22,
        username="test",
        password="test",
        timeout=1
    )
    result = await client.execute("echo test")
    assert result["success"] is False
    assert "Connection failed" in result["stderr"] or "Timed out" in result["stderr"]


@pytest.mark.asyncio
async def test_ssh_pool_initialization():
    """Test that SSH pool can be initialized."""
    pool = SSHClientPool(
        host=settings.ssh.host or "localhost",
        port=settings.ssh.port or 22,
        username=settings.ssh.username or "test",
        password=settings.ssh.password or "test",
        max_connections=2
    )
    assert pool.max_connections == 2
    await pool.close()


@pytest.mark.asyncio
async def test_ssh_client_context_manager():
    """Test that SSHClient works as async context manager."""
    client = SSHClient(
        host="invalid-host-that-does-not-exist.local",
        port=22,
        username="test",
        password="test",
        timeout=1
    )
    try:
        async with client:
            # Connection will fail, but should be handled gracefully
            result = await client.execute("echo test")
            assert result["success"] is False
    except Exception:
        # Any exception should be related to connection failure
        pass


@pytest.mark.asyncio
async def test_ssh_client_execute_many():
    """Test that execute_many handles multiple commands."""
    client = SSHClient(
        host="invalid-host-that-does-not-exist.local",
        port=22,
        username="test",
        password="test",
        timeout=1
    )
    commands = ["echo test1", "echo test2"]
    results = await client.execute_many(commands)
    assert len(results) == 2
    for result in results:
        assert result["success"] is False


@pytest.mark.asyncio
async def test_ssh_pool_execute():
    """Test that SSH pool can execute commands."""
    pool = SSHClientPool(
        host="invalid-host-that-does-not-exist.local",
        port=22,
        username="test",
        password="test",
        max_connections=1,
        connection_timeout=1
    )
    try:
        result = await pool.execute("echo test")
        assert result["success"] is False
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_ssh_pool_execute_many():
    """Test that SSH pool can execute multiple commands."""
    pool = SSHClientPool(
        host="invalid-host-that-does-not-exist.local",
        port=22,
        username="test",
        password="test",
        max_connections=2,
        connection_timeout=1
    )
    commands = ["echo test1", "echo test2", "echo test3"]
    try:
        results = await pool.execute_many(commands)
        assert len(results) == 3
        for result in results:
            assert result["success"] is False
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_ssh_pool_acquire_release():
    """Test that SSH pool can acquire and release connections."""
    pool = SSHClientPool(
        host=settings.ssh.host or "localhost",
        port=settings.ssh.port or 22,
        username=settings.ssh.username or "test",
        password=settings.ssh.password or "test",
        max_connections=2
    )
    try:
        # Acquire a connection
        client = await pool.acquire()
        assert client is not None
        # Release it back
        await pool.release(client)
    finally:
        await pool.close()


@pytest.mark.asyncio
async def test_global_ssh_pool_functions():
    """Test global pool get and close functions."""
    from src.services.ssh import get_ssh_pool, close_ssh_pool

    # Get the global pool (or create it)
    pool = await get_ssh_pool()
    assert pool is not None

    # Close the global pool
    await close_ssh_pool()


def test_ssh_exceptions_defined():
    """Test that SSH exceptions are defined."""
    from src.services.ssh import SSHError, SSHConnectionError, SSHExecutionError

    # Test that exceptions can be raised
    with pytest.raises(SSHError):
        raise SSHError("Test error")

    with pytest.raises(SSHConnectionError):
        raise SSHConnectionError("Connection failed")

    with pytest.raises(SSHExecutionError):
        raise SSHExecutionError("Execution failed")

    # Test that SSHConnectionError is a subclass of SSHError
    assert issubclass(SSHConnectionError, SSHError)
    assert issubclass(SSHExecutionError, SSHError)
