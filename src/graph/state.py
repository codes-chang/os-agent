"""Core data models for the agent state."""

from typing import List, Dict, Any, Optional, TypedDict, Annotated
from enum import Enum

from src.utils.compat import BaseMessage


def merge_messages(
    existing: List[BaseMessage],
    new: List[BaseMessage],
) -> List[BaseMessage]:
    """Merge message history without duplicating full-state echoes.

    LangGraph reducers receive both the existing checkpointed value and the
    node update. Most nodes in this project currently return the full state,
    so a plain list concatenation would duplicate the same messages on every
    node. This reducer keeps exact echoes stable, appends new turn messages,
    and also supports returning a full updated history when needed.
    """
    if not new:
        return existing
    if not existing:
        return new
    if new == existing:
        return existing

    prefix_len = min(len(existing), len(new))
    if new[:prefix_len] == existing[:prefix_len]:
        if len(new) >= len(existing) and new[: len(existing)] == existing:
            return new
        if len(existing) > len(new) and existing[: len(new)] == new:
            return existing

    return existing + new


class RiskLevel(str, Enum):
    """Risk classification levels for operations.

    Levels are ordered from SAFE to CRITICAL for comparison operations.
    """

    UNKNOWN = "UNKNOWN"
    SAFE = "SAFE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    def __lt__(self, other: "RiskLevel") -> bool:
        """Compare risk levels for ordering."""
        order = ["SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
        try:
            return order.index(self.value) < order.index(other.value)
        except ValueError:
            # Handle UNKNOWN by treating it as lowest risk
            if self.value == "UNKNOWN":
                return True
            if other.value == "UNKNOWN":
                return False
            raise

    def __le__(self, other: "RiskLevel") -> bool:
        return self == other or self < other

    def __gt__(self, other: "RiskLevel") -> bool:
        return not self <= other

    def __ge__(self, other: "RiskLevel") -> bool:
        return not self < other


class IntentType(str, Enum):
    """Intent classification types for user requests.

    Each type represents a category of operations the agent can perform.
    """

    DISK_MONITOR = "disk_monitor"
    FILE_SEARCH = "file_search"
    PROCESS_MONITOR = "process_monitor"
    PORT_MONITOR = "port_monitor"
    USER_CREATE = "user_create"
    USER_DELETE = "user_delete"
    USER_LIST = "user_list"
    ENVIRONMENT_DETECT = "environment_detect"
    MULTI_STEP = "multi_step"
    UNKNOWN = "unknown"


class SSHResult(TypedDict):
    """Result from SSH command execution.

    Attributes:
        success: Whether the command executed successfully
        exit_code: The exit code returned by the command
        stdout: Standard output from the command
        stderr: Standard error from the command
        command: The command that was executed
        duration_ms: Execution duration in milliseconds
    """

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    command: str
    duration_ms: int


class AgentState(TypedDict):
    """State for the LangGraph agent workflow.

    This TypedDict defines the structure of the state that flows through
    the LangGraph nodes and edges.

    Attributes:
        messages: Conversation messages with history-aware reduction
        intent: The classified intent type of the user request
        intent_parameters: Extracted parameters for the intent
        intent_confidence: Confidence score from the latest intent parse
        intent_reasoning: Explanation from the latest intent parse
        risk_level: Risk classification of the planned operation
        risk_reasoning: Explanation of why this risk level was assigned
        confirmation_required: Whether user confirmation is needed
        user_confirmed: Whether the user has confirmed the operation
        needs_clarification: Whether a follow-up question is needed before execution
        clarifying_question: Follow-up question for ambiguous requests
        resolution_source: Which layer resolved the current intent
        pending_clarification: Stored candidate intent/parameters for multi-turn clarification
        execution_plan: List of steps planned for execution
        current_step: Current step index in the execution plan
        tool_results: Results from executed tools/commands
        final_response: The final natural language response to the user
        error: Any error that occurred during processing
        session_id: Unique identifier for the current session
        start_time: ISO timestamp of when the session started
    """

    messages: Annotated[List[BaseMessage], merge_messages]
    intent: Optional[IntentType]
    intent_parameters: Dict[str, Any]
    intent_confidence: float
    intent_reasoning: str
    risk_level: RiskLevel
    risk_reasoning: str
    confirmation_required: bool
    user_confirmed: bool
    needs_clarification: bool
    clarifying_question: Optional[str]
    resolution_source: str
    pending_clarification: Optional[Dict[str, Any]]
    execution_plan: List[Dict[str, Any]]
    current_step: int
    tool_results: List[SSHResult]
    final_response: Optional[str]
    error: Optional[str]
    session_id: str
    start_time: str
