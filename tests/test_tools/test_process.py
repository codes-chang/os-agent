"""Tests for process and port monitoring tools."""

import pytest
from unittest.mock import AsyncMock, patch

from src.tools.process import process_monitor, process_monitor_tool, port_monitor_tool


@pytest.mark.asyncio
async def test_process_monitor_tool_description():
    """Test tool has proper description."""
    assert process_monitor_tool.name == "process_monitor"
    assert "process" in process_monitor_tool.description.lower()


@pytest.mark.asyncio
async def test_port_monitor_tool_description():
    """Test tool has proper description."""
    assert port_monitor_tool.name == "port_monitor"
    assert "port" in port_monitor_tool.description.lower()


@pytest.mark.asyncio
async def test_process_monitor_sorts_by_memory():
    """Test process monitor can rank by memory usage."""
    mock_pool = AsyncMock()
    mock_pool.execute = AsyncMock(
        return_value={
            "success": True,
            "stdout": (
                "USER PID %CPU %MEM VSZ RSS TTY STAT START TIME COMMAND\n"
                "root 10 2.0 1.0 1000 100 ? S 10:00 0:01 cpu-task\n"
                "root 20 1.0 8.0 1000 100 ? S 10:00 0:01 mem-task\n"
            ),
            "stderr": "",
            "duration_ms": 25,
        }
    )

    with patch("src.tools.process.get_ssh_pool", AsyncMock(return_value=mock_pool)):
        result = await process_monitor(filter_by="memory", limit=2)

    assert result["success"] is True
    assert result["count"] == 2
    assert result["processes"][0]["command"] == "mem-task"
    assert result["processes"][1]["command"] == "cpu-task"


@pytest.mark.asyncio
async def test_process_monitor_filters_observer_command():
    """Test process monitor hides the snapshot command itself."""
    mock_pool = AsyncMock()
    mock_pool.execute = AsyncMock(
        return_value={
            "success": True,
            "stdout": (
                "USER PID %CPU %MEM VSZ RSS TTY STAT START TIME COMMAND\n"
                "root 99 25.0 0.1 1000 128 ? R 10:00 0:01 ps aux\n"
                "root 20 1.0 8.0 1000 4096 ? S 10:00 0:01 mem-task\n"
            ),
            "stderr": "",
            "duration_ms": 25,
        }
    )

    with patch("src.tools.process.get_ssh_pool", AsyncMock(return_value=mock_pool)):
        result = await process_monitor(filter_by="cpu", limit=5)

    assert result["success"] is True
    assert result["count"] == 1
    assert result["processes"][0]["command"] == "mem-task"
    assert result["processes"][0]["rss_mib"] == 4.0
