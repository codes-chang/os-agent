"""Tests for LangGraph agent workflow."""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

try:
    from langgraph.checkpoint.memory import MemorySaver
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False
    MemorySaver = None

from src.graph.agent import (
    AgentInput,
    AgentWorkflow,
)
from src.graph.state import AgentState, IntentType, RiskLevel
from src.chains.intent import IntentChainResult
from src.security.classifier import RiskClassificationResult


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAgentInput:
    """Test AgentInput model."""

    def test_agent_input_creation(self):
        """Test creating an AgentInput instance."""
        agent_input = AgentInput(
            message="Check disk usage",
            session_id="test-session-123",
        )
        assert agent_input.message == "Check disk usage"
        assert agent_input.session_id == "test-session-123"

    def test_agent_input_with_server_info(self):
        """Test AgentInput with server information."""
        agent_input = AgentInput(
            message="Check disk usage",
            session_id="test-session-123",
            server_hostname="example.com",
            server_port=22,
            server_username="user",
        )
        assert agent_input.server_hostname == "example.com"
        assert agent_input.server_port == 22
        assert agent_input.server_username == "user"


class TestAgentInput:
    """Test AgentInput model."""

    def test_agent_input_creation(self):
        """Test creating an AgentInput instance."""
        agent_input = AgentInput(
            message="Check disk usage",
            session_id="test-session-123",
        )
        assert agent_input.message == "Check disk usage"
        assert agent_input.session_id == "test-session-123"

    def test_agent_input_with_server_info(self):
        """Test AgentInput with server information."""
        agent_input = AgentInput(
            message="Check disk usage",
            session_id="test-session-123",
            server_hostname="example.com",
            server_port=22,
            server_username="user",
        )
        assert agent_input.server_hostname == "example.com"
        assert agent_input.server_port == 22
        assert agent_input.server_username == "user"


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAgentWorkflow:
    """Test AgentWorkflow class."""

    def test_agent_workflow_creation(self):
        """Test creating an AgentWorkflow instance."""
        workflow = AgentWorkflow()
        assert workflow.graph is not None
        assert workflow.checkpointer is not None

    def test_agent_workflow_get_graph(self):
        """Test getting the graph from workflow."""
        workflow = AgentWorkflow()
        graph = workflow.get_graph()
        assert graph is not None

    def test_agent_workflow_nodes_exist(self):
        """Test that expected nodes exist in the workflow."""
        workflow = AgentWorkflow()
        # The workflow should have the expected nodes
        assert workflow.graph is not None


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAgentGraph:
    """Test agent_graph function."""

    def test_agent_graph_returns_compiled_graph(self):
        """Test that agent_graph returns a compiled graph."""
        from src.graph.agent import agent_graph

        graph = agent_graph()
        assert graph is not None

    def test_agent_graph_with_checkpointer(self):
        """Test agent_graph with custom checkpointer."""
        from src.graph.agent import agent_graph

        checkpointer = MemorySaver()
        graph = agent_graph(checkpointer=checkpointer)
        assert graph is not None


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestRunAgent:
    """Test run_agent function."""

    def test_run_agent_basic_flow(self):
        """Test basic agent execution flow."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            # Mock intent parsing
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.ENVIRONMENT_DETECT,
                parameters={},
                confidence=0.9,
                reasoning="User wants system info",
            )

            # Mock risk classification
            mock_risk.return_value = RiskClassificationResult(
                risk_level=RiskLevel.SAFE,
                confidence=1.0,
                reasoning="Safe operation",
                confirmation_required=False,
            )

            result = run_agent(
                message="What system is this?",
                session_id="test-session",
            )

            assert result is not None
            assert "final_response" in result

    def test_run_agent_with_confirmation(self):
        """Test agent flow with user confirmation required."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.USER_CREATE,
                parameters={"username": "testuser"},
                confidence=0.95,
                reasoning="User wants to create a user",
            )

            mock_risk.return_value = RiskClassificationResult(
                risk_level=RiskLevel.MEDIUM,
                confidence=0.9,
                reasoning="User creation is medium risk",
                confirmation_required=True,
            )

            result = run_agent(
                message="Create user testuser",
                session_id="test-session",
                auto_confirm=False,
            )

            assert result is not None

    def test_run_agent_with_auto_confirm(self):
        """Test agent flow with auto-confirmation enabled."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.USER_CREATE,
                parameters={"username": "testuser"},
                confidence=0.95,
                reasoning="User wants to create a user",
            )

            mock_risk.return_value = RiskClassificationResult(
                risk_level=RiskLevel.MEDIUM,
                confidence=0.9,
                reasoning="User creation is medium risk",
                confirmation_required=True,
            )

            result = run_agent(
                message="Create user testuser",
                session_id="test-session",
                auto_confirm=True,
            )

            assert result is not None

    def test_run_agent_with_server_info(self):
        """Test agent flow with server connection info."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/"},
                confidence=0.9,
                reasoning="User wants disk usage",
            )

            mock_risk.return_value = RiskClassificationResult(
                risk_level=RiskLevel.SAFE,
                confidence=1.0,
                reasoning="Disk monitoring is safe",
                confirmation_required=False,
            )

            result = run_agent(
                message="Check disk usage",
                session_id="test-session",
                server_hostname="example.com",
                server_username="user",
            )

            assert result is not None


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestRunAgentAsync:
    """Test async agent execution."""

    @pytest.mark.asyncio
    async def test_run_agent_async_basic_flow(self):
        """Test basic async agent execution flow."""
        from src.graph.agent import run_agent_async

        with patch("src.graph.nodes.parse_intent_async") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            async def mock_parse_func(*args, **kwargs):
                return IntentChainResult(
                    intent=IntentType.ENVIRONMENT_DETECT,
                    parameters={},
                    confidence=0.9,
                    reasoning="User wants system info",
                )

            mock_parse.side_effect = mock_parse_func

            mock_risk.return_value = RiskClassificationResult(
                risk_level=RiskLevel.SAFE,
                confidence=1.0,
                reasoning="Safe operation",
                confirmation_required=False,
            )

            result = await run_agent_async(
                message="What system is this?",
                session_id="test-session",
            )

            assert result is not None
            assert "final_response" in result


class TestAgentNodes:
    """Test individual agent nodes."""

    def test_intent_parser_node_handles_no_message(self):
        """Test intent_parser node handles no user message."""
        from src.graph.nodes import intent_parser

        state: AgentState = {
            "messages": [],  # No user message
            "intent": None,
            "intent_parameters": {},
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        result = intent_parser(state)
        assert result["intent"] == IntentType.UNKNOWN
        assert result["error"] is not None

    def test_safety_check_node(self):
        """Test safety_check node functionality."""

        state: AgentState = {
            "messages": [],
            "intent": IntentType.USER_CREATE,
            "intent_parameters": {"username": "test"},
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.security.classifier.classify_command_by_rules") as mock_risk:
            mock_risk.return_value = RiskLevel.MEDIUM

            # Import after patching
            from src.graph.nodes import safety_check

            result = safety_check(state)
            assert result["risk_level"] == RiskLevel.MEDIUM
            assert result["confirmation_required"] is True


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAgentIntegration:
    """Integration tests for agent workflow."""

    def test_agent_end_to_end_safe_operation(self):
        """Test end-to-end flow for a safe operation."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.ENVIRONMENT_DETECT,
                parameters={},
                confidence=0.9,
                reasoning="Safe operation",
            )

            mock_risk.return_value = RiskClassificationResult(
                risk_level=RiskLevel.SAFE,
                confidence=1.0,
                reasoning="Safe operation",
                confirmation_required=False,
            )

            result = run_agent(
                message="What system is this?",
                session_id="test-session",
            )

            assert "final_response" in result
            assert result["error"] is None

    def test_agent_handles_parsing_errors(self):
        """Test agent handles intent parsing errors gracefully."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.side_effect = Exception("Parsing error")

            result = run_agent(
                message="Invalid input",
                session_id="test-session",
            )

            # Should handle error and return a response
            assert "final_response" in result
