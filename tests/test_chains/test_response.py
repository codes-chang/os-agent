"""Tests for response formatting chain."""

import pytest
from unittest.mock import MagicMock

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from src.chains.response import (
    format_response,
    format_response_async,
    ResponseFormatter,
    format_template_response,
)
from src.graph.state import IntentType, RiskLevel


class TestFormatTemplateResponse:
    """Test template-based response formatting."""

    def test_format_success_response(self):
        """Test formatting a success response."""
        result = format_template_response(
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={"path": "/", "used_percent": 75, "available_gb": 25},
            error=None,
        )

        assert "disk" in result.lower()
        assert "/" in result
        assert "75" in result or "25" in result

    def test_format_error_response(self):
        """Test formatting an error response."""
        result = format_template_response(
            intent=IntentType.DISK_MONITOR,
            success=False,
            data={},
            error="Permission denied",
        )

        assert "error" in result.lower() or "failed" in result.lower()
        assert "permission" in result.lower()

    def test_template_response_disk_monitor_success(self):
        """Test template response for successful disk monitor."""
        result = format_template_response(
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={"path": "/", "used_percent": 75, "available_gb": 25},
            error=None,
        )

        assert "disk" in result.lower()
        assert "/" in result
        assert "75" in result or "25" in result

    def test_template_response_disk_monitor_error(self):
        """Test template response for failed disk monitor."""
        result = format_template_response(
            intent=IntentType.DISK_MONITOR,
            success=False,
            data={},
            error="Permission denied",
        )

        assert "error" in result.lower() or "failed" in result.lower()
        assert "permission" in result.lower()

    def test_template_response_file_search_success(self):
        """Test template response for successful file search."""
        result = format_template_response(
            intent=IntentType.FILE_SEARCH,
            success=True,
            data={"pattern": "*.log", "matches": 5, "files": ["/var/log/a.log"]},
            error=None,
        )

        assert "file" in result.lower() or "search" in result.lower()
        assert "5" in result or "*.log" in result

    def test_template_response_process_monitor_success(self):
        """Test template response for successful process monitor."""
        result = format_template_response(
            intent=IntentType.PROCESS_MONITOR,
            success=True,
            data={"process_name": "nginx", "pid": 1234, "cpu_percent": 0.5},
            error=None,
        )

        assert "process" in result.lower() or "nginx" in result.lower()

    def test_template_response_user_create_success(self):
        """Test template response for successful user creation."""
        result = format_template_response(
            intent=IntentType.USER_CREATE,
            success=True,
            data={"username": "john", "uid": 1001},
            error=None,
        )

        assert "user" in result.lower()
        assert "john" in result
        assert "created" in result.lower() or "success" in result.lower()

    def test_template_response_user_delete_success(self):
        """Test template response for successful user deletion."""
        result = format_template_response(
            intent=IntentType.USER_DELETE,
            success=True,
            data={"username": "olduser"},
            error=None,
        )

        assert "user" in result.lower()
        assert "olduser" in result
        assert "deleted" in result.lower() or "removed" in result.lower()

    def test_template_response_environment_detect_success(self):
        """Test template response for environment detection."""
        result = format_template_response(
            intent=IntentType.ENVIRONMENT_DETECT,
            success=True,
            data={"os": "Ubuntu", "version": "22.04", "kernel": "5.15"},
            error=None,
        )

        assert "system" in result.lower() or "ubuntu" in result.lower()

    def test_template_response_multi_step(self):
        """Test template response for multi-step operations."""
        result = format_template_response(
            intent=IntentType.MULTI_STEP,
            success=True,
            data={"completed_steps": 2, "total_steps": 2, "results": []},
            error=None,
        )

        assert "step" in result.lower() or "operation" in result.lower()
        assert "2" in result

    def test_template_response_unknown_intent(self):
        """Test template response for unknown intent."""
        result = format_template_response(
            intent=IntentType.UNKNOWN,
            success=True,
            data={},
            error=None,
        )

        assert len(result) > 0  # Should return something

    def test_template_response_with_empty_data(self):
        """Test template response with empty data."""
        result = format_template_response(
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={},
            error=None,
        )

        assert len(result) > 0


class TestFormatResponse:
    """Test LLM-based response formatting."""

    @pytest.fixture
    def mock_llm(self):
        """Create a mock LLM for testing."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        return mock_llm

    def test_format_response_with_llm(self, mock_llm):
        """Test format_response with LLM."""
        mock_llm.invoke.return_value = AIMessage(
            content="I've checked the disk usage. The root filesystem is at 75% capacity."
        )

        result = format_response(
            user_input="Check disk usage",
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={"/": {"used_percent": 75}},
            error=None,
            llm=mock_llm,
        )

        assert "disk" in result.lower() or "usage" in result.lower()

    def test_format_response_error_case(self, mock_llm):
        """Test format_response for error case."""
        mock_llm.invoke.return_value = AIMessage(
            content="I encountered an error while checking disk usage: Permission denied"
        )

        result = format_response(
            user_input="Check disk usage",
            intent=IntentType.DISK_MONITOR,
            success=False,
            data={},
            error="Permission denied",
            llm=mock_llm,
        )

        assert "error" in result.lower() or "permission" in result.lower()

    def test_format_response_with_risk_level(self, mock_llm):
        """Test format_response with risk level context."""
        mock_llm.invoke.return_value = AIMessage(
            content="I've created the user. This operation required confirmation due to MEDIUM risk level."
        )

        result = format_response(
            user_input="Create user john",
            intent=IntentType.USER_CREATE,
            success=True,
            data={"username": "john"},
            error=None,
            risk_level=RiskLevel.MEDIUM,
            llm=mock_llm,
        )

        assert len(result) > 0

    def test_format_response_fallback_to_template(self):
        """Test format_response falls back to template on error."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        mock_llm.invoke.side_effect = Exception("LLM error")

        result = format_response(
            user_input="Check disk usage",
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={"/": {"used_percent": 75}},
            error=None,
            llm=mock_llm,
        )

        # Should fall back to template
        assert len(result) > 0
        assert "disk" in result.lower() or "error" in result.lower()

    def test_format_response_with_context(self, mock_llm):
        """Test format_response with conversation context."""
        mock_llm.invoke.return_value = AIMessage(
            content="Based on our conversation, I found 5 log files."
        )

        result = format_response(
            user_input="What about text files?",
            intent=IntentType.FILE_SEARCH,
            success=True,
            data={"matches": 5},
            error=None,
            context=[{"role": "user", "content": "Find log files"}],
            llm=mock_llm,
        )

        assert len(result) > 0


class TestFormatResponseAsync:
    """Test async response formatting."""

    @pytest.mark.asyncio
    async def test_format_response_async(self):
        """Test async format_response function."""
        async def mock_ainvoke(*args, **kwargs):
            return AIMessage(content="Async response: Operation completed successfully.")

        mock_llm = MagicMock(spec=ChatOpenAI)
        mock_llm.ainvoke = mock_ainvoke

        result = await format_response_async(
            user_input="Check disk",
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={},
            error=None,
            llm=mock_llm,
        )

        assert "operation" in result.lower() or "completed" in result.lower()


class TestResponseFormatter:
    """Test ResponseFormatter class."""

    def test_response_formatter_creation(self):
        """Test creating a ResponseFormatter instance."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        formatter = ResponseFormatter(llm=mock_llm)
        assert formatter.llm is not None

    def test_response_formatter_format(self):
        """Test ResponseFormatter.format method."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        mock_llm.invoke.return_value = AIMessage(
            content="Formatted response for user."
        )

        formatter = ResponseFormatter(llm=mock_llm)
        result = formatter.format(
            user_input="Test",
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={},
            error=None,
        )

        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_response_formatter_format_async(self):
        """Test ResponseFormatter.format_async method."""
        async def mock_ainvoke(*args, **kwargs):
            return AIMessage(content="Async formatted response.")

        mock_llm = MagicMock(spec=ChatOpenAI)
        mock_llm.ainvoke = mock_ainvoke

        formatter = ResponseFormatter(llm=mock_llm)
        result = await formatter.format_async(
            user_input="Test",
            intent=IntentType.DISK_MONITOR,
            success=True,
            data={},
            error=None,
        )

        assert len(result) > 0


class TestResponseChainIntegration:
    """Integration tests for response formatting."""

    def test_response_with_tool_results(self):
        """Test formatting response with tool execution results."""
        result = format_template_response(
            intent=IntentType.PROCESS_MONITOR,
            success=True,
            data={
                "tool_results": [
                    {"command": "ps aux", "exit_code": 0, "stdout": "PID   %CPU\n1234  0.5"}
                ]
            },
            error=None,
        )

        assert len(result) > 0

    def test_response_with_execution_plan(self):
        """Test formatting response with execution plan."""
        result = format_template_response(
            intent=IntentType.MULTI_STEP,
            success=True,
            data={
                "execution_plan": ["step1", "step2"],
                "completed_steps": ["step1", "step2"],
            },
            error=None,
        )

        assert "step" in result.lower()

    def test_response_empty_input(self):
        """Test response with minimal input."""
        result = format_template_response(
            intent=IntentType.UNKNOWN,
            success=True,
            data={},
            error=None,
        )

        assert isinstance(result, str)
        assert len(result) > 0
