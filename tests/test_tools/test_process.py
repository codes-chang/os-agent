"""Tests for process and port monitoring tools."""

import pytest

from src.tools.process import process_monitor_tool, port_monitor_tool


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
