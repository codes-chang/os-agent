"""Tests for intent parsing chain."""

import pytest
from unittest.mock import Mock, MagicMock
import src.chains.intent as intent_module

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from src.chains.intent import (
    parse_intent,
    IntentChainResult,
    INTENT_SYSTEM_PROMPT,
    IntentParser,
)
from src.graph.state import IntentType


class TestIntentChainResult:
    """Test IntentChainResult model."""

    def test_intent_chain_result_creation(self):
        """Test creating an IntentChainResult instance."""
        result = IntentChainResult(
            intent=IntentType.DISK_MONITOR,
            parameters={"path": "/"},
            confidence=0.95,
            reasoning="User wants to check disk usage",
        )
        assert result.intent == IntentType.DISK_MONITOR
        assert result.parameters == {"path": "/"}
        assert result.confidence == 0.95
        assert result.reasoning == "User wants to check disk usage"


class TestIntentSystemPrompt:
    """Test intent system prompt template."""

    def test_intent_system_prompt_exists(self):
        """Test that INTENT_SYSTEM_PROMPT is defined."""
        assert INTENT_SYSTEM_PROMPT is not None
        assert isinstance(INTENT_SYSTEM_PROMPT, str)
        assert len(INTENT_SYSTEM_PROMPT) > 0

    def test_intent_system_prompt_contains_required_elements(self):
        """Test that INTENT_SYSTEM_PROMPT contains required elements."""
        # Should mention intent types
        assert "disk" in INTENT_SYSTEM_PROMPT.lower()
        assert "file" in INTENT_SYSTEM_PROMPT.lower()
        assert "process" in INTENT_SYSTEM_PROMPT.lower()
        assert "user" in INTENT_SYSTEM_PROMPT.lower()


class TestParseIntent:
    """Test parse_intent function."""

    @pytest.fixture
    def mock_llm(self):
        """Create a mock LLM for testing."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        return mock_llm

    def test_parse_simple_disk_intent(self, mock_llm):
        """Test parsing a simple disk intent."""
        # Mock the LLM response
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "disk_monitor", "parameters": {"path": "/"}, "confidence": 0.95, "reasoning": "User wants to check disk usage"}'
        )

        result = parse_intent("Check disk usage for /", llm=mock_llm)

        assert result.intent == IntentType.DISK_MONITOR
        assert result.parameters == {"path": "/"}
        assert result.confidence == 0.95
        assert "disk usage" in result.reasoning.lower()

    def test_parse_intent_disk_monitor(self, mock_llm):
        """Test parsing a disk monitor intent."""
        # Mock the LLM response
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "disk_monitor", "parameters": {"path": "/"}, "confidence": 0.95, "reasoning": "User wants to check disk usage"}'
        )

        result = parse_intent("Check disk usage for /", llm=mock_llm)

        assert result.intent == IntentType.DISK_MONITOR
        assert result.parameters == {"path": "/"}
        assert result.confidence == 0.95
        assert "disk usage" in result.reasoning.lower()

    def test_parse_intent_file_search(self, mock_llm):
        """Test parsing a file search intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "file_search", "parameters": {"pattern": "*.log", "path": "/var/log"}, "confidence": 0.9, "reasoning": "User wants to search for log files"}'
        )

        result = parse_intent("Find all log files in /var/log", llm=mock_llm)

        assert result.intent == IntentType.FILE_SEARCH
        assert result.parameters["pattern"] == "*.log"
        assert result.parameters["path"] == "/var/log"
        assert result.confidence == 0.9

    def test_parse_intent_process_monitor(self, mock_llm):
        """Test parsing a process monitor intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "process_monitor", "parameters": {"process_name": "nginx"}, "confidence": 0.92, "reasoning": "User wants to check nginx processes"}'
        )

        result = parse_intent("Show me nginx processes", llm=mock_llm)

        assert result.intent == IntentType.PROCESS_MONITOR
        assert result.parameters["process_name"] == "nginx"
        assert result.confidence == 0.92

    def test_parse_intent_process_monitor_memory_ranking_hint(self, mock_llm):
        """Test parsing keeps memory-ranking semantics for process queries."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "process_monitor", "parameters": {}, "confidence": 0.9, "reasoning": "User wants to inspect processes"}'
        )

        result = parse_intent("显示内存占用最高的进程", llm=mock_llm)

        assert result.intent == IntentType.PROCESS_MONITOR
        assert result.parameters["filter_by"] == "memory"

    def test_parse_intent_process_monitor_cpu_ranking_hint(self, mock_llm):
        """Test parsing keeps CPU-ranking semantics for process queries."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "process_monitor", "parameters": {}, "confidence": 0.9, "reasoning": "User wants to inspect processes"}'
        )

        result = parse_intent("显示 CPU 占用最高的进程", llm=mock_llm)

        assert result.intent == IntentType.PROCESS_MONITOR
        assert result.parameters["filter_by"] == "cpu"

    def test_parse_intent_port_monitor(self, mock_llm):
        """Test parsing a port monitor intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "port_monitor", "parameters": {"port": 80}, "confidence": 0.88, "reasoning": "User wants to check port 80"}'
        )

        result = parse_intent("What's listening on port 80?", llm=mock_llm)

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 80
        assert result.confidence == 0.88

    def test_parse_intent_llm_normalizes_spaced_port_digits(self, mock_llm):
        """Model results should still normalize ASR-style spaced port digits."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "port_monitor", "parameters": {"port": 80}, "confidence": 0.84, "reasoning": "User wants to check a port"}'
        )

        result = parse_intent("端口80 0 0", llm=mock_llm)

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 8000

    def test_parse_user_creation_intent(self, mock_llm):
        """Test parsing a user creation intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "user_create", "parameters": {"username": "john", "home_dir": "/home/john"}, "confidence": 0.95, "reasoning": "User wants to create a new user"}'
        )

        result = parse_intent("Create a new user named john", llm=mock_llm)

        assert result.intent == IntentType.USER_CREATE
        assert result.parameters["username"] == "john"
        assert result.confidence == 0.95

    def test_parse_intent_user_create(self, mock_llm):
        """Test parsing a user creation intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "user_create", "parameters": {"username": "john", "home_dir": "/home/john"}, "confidence": 0.95, "reasoning": "User wants to create a new user"}'
        )

        result = parse_intent("Create a new user named john", llm=mock_llm)

        assert result.intent == IntentType.USER_CREATE
        assert result.parameters["username"] == "john"
        assert result.confidence == 0.95

    def test_parse_intent_user_delete(self, mock_llm):
        """Test parsing a user deletion intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "user_delete", "parameters": {"username": "olduser"}, "confidence": 0.98, "reasoning": "User wants to delete a user"}'
        )

        result = parse_intent("Delete the user olduser", llm=mock_llm)

        assert result.intent == IntentType.USER_DELETE
        assert result.parameters["username"] == "olduser"
        assert result.confidence == 0.98

    def test_parse_intent_environment_detect(self, mock_llm):
        """Test parsing an environment detection intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "environment_detect", "parameters": {}, "confidence": 0.9, "reasoning": "User wants to know the system information"}'
        )

        result = parse_intent("What system is this?", llm=mock_llm)

        assert result.intent == IntentType.ENVIRONMENT_DETECT
        assert result.parameters == {}
        assert result.confidence == 0.9

    def test_parse_multi_step_intent(self, mock_llm):
        """Test parsing a multi-step intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "multi_step", "parameters": {"steps": ["check_disk", "check_memory"]}, "confidence": 0.85, "reasoning": "User wants multiple operations"}'
        )

        result = parse_intent("Check disk and memory usage", llm=mock_llm)

        assert result.intent == IntentType.MULTI_STEP
        assert "steps" in result.parameters
        assert result.confidence == 0.85

    def test_parse_intent_multi_step(self, mock_llm):
        """Test parsing a multi-step intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "multi_step", "parameters": {"steps": ["check_disk", "check_memory"]}, "confidence": 0.85, "reasoning": "User wants multiple operations"}'
        )

        result = parse_intent("Check disk and memory usage", llm=mock_llm)

        assert result.intent == IntentType.MULTI_STEP
        assert "steps" in result.parameters
        assert result.confidence == 0.85

    def test_parse_intent_unknown(self, mock_llm):
        """Test parsing an unknown intent."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "unknown", "parameters": {}, "confidence": 0.3, "reasoning": "Could not determine intent"}'
        )

        result = parse_intent("xyz abc 123", llm=mock_llm)

        assert result.intent == IntentType.UNKNOWN
        assert result.confidence < 0.5

    def test_parse_intent_with_custom_llm(self, mock_llm):
        """Test parse_intent with custom LLM instance."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "disk_monitor", "parameters": {"path": "/home"}, "confidence": 0.9, "reasoning": "Custom LLM response"}'
        )

        result = parse_intent("Check /home", llm=mock_llm)

        assert result.intent == IntentType.DISK_MONITOR
        assert result.parameters["path"] == "/home"
        mock_llm.invoke.assert_called_once()

    def test_parse_intent_with_context(self, mock_llm):
        """Test parse_intent with conversation context."""
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "file_search", "parameters": {"pattern": "*.txt"}, "confidence": 0.85, "reasoning": "Follow-up search"}'
        )

        result = parse_intent(
            "What about text files?",
            context=[{"role": "user", "content": "Find log files"}],
            llm=mock_llm,
        )

        assert result.intent == IntentType.FILE_SEARCH
        assert result.parameters["pattern"] == "*.txt"

    @pytest.mark.asyncio
    async def test_parse_intent_async(self, mock_llm):
        """Test async version of parse_intent."""
        from src.chains.intent import parse_intent_async

        async def mock_ainvoke(*args, **kwargs):
            return AIMessage(
                content='{"intent": "disk_monitor", "parameters": {"path": "/"}, "confidence": 0.95, "reasoning": "Async test"}'
            )

        mock_llm.ainvoke = mock_ainvoke

        result = await parse_intent_async("Check disk usage", llm=mock_llm)

        assert result.intent == IntentType.DISK_MONITOR

    def test_parse_intent_error_handling(self, mock_llm):
        """Test error handling in parse_intent."""
        # Simulate an error
        mock_llm.invoke.side_effect = Exception("LLM error")

        result = parse_intent("Test input", llm=mock_llm)

        assert result.intent == IntentType.UNKNOWN
        assert result.confidence == 0.0
        assert "Error during intent parsing" in result.reasoning

    def test_parse_intent_heuristic_fuzzy_process_prefix(self, monkeypatch):
        """Test truncated process commands still map to process monitoring."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("\u663e\u793a\u6b63\u5728\u8fd0\u884c\u7684\u8fdb")

        assert result.intent == IntentType.PROCESS_MONITOR
        assert result.confidence >= 0.75

    def test_parse_intent_heuristic_fuzzy_port_prefix(self, monkeypatch):
        """Test truncated port commands still preserve the port number."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("\u68c0\u67e58000\u53f7\u7aef")

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 8000

    def test_parse_intent_heuristic_file_search_keeps_filename_and_path(self, monkeypatch):
        """Heuristic parsing should preserve explicit filenames and paths."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("find auth.log in /var/log")

        assert result.intent == IntentType.FILE_SEARCH
        assert result.parameters["pattern"] == "auth.log"
        assert result.parameters["path"] == "/var/log"

    def test_parse_intent_heuristic_file_search_keeps_wildcard_and_path(self, monkeypatch):
        """Heuristic parsing should preserve wildcard patterns and paths."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("find *.log in /var/log")

        assert result.intent == IntentType.FILE_SEARCH
        assert result.parameters["pattern"] == "*.log"
        assert result.parameters["path"] == "/var/log"

    def test_parse_intent_heuristic_file_search_maps_log_files_phrase(self, monkeypatch):
        """Heuristic parsing should map common phrases like 'log files' to a pattern."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("Find log files in /var/log")

        assert result.intent == IntentType.FILE_SEARCH
        assert result.parameters["pattern"] == "*.log"
        assert result.parameters["path"] == "/var/log"

    def test_parse_intent_heuristic_chinese_compact_port_phrase(self, monkeypatch):
        """Chinese compact port phrasing should preserve the port number."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("检查8000号端口")

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 8000

    def test_parse_intent_heuristic_chinese_attached_port_phrase(self, monkeypatch):
        """Attached Chinese port phrasing should preserve the port number."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("查看8000端口")

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 8000

    def test_parse_intent_heuristic_chinese_port_prefix(self, monkeypatch):
        """Prefix-style Chinese port phrasing should preserve the port number."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("端口8000")

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 8000

    def test_parse_intent_heuristic_normalizes_spaced_port_digits(self, monkeypatch):
        """Heuristic parsing should merge spaced digits for explicit port phrases."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("端口80 0 0")

        assert result.intent == IntentType.PORT_MONITOR
        assert result.parameters["port"] == 8000

    def test_parse_intent_heuristic_fuzzy_environment_prefix(self, monkeypatch):
        """Test truncated environment commands still map correctly."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("\u67e5\u770b\u5f53\u524d\u7cfb\u7edf\u73af")

        assert result.intent == IntentType.ENVIRONMENT_DETECT

    def test_parse_intent_heuristic_fuzzy_disk_prefix(self, monkeypatch):
        """Test truncated disk commands still map correctly."""
        monkeypatch.setattr(intent_module, "LLM_LIBS_AVAILABLE", False)

        result = parse_intent("\u67e5\u770b\u78c1\u76d8\u7a7a")

        assert result.intent == IntentType.DISK_MONITOR


class TestIntentParser:
    """Test IntentParser class."""

    def test_intent_parser_creation(self):
        """Test creating an IntentParser instance."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        parser = IntentParser(llm=mock_llm)
        assert parser.llm is not None

    def test_intent_parser_parse(self):
        """Test IntentParser.parse method."""
        mock_llm = MagicMock(spec=ChatOpenAI)
        mock_llm.invoke.return_value = AIMessage(
            content='{"intent": "disk_monitor", "parameters": {}, "confidence": 0.9, "reasoning": "test"}'
        )

        parser = IntentParser(llm=mock_llm)
        result = parser.parse("Check disk")

        assert result.intent == IntentType.DISK_MONITOR

    @pytest.mark.asyncio
    async def test_intent_parser_parse_async(self):
        """Test IntentParser.parse_async method."""

        async def mock_ainvoke(*args, **kwargs):
            return AIMessage(
                content='{"intent": "disk_monitor", "parameters": {}, "confidence": 0.9, "reasoning": "test"}'
            )

        mock_llm = MagicMock(spec=ChatOpenAI)
        mock_llm.ainvoke = mock_ainvoke

        parser = IntentParser(llm=mock_llm)
        result = await parser.parse_async("Check disk")

        assert result.intent == IntentType.DISK_MONITOR


class TestIntentChainIntegration:
    """Integration tests for intent chain."""

    def test_intent_chain_result_model_validation(self):
        """Test that IntentChainResult validates input correctly."""
        # Valid input
        result = IntentChainResult(
            intent=IntentType.DISK_MONITOR,
            parameters={},
            confidence=0.8,
            reasoning="test",
        )
        assert result.intent == IntentType.DISK_MONITOR

        # Invalid confidence should be handled by Pydantic
        with pytest.raises(ValueError):
            IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={},
                confidence=1.5,  # Invalid: > 1.0
                reasoning="test",
            )
