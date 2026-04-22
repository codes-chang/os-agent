"""Tests for file search tool."""

import pytest

from src.tools.file import file_search_tool, FileSearchInput


@pytest.mark.asyncio
async def test_file_search_tool_description():
    """Test tool has proper description."""
    assert file_search_tool.name == "file_search"
    assert "find" in file_search_tool.description.lower() or "search" in file_search_tool.description.lower()


def test_file_search_input_validation():
    """Test input validation."""
    input_data = FileSearchInput(name="*.log", path="/var/log")
    assert input_data.name == "*.log"
    assert input_data.path == "/var/log"
    assert input_data.max_depth == 10  # default


def test_file_search_input_with_all_params():
    """Test input with all parameters."""
    input_data = FileSearchInput(
        name="*.txt",
        path="/home",
        max_depth=5,
        file_type="f",
        size_limit="+100M",
    )
    assert input_data.name == "*.txt"
    assert input_data.path == "/home"
    assert input_data.max_depth == 5
    assert input_data.file_type == "f"
    assert input_data.size_limit == "+100M"
