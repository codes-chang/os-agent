"""Tests for environment detection tool."""

import pytest

from src.tools.environment import environment_detect_tool


@pytest.mark.asyncio
async def test_environment_detect_tool_description():
    """Test tool has proper description."""
    assert environment_detect_tool.name == "environment_detect"
    assert "environment" in environment_detect_tool.description.lower() or "detect" in environment_detect_tool.description.lower()
