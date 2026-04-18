"""LangGraph agent workflow for Linux system operations.

This module provides the main agent workflow that orchestrates
intent parsing, safety checks, task planning, tool execution,
and response formatting.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import uuid4

from langchain_core.messages import HumanMessage, AIMessage
from pydantic import BaseModel, Field

try:
    from langgraph.graph import StateGraph, END
    from langgraph.checkpoint.memory import MemorySaver
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False
    StateGraph = None
    END = None
    MemorySaver = None

from src.graph.state import AgentState, IntentType, RiskLevel
from src.graph.nodes import (
    intent_parser,
    safety_check,
    confirmation_gate,
    should_confirm,
    task_planner,
    tool_router,
    response_formatter,
)


logger = logging.getLogger(__name__)


class AgentInput(BaseModel):
    """Input model for agent execution.

    Attributes:
        message: The user's natural language request
        session_id: Unique identifier for the conversation session
        server_hostname: Optional SSH hostname for remote execution
        server_port: Optional SSH port
        server_username: Optional SSH username
        server_password: Optional SSH password (not recommended)
        server_ssh_key_path: Optional path to SSH private key
    """

    message: str = Field(..., description="User's natural language request")
    session_id: str = Field(..., description="Session ID for conversation continuity")
    server_hostname: Optional[str] = Field(None, description="SSH hostname")
    server_port: int = Field(22, description="SSH port")
    server_username: Optional[str] = Field(None, description="SSH username")
    server_password: Optional[str] = Field(None, description="SSH password")
    server_ssh_key_path: Optional[str] = Field(None, description="Path to SSH private key")


def agent_graph(checkpointer: Optional["MemorySaver"] = None):
    """Create the LangGraph agent workflow.

    The workflow consists of the following nodes:
    1. intent_parser - Parse user input to determine intent
    2. safety_check - Assess risk level of the operation
    3. confirmation_gate - Handle user confirmation for risky operations
    4. task_planner - Plan the execution steps
    5. tool_router - Route to appropriate tool and execute
    6. response_formatter - Format the final response

    Args:
        checkpointer: Optional checkpointer for conversation memory

    Returns:
        Compiled StateGraph for the agent workflow
    """
    if not LANGGRAPH_AVAILABLE:
        raise ImportError("langgraph is required for agent_graph. Install it with: pip install langgraph")

    # Create the state graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("intent_parser", intent_parser)
    workflow.add_node("safety_check", safety_check)
    workflow.add_node("confirmation_gate", confirmation_gate)
    workflow.add_node("task_planner", task_planner)
    workflow.add_node("tool_router", tool_router)
    workflow.add_node("response_formatter", response_formatter)

    # Set entry point
    workflow.set_entry_point("intent_parser")

    # Add edges
    workflow.add_edge("intent_parser", "safety_check")
    workflow.add_edge("safety_check", "confirmation_gate")

    # Conditional edge for confirmation
    workflow.add_conditional_edges(
        "confirmation_gate",
        should_confirm,
        {
            "confirm": "response_formatter",  # Go to response if waiting for confirmation
            "proceed": "task_planner",  # Proceed to planning if confirmed
        },
    )

    workflow.add_edge("task_planner", "tool_router")
    workflow.add_edge("tool_router", "response_formatter")
    workflow.add_edge("response_formatter", END)

    # Compile the graph
    if checkpointer:
        return workflow.compile(checkpointer=checkpointer)
    return workflow.compile()


class AgentWorkflow:
    """Reusable agent workflow with execution methods.

    This class wraps the LangGraph agent and provides convenient
    methods for running the agent synchronously or asynchronously.
    """

    def __init__(self, checkpointer: Optional[MemorySaver] = None):
        """Initialize the agent workflow.

        Args:
            checkpointer: Optional checkpointer for conversation memory
        """
        self.graph = agent_graph(checkpointer)
        self.checkpointer = checkpointer

    def get_graph(self):
        """Get the compiled LangGraph.

        Returns:
            Compiled StateGraph
        """
        return self.graph

    def invoke(
        self,
        message: str,
        session_id: str,
        config: Optional[Dict[str, Any]] = None,
    ) -> AgentState:
        """Invoke the agent synchronously.

        Args:
            message: The user's message
            session_id: Session ID for conversation continuity
            config: Optional additional configuration

        Returns:
            Final agent state
        """
        # Create initial state
        initial_state: AgentState = {
            "messages": [HumanMessage(content=message)],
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
            "session_id": session_id,
            "start_time": datetime.now().isoformat(),
        }

        # Prepare config
        thread_config = {"configurable": {"thread_id": session_id}}
        if config:
            thread_config.update(config)

        # Invoke the graph
        result = self.graph.invoke(initial_state, config=thread_config)
        return result

    async def ainvoke(
        self,
        message: str,
        session_id: str,
        config: Optional[Dict[str, Any]] = None,
    ) -> AgentState:
        """Invoke the agent asynchronously.

        Args:
            message: The user's message
            session_id: Session ID for conversation continuity
            config: Optional additional configuration

        Returns:
            Final agent state
        """
        # Create initial state
        initial_state: AgentState = {
            "messages": [HumanMessage(content=message)],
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
            "session_id": session_id,
            "start_time": datetime.now().isoformat(),
        }

        # Prepare config
        thread_config = {"configurable": {"thread_id": session_id}}
        if config:
            thread_config.update(config)

        # Invoke the graph asynchronously
        result = await self.graph.ainvoke(initial_state, config=thread_config)
        return result

    def stream(
        self,
        message: str,
        session_id: str,
        config: Optional[Dict[str, Any]] = None,
    ):
        """Stream the agent execution step by step.

        Args:
            message: The user's message
            session_id: Session ID for conversation continuity
            config: Optional additional configuration

        Yields:
            Intermediate states during execution
        """
        # Create initial state
        initial_state: AgentState = {
            "messages": [HumanMessage(content=message)],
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
            "session_id": session_id,
            "start_time": datetime.now().isoformat(),
        }

        # Prepare config
        thread_config = {"configurable": {"thread_id": session_id}}
        if config:
            thread_config.update(config)

        # Stream the graph execution
        for state in self.graph.stream(initial_state, config=thread_config):
            yield state


def run_agent(
    message: str,
    session_id: Optional[str] = None,
    server_hostname: Optional[str] = None,
    server_port: int = 22,
    server_username: Optional[str] = None,
    server_password: Optional[str] = None,
    server_ssh_key_path: Optional[str] = None,
    auto_confirm: bool = False,
) -> Dict[str, Any]:
    """Run the agent with the given input.

    This is a convenience function that creates a workflow,
    invokes it, and returns the result.

    Args:
        message: The user's natural language request
        session_id: Optional session ID (generated if not provided)
        server_hostname: Optional SSH hostname
        server_port: SSH port (default: 22)
        server_username: Optional SSH username
        server_password: Optional SSH password
        server_ssh_key_path: Optional path to SSH private key
        auto_confirm: Whether to auto-confirm risky operations

    Returns:
        Dictionary containing the agent result with keys:
        - final_response: The natural language response
        - intent: The detected intent
        - risk_level: The assessed risk level
        - confirmation_required: Whether confirmation was required
        - tool_results: Results from executed tools
        - error: Any error that occurred
        - session_id: The session ID used

    Example:
        >>> result = run_agent("Check disk usage for /home")
        >>> print(result["final_response"])
    """
    try:
        # Generate session ID if not provided
        if session_id is None:
            session_id = str(uuid4())

        # Create workflow with memory
        checkpointer = MemorySaver()
        workflow = AgentWorkflow(checkpointer=checkpointer)

        # Prepare config
        config = {}
        if auto_confirm:
            config["auto_confirm"] = True

        # Invoke the workflow
        state = workflow.invoke(
            message=message,
            session_id=session_id,
            config=config,
        )

        # Return result as dictionary
        return {
            "final_response": state["final_response"],
            "intent": state["intent"],
            "risk_level": state["risk_level"],
            "risk_reasoning": state["risk_reasoning"],
            "confirmation_required": state["confirmation_required"],
            "user_confirmed": state["user_confirmed"],
            "tool_results": state["tool_results"],
            "execution_plan": state["execution_plan"],
            "error": state["error"],
            "session_id": session_id,
            "start_time": state["start_time"],
        }

    except Exception as e:
        logger.error(f"Error running agent: {e}")
        return {
            "final_response": f"I encountered an error: {str(e)}",
            "intent": IntentType.UNKNOWN,
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "tool_results": [],
            "execution_plan": [],
            "error": str(e),
            "session_id": session_id or str(uuid4()),
            "start_time": datetime.now().isoformat(),
        }


async def run_agent_async(
    message: str,
    session_id: Optional[str] = None,
    server_hostname: Optional[str] = None,
    server_port: int = 22,
    server_username: Optional[str] = None,
    server_password: Optional[str] = None,
    server_ssh_key_path: Optional[str] = None,
    auto_confirm: bool = False,
) -> Dict[str, Any]:
    """Async version of run_agent.

    Args:
        message: The user's natural language request
        session_id: Optional session ID (generated if not provided)
        server_hostname: Optional SSH hostname
        server_port: SSH port (default: 22)
        server_username: Optional SSH username
        server_password: Optional SSH password
        server_ssh_key_path: Optional path to SSH private key
        auto_confirm: Whether to auto-confirm risky operations

    Returns:
        Dictionary containing the agent result
    """
    try:
        # Generate session ID if not provided
        if session_id is None:
            session_id = str(uuid4())

        # Create workflow with memory
        checkpointer = MemorySaver()
        workflow = AgentWorkflow(checkpointer=checkpointer)

        # Prepare config
        config = {}
        if auto_confirm:
            config["auto_confirm"] = True

        # Invoke the workflow asynchronously
        state = await workflow.ainvoke(
            message=message,
            session_id=session_id,
            config=config,
        )

        # Return result as dictionary
        return {
            "final_response": state["final_response"],
            "intent": state["intent"],
            "risk_level": state["risk_level"],
            "risk_reasoning": state["risk_reasoning"],
            "confirmation_required": state["confirmation_required"],
            "user_confirmed": state["user_confirmed"],
            "tool_results": state["tool_results"],
            "execution_plan": state["execution_plan"],
            "error": state["error"],
            "session_id": session_id,
            "start_time": state["start_time"],
        }

    except Exception as e:
        logger.error(f"Error running agent: {e}")
        return {
            "final_response": f"I encountered an error: {str(e)}",
            "intent": IntentType.UNKNOWN,
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": "",
            "confirmation_required": False,
            "user_confirmed": False,
            "tool_results": [],
            "execution_plan": [],
            "error": str(e),
            "session_id": session_id or str(uuid4()),
            "start_time": datetime.now().isoformat(),
        }


__all__ = [
    "AgentInput",
    "AgentWorkflow",
    "agent_graph",
    "run_agent",
    "run_agent_async",
]
