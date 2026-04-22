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
from src.chains.disambiguation import AmbiguityResolutionResult
from src.chains.dialogue import DialogueOrchestrationResult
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


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAgentWorkflow:
    """Test AgentWorkflow class."""

    def setup_method(self):
        from src.graph import agent as agent_module
        agent_module._SHARED_WORKFLOW = None

    def test_agent_graph_structure(self):
        """Test that agent graph has the correct structure."""
        workflow = AgentWorkflow()
        graph = workflow.get_graph()
        assert graph is not None
        # Verify graph is compiled
        assert hasattr(graph, 'nodes')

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

    def test_shared_workflow_is_reused(self):
        """Test the shared workflow cache returns the same instance."""
        from src.graph import agent as agent_module

        agent_module._SHARED_WORKFLOW = None
        first = agent_module._get_shared_workflow()
        second = agent_module._get_shared_workflow()

        assert first is second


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

    def setup_method(self):
        from src.graph import agent as agent_module
        agent_module._SHARED_WORKFLOW = None

    def test_run_agent_basic_flow(self):
        """Test basic agent execution flow."""
        from src.graph.agent import run_agent

        with patch("src.graph.nodes.parse_intent") as mock_parse, patch(
            "src.graph.nodes.classify_command_risk"
        ) as mock_risk:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.ENVIRONMENT_DETECT,
                parameters={},
                confidence=0.9,
                reasoning="User wants system info",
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

    def setup_method(self):
        from src.graph import agent as agent_module
        agent_module._SHARED_WORKFLOW = None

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
            "intent_confidence": 0.0,
            "intent_reasoning": "",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "pending_clarification": None,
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
        assert result["intent_confidence"] == 0.0
        assert result["resolution_source"] == "intent_parser"

    def test_intent_parser_node_stores_confidence_fields(self):
        """Test intent parser node persists parse metadata onto state."""
        from src.graph.nodes import intent_parser
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="Check disk usage")],
            "intent": None,
            "intent_parameters": {},
            "intent_confidence": 0.0,
            "intent_reasoning": "",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.intent.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/"},
                confidence=0.91,
                reasoning="User wants to inspect disk usage",
            )

            result = intent_parser(state)

        assert result["intent"] == IntentType.DISK_MONITOR
        assert result["intent_parameters"] == {"path": "/"}
        assert result["intent_confidence"] == 0.91
        assert result["intent_reasoning"] == "User wants to inspect disk usage"
        assert result["resolution_source"] == "intent_parser"

    def test_safety_check_node(self):
        """Test safety_check node functionality."""

        state: AgentState = {
            "messages": [],
            "intent": IntentType.USER_CREATE,
            "intent_parameters": {"username": "test"},
            "intent_confidence": 0.0,
            "intent_reasoning": "",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.graph.nodes.classify_command_by_rules") as mock_risk:
            mock_risk.return_value = RiskLevel.MEDIUM

            # Import after patching
            from src.graph.nodes import safety_check

            result = safety_check(state)
            assert result["risk_level"] == RiskLevel.MEDIUM
            assert result["confirmation_required"] is True

    def test_response_formatter_appends_ai_message(self):
        """Test final responses are written back into message history."""
        from src.graph.nodes import response_formatter
        from src.utils.compat import HumanMessage, AIMessage

        state: AgentState = {
            "messages": [HumanMessage(content="Check disk usage")],
            "intent": IntentType.DISK_MONITOR,
            "intent_parameters": {"path": "/"},
            "intent_confidence": 0.85,
            "intent_reasoning": "User wants disk info",
            "risk_level": RiskLevel.SAFE,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": True,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "execution_plan": [],
            "current_step": 1,
            "tool_results": [],
            "final_response": None,
            "error": "boom",
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        result = response_formatter(state)

        assert result["final_response"] is not None
        assert isinstance(result["messages"][-1], AIMessage)
        assert result["messages"][-1].content == result["final_response"]

    def test_response_formatter_uses_clarifying_question(self):
        """Test clarification responses short-circuit normal formatting."""
        from src.graph.nodes import response_formatter
        from src.utils.compat import HumanMessage, AIMessage

        state: AgentState = {
            "messages": [HumanMessage(content="Check 8000")],
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.4,
            "intent_reasoning": "Short numeric query",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": True,
            "clarifying_question": "Do you want me to check port 8000?",
            "resolution_source": "ambiguity_resolver_fallback",
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        result = response_formatter(state)

        assert result["final_response"] == "Do you want me to check port 8000?"
        assert isinstance(result["messages"][-1], AIMessage)

    def test_response_formatter_preserves_direct_answer(self):
        """Direct dialogue answers should be returned without template formatting."""
        from src.graph.nodes import response_formatter
        from src.utils.compat import HumanMessage, AIMessage

        state: AgentState = {
            "messages": [HumanMessage(content="\u4f60\u662f\u54ea\u4e2a\u6a21\u578b")],
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.92,
            "intent_reasoning": "Model identity question.",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "dialogue_orchestrator_llm",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": "The connected model is `qwen-plus`.",
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        result = response_formatter(state)

        assert result["final_response"] == "The connected model is `qwen-plus`."
        assert isinstance(result["messages"][-1], AIMessage)
        assert result["messages"][-1].content == "The connected model is `qwen-plus`."

    def test_response_formatter_summarizes_multi_step_execution(self):
        """Multi-step executions should produce a readable summary for manual verification."""
        from src.graph.nodes import response_formatter
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="check port 8000 and show running processes")],
            "intent": IntentType.MULTI_STEP,
            "intent_parameters": {
                "steps": ["check port 8000", "show running processes"],
            },
            "intent_confidence": 0.96,
            "intent_reasoning": "Multiple supported operations in one turn.",
            "risk_level": RiskLevel.SAFE,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": True,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "dialogue_orchestrator_llm",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 2,
            "tool_results": [
                {"step": 1, "request": "check port 8000", "success": True},
                {"step": 2, "request": "show running processes", "success": True},
            ],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        result = response_formatter(state)

        assert "2" in result["final_response"]
        assert "check port 8000" in result["final_response"]
        assert "show running processes" in result["final_response"]

    def test_response_formatter_prefers_ai_synthesized_multi_step_reply(self):
        """When synthesis is available, multi-step output should be integrated by the model layer."""
        from src.graph.nodes import response_formatter
        from src.utils.compat import HumanMessage
        from src.chains.tool_response import ToolResponseSynthesisResult

        state: AgentState = {
            "messages": [HumanMessage(content="检查8000号端口，告诉我现在的进程有哪些，时间是什么时候")],
            "intent": IntentType.MULTI_STEP,
            "intent_parameters": {
                "steps": [
                    "check port 8000",
                    "show running processes",
                    "show current system environment",
                ],
            },
            "intent_confidence": 0.96,
            "intent_reasoning": "Multiple supported operations in one turn.",
            "risk_level": RiskLevel.SAFE,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": True,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "dialogue_orchestrator_llm",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 3,
            "tool_results": [
                {"step": 1, "request": "check port 8000", "success": True},
                {"step": 2, "request": "show running processes", "success": True},
                {"step": 3, "request": "show current system environment", "success": True},
            ],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.tool_response.synthesize_tool_response") as mock_synthesize:
            mock_synthesize.return_value = ToolResponseSynthesisResult(
                response="端口 8000 当前空闲，已列出当前运行进程，系统时间也已获取。",
                confidence=0.94,
                reasoning="Integrated three successful sub-results.",
                resolution_source="tool_response_synthesizer_llm",
            )

            result = response_formatter(state)

        assert result["final_response"] == "端口 8000 当前空闲，已列出当前运行进程，系统时间也已获取。"
        assert result["messages"][-1].content == result["final_response"]

    def test_response_formatter_uses_latest_user_message_for_synthesis(self):
        """Multi-turn synthesis should scope itself to the latest user turn, not the first one."""
        from src.graph.nodes import response_formatter
        from src.utils.compat import HumanMessage, AIMessage
        from src.chains.tool_response import ToolResponseSynthesisResult

        state: AgentState = {
            "messages": [
                HumanMessage(content="检查8000号端口，告诉我现在的进程有哪些，时间是什么时候。告诉我你是谁。我很难过，现在怎么办"),
                AIMessage(content="上一轮回复"),
                HumanMessage(content="时间是什么时候。告诉我你是谁检查8000号端口"),
            ],
            "intent": IntentType.MULTI_STEP,
            "intent_parameters": {
                "steps": [
                    "show current system environment",
                    "check port 8000",
                ],
                "dialogue_tasks": [
                    {"request": "tell me who you are", "goal": "assistant_identity"},
                ],
            },
            "intent_confidence": 0.95,
            "intent_reasoning": "Current turn requests time, identity, and port status.",
            "risk_level": RiskLevel.SAFE,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": True,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "dialogue_orchestrator_llm",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 2,
            "tool_results": [
                {"step": 1, "request": "show current system environment", "success": True},
                {"step": 2, "request": "check port 8000", "success": True},
            ],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.tool_response.synthesize_tool_response") as mock_synthesize:
            mock_synthesize.return_value = ToolResponseSynthesisResult(
                response="系统时间为 2026-04-22 10:01:58 CST。我是 OS Agent。8000 号端口当前空闲。",
                confidence=0.95,
                reasoning="Scoped synthesis to the latest turn only.",
                resolution_source="tool_response_synthesizer_llm",
            )

            result = response_formatter(state)

        _, kwargs = mock_synthesize.call_args
        assert kwargs["user_input"] == "时间是什么时候。告诉我你是谁检查8000号端口"
        assert result["final_response"] == "系统时间为 2026-04-22 10:01:58 CST。我是 OS Agent。8000 号端口当前空闲。"

    @pytest.mark.asyncio
    async def test_dialogue_orchestrator_async_sets_direct_answer(self):
        """Test dialogue orchestrator can short-circuit with a direct answer."""
        from src.graph.nodes import dialogue_orchestrator_async
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="\u4f60\u80fd\u505a\u4ec0\u4e48")],
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.1,
            "intent_reasoning": "Unknown request",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.dialogue.orchestrate_dialogue_async") as mock_orchestrate:
            mock_orchestrate.return_value = DialogueOrchestrationResult(
                action="direct_answer",
                response="I can inspect ports and summarize the conversation.",
                confidence=0.92,
                reasoning="Capability question.",
                resolution_source="dialogue_orchestrator_llm",
            )

            result = await dialogue_orchestrator_async(state)

        assert result["intent"] == IntentType.UNKNOWN
        assert result["intent_parameters"] == {}
        assert result["final_response"] == "I can inspect ports and summarize the conversation."
        assert result["resolution_source"] == "dialogue_orchestrator_llm"
        assert result["pending_clarification"] is None

    @pytest.mark.asyncio
    async def test_dialogue_orchestrator_async_sets_multi_step_plan(self):
        """Compound tool requests should be allowed to override the parsed intent."""
        from src.graph.nodes import dialogue_orchestrator_async
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="check port 8000 and show running processes and tell me the time")],
            "intent": IntentType.PORT_MONITOR,
            "intent_parameters": {"port": 8000},
            "intent_confidence": 0.7,
            "intent_reasoning": "Matched the first tool phrase only",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.dialogue.orchestrate_dialogue_async") as mock_orchestrate:
            mock_orchestrate.return_value = DialogueOrchestrationResult(
                action="tool_call",
                response="",
                confidence=0.96,
                reasoning="The user requested multiple supported operations.",
                intent=IntentType.MULTI_STEP,
                parameters={
                    "steps": [
                        "check port 8000",
                        "show running processes",
                        "show current system environment",
                    ]
                },
                resolution_source="dialogue_orchestrator_llm",
            )

            result = await dialogue_orchestrator_async(state)

        assert result["intent"] == IntentType.MULTI_STEP
        assert result["intent_parameters"]["steps"][1] == "show running processes"
        assert result["final_response"] is None
        assert result["resolution_source"] == "dialogue_orchestrator_llm"
        assert result["pending_clarification"] is None

    @pytest.mark.asyncio
    async def test_dialogue_orchestrator_async_sets_pending_clarification_for_structured_clarify(self):
        """Front-door clarify actions should preserve pending clarification state for the next turn."""
        from src.graph.nodes import dialogue_orchestrator_async
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="8000号")],
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.1,
            "intent_reasoning": "Unknown request",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.dialogue.orchestrate_dialogue_async") as mock_orchestrate:
            mock_orchestrate.return_value = DialogueOrchestrationResult(
                action="clarify",
                response="",
                confidence=0.84,
                reasoning="Need one more turn to choose the intended port check.",
                clarifying_question="你是想做哪一种与 8000 相关的检查？\n1. 检查端口 8000 是否被占用\n2. 查看 8000 端口当前监听的服务或进程",
                candidate_intent=IntentType.PORT_MONITOR,
                candidate_parameters={"port": 8000},
                clarification_options=[
                    {
                        "label": "检查端口 8000 是否被占用",
                        "intent": IntentType.PORT_MONITOR.value,
                        "parameters": {"port": 8000},
                    },
                    {
                        "label": "查看 8000 端口当前监听的服务或进程",
                        "intent": IntentType.PORT_MONITOR.value,
                        "parameters": {"port": 8000},
                    },
                ],
                resolution_source="dialogue_orchestrator_llm",
            )

            result = await dialogue_orchestrator_async(state)

        assert result["needs_clarification"] is True
        assert result["clarifying_question"] is not None
        assert result["pending_clarification"] is not None
        assert result["pending_clarification"]["options"][0]["parameters"] == {"port": 8000}
        assert result["final_response"] == result["clarifying_question"]

    @pytest.mark.asyncio
    async def test_dialogue_orchestrator_async_preserves_dialogue_tasks_in_mixed_plan(self):
        """Mixed requests should preserve non-tool asks instead of dropping them."""
        from src.graph.nodes import dialogue_orchestrator_async
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="检查8000号端口，告诉我现在的进程有哪些，时间是什么时候。告诉我你是谁。我很难过，现在怎么办")],
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.2,
            "intent_reasoning": "Unknown request",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "pending_clarification": None,
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.dialogue.orchestrate_dialogue_async") as mock_orchestrate:
            mock_orchestrate.return_value = DialogueOrchestrationResult(
                action="tool_call",
                response="",
                confidence=0.97,
                reasoning="Mixed tool and dialogue request.",
                intent=IntentType.MULTI_STEP,
                parameters={
                    "steps": [
                        "check port 8000",
                        "show running processes",
                        "show current system environment",
                    ],
                    "dialogue_tasks": [
                        {"request": "tell me who you are", "goal": "assistant_identity"},
                        {"request": "I feel sad, what should I do?", "goal": "emotional_support"},
                    ],
                },
                resolution_source="dialogue_orchestrator_llm",
            )

            result = await dialogue_orchestrator_async(state)

        assert result["intent"] == IntentType.MULTI_STEP
        assert result["intent_parameters"]["dialogue_tasks"][0]["goal"] == "assistant_identity"
        assert result["intent_parameters"]["dialogue_tasks"][1]["goal"] == "emotional_support"

    @pytest.mark.asyncio
    async def test_ambiguity_resolver_async_updates_state(self):
        """Test ambiguity resolver node writes resolution fields back to state."""
        from src.graph.nodes import ambiguity_resolver_async
        from src.utils.compat import HumanMessage

        state: AgentState = {
            "messages": [HumanMessage(content="Check 8000")],
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.3,
            "intent_reasoning": "Could not determine intent",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.disambiguation.resolve_ambiguity_async") as mock_resolve:
            mock_resolve.return_value = AmbiguityResolutionResult(
                intent=IntentType.UNKNOWN,
                parameters={},
                confidence=0.45,
                needs_clarification=True,
                clarifying_question="Do you want me to check port 8000?",
                reasoning="Short numeric request is still ambiguous.",
                resolution_source="ambiguity_resolver_llm",
            )

            result = await ambiguity_resolver_async(state)

        assert result["needs_clarification"] is True
        assert result["clarifying_question"] == "Do you want me to check port 8000?"
        assert result["intent_confidence"] == 0.45
        assert result["resolution_source"] == "ambiguity_resolver_llm"
        assert result["pending_clarification"] is not None

    @pytest.mark.asyncio
    async def test_ambiguity_resolver_async_resolves_pending_clarification(self):
        """Test pending clarification replies resolve into a final intent."""
        from src.graph.nodes import ambiguity_resolver_async
        from src.utils.compat import HumanMessage, AIMessage

        state: AgentState = {
            "messages": [
                HumanMessage(content="Check 8000"),
                AIMessage(content="Do you want me to check port 8000?"),
                HumanMessage(content="yes"),
            ],
            "intent": IntentType.PORT_MONITOR,
            "intent_parameters": {"port": 8000},
            "intent_confidence": 0.45,
            "intent_reasoning": "Short numeric request is ambiguous.",
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "needs_clarification": True,
            "clarifying_question": "Do you want me to check port 8000?",
            "resolution_source": "ambiguity_resolver_llm",
            "pending_clarification": {
                "question": "Do you want me to check port 8000?",
                "candidate_intent": IntentType.PORT_MONITOR.value,
                "candidate_parameters": {"port": 8000},
            },
            "execution_plan": [],
            "current_step": 0,
            "tool_results": [],
            "final_response": None,
            "error": None,
            "session_id": "test",
            "start_time": datetime.now().isoformat(),
        }

        with patch("src.chains.disambiguation.resolve_clarification_async") as mock_resolve:
            from src.chains.disambiguation import ClarificationResolutionResult

            mock_resolve.return_value = ClarificationResolutionResult(
                action="resolve",
                intent=IntentType.PORT_MONITOR,
                parameters={"port": 8000},
                confidence=0.93,
                needs_clarification=False,
                clarifying_question=None,
                reasoning="The user confirmed the proposed port check.",
                resolution_source="clarification_resolver_llm",
            )

            result = await ambiguity_resolver_async(state)

        assert result["intent"] == IntentType.PORT_MONITOR
        assert result["intent_parameters"] == {"port": 8000}
        assert result["needs_clarification"] is False
        assert result["pending_clarification"] is None
        assert result["resolution_source"] == "clarification_resolver_llm"


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAgentIntegration:
    """Integration tests for agent workflow."""

    def setup_method(self):
        from src.graph import agent as agent_module
        agent_module._SHARED_WORKFLOW = None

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
