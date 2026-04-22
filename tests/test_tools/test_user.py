"""Tests for user management tools."""

import pytest

from src.tools.user import user_create_tool, user_delete_tool


@pytest.mark.asyncio
async def test_user_create_tool_description():
    """Test tool has proper description."""
    assert user_create_tool.name == "user_create"
    assert "user" in user_create_tool.description.lower() and "create" in user_create_tool.description.lower()


@pytest.mark.asyncio
async def test_user_delete_tool_description():
    """Test tool has proper description."""
    assert user_delete_tool.name == "user_delete"
    assert "user" in user_delete_tool.description.lower() and "delete" in user_delete_tool.description.lower()
