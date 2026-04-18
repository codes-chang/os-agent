"""Individual workflow nodes for the LangGraph agent.

This module provides the node functions that make up the agent workflow,
including intent parsing, safety checks, confirmation handling, task planning,
tool routing, and response formatting.
"""

import logging
from typing import Dict, Any, Literal, Optional
from datetime import datetime

from langchain_core.messages import HumanMessage, AIMessage

from src.graph.state import AgentState, IntentType, RiskLevel
from src.security.classifier import classify_command_by_rules


logger = logging.getLogger(__name__)

# Lazy imports to avoid circular dependencies
def _get_parse_intent():
    from src.chains.intent import parse_intent
    return parse_intent


def _get_parse_intent_async():
    from src.chains.intent import parse_intent_async
    return parse_intent_async


def _get_format_template_response():
    from src.chains.response import format_template_response
    return format_template_response


# Intent to tool mapping - lazy loaded
_INTENT_TO_TOOL = None


def _get_intent_to_tool():
    global _INTENT_TO_TOOL
    if _INTENT_TO_TOOL is None:
        from src.tools import (
            disk_monitor_tool,
            file_search_tool,
            process_monitor_tool,
            port_monitor_tool,
            user_create_tool,
            user_delete_tool,
            user_list_tool,
            environment_detect_tool,
        )
        _INTENT_TO_TOOL = {
            IntentType.DISK_MONITOR: disk_monitor_tool,
            IntentType.FILE_SEARCH: file_search_tool,
            IntentType.PROCESS_MONITOR: process_monitor_tool,
            IntentType.PORT_MONITOR: port_monitor_tool,
            IntentType.USER_CREATE: user_create_tool,
            IntentType.USER_DELETE: user_delete_tool,
            IntentType.USER_LIST: user_list_tool,
            IntentType.ENVIRONMENT_DETECT: environment_detect_tool,
        }
    return _INTENT_TO_TOOL


# Export INTENT_TO_TOOL as a property
def get_intent_to_tool():
    return _get_intent_to_tool()


# For backward compatibility, create a lazy property
class _IntentToToolProxy:
    def __getitem__(self, key):
        return _get_intent_to_tool()[key]

    def get(self, key, default=None):
        return _get_intent_to_tool().get(key, default)


INTENT_TO_TOOL = _IntentToToolProxy()


def intent_parser(state: AgentState) -> AgentState:
    """Parse user input to determine intent and extract parameters.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with intent information
    """
    try:
        # Get the last user message
        user_message = None
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        if user_message is None:
            return {
                **state,
                "intent": IntentType.UNKNOWN,
                "intent_parameters": {},
                "error": "No user message found",
            }

        # Parse intent (synchronous)
        parse_intent = _get_parse_intent()
        result = parse_intent(user_message)

        return {
            **state,
            "intent": result.intent,
            "intent_parameters": result.parameters,
            "error": None,
        }

    except Exception as e:
        logger.error(f"Error in intent_parser node: {e}")
        return {
            **state,
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "error": f"Intent parsing error: {str(e)}",
        }


async def intent_parser_async(state: AgentState) -> AgentState:
    """Async version of intent_parser.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with intent information
    """
    try:
        # Get the last user message
        user_message = None
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        if user_message is None:
            return {
                **state,
                "intent": IntentType.UNKNOWN,
                "intent_parameters": {},
                "error": "No user message found",
            }

        # Parse intent (asynchronous)
        parse_intent_async = _get_parse_intent_async()
        result = await parse_intent_async(user_message)

        return {
            **state,
            "intent": result.intent,
            "intent_parameters": result.parameters,
            "error": None,
        }

    except Exception as e:
        logger.error(f"Error in intent_parser_async node: {e}")
        return {
            **state,
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "error": f"Intent parsing error: {str(e)}",
        }


def safety_check(state: AgentState) -> AgentState:
    """Perform safety check on the planned operation.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with risk assessment
    """
    try:
        intent = state["intent"]
        parameters = state["intent_parameters"]

        # Build a representative command for risk assessment
        command = _build_command_from_intent(intent, parameters)
        logger.info(f"Safety check: intent={intent}, command={command}")

        # Classify the risk using the synchronous rule-based function
        risk_level = classify_command_by_rules(command)
        logger.info(f"Risk level: {risk_level}")

        # For read-only operations (disk, file search, process, port, user list, env detect), don't require confirmation
        # Only require confirmation for user operations and higher risk activities
        safe_intents = {
            IntentType.DISK_MONITOR,
            IntentType.FILE_SEARCH,
            IntentType.PROCESS_MONITOR,
            IntentType.PORT_MONITOR,
            IntentType.USER_LIST,
            IntentType.ENVIRONMENT_DETECT,
        }
        if intent in safe_intents and risk_level in (RiskLevel.SAFE, RiskLevel.LOW):
            confirmation_required = False
        else:
            confirmation_required = risk_level >= RiskLevel.HIGH

        return {
            **state,
            "risk_level": risk_level,
            "risk_reasoning": f"Risk assessed based on command pattern: {command}",
            "confirmation_required": confirmation_required,
        }

    except Exception as e:
        logger.error(f"Error in safety_check node: {e}")
        return {
            **state,
            "risk_level": RiskLevel.UNKNOWN,
            "risk_reasoning": f"Safety check error: {str(e)}",
            "confirmation_required": True,  # Require confirmation on error
        }


def _build_command_from_intent(intent: IntentType, parameters: Dict[str, Any]) -> str:
    """Build a representative command string from intent and parameters.

    Args:
        intent: The operation type
        parameters: Operation parameters

    Returns:
        Command string for risk assessment
    """
    if intent == IntentType.DISK_MONITOR:
        path = parameters.get("path", "/")
        return f"df {path}"
    elif intent == IntentType.FILE_SEARCH:
        pattern = parameters.get("pattern", "*")
        path = parameters.get("path", ".")
        return f"find {path} -name '{pattern}'"
    elif intent == IntentType.PROCESS_MONITOR:
        process_name = parameters.get("process_name", "")
        return f"ps aux | grep {process_name}" if process_name else "ps aux"
    elif intent == IntentType.PORT_MONITOR:
        port = parameters.get("port", "")
        return f"netstat -tlnp | grep {port}" if port else "netstat -tlnp"
    elif intent == IntentType.USER_CREATE:
        username = parameters.get("username", "")
        return f"useradd {username}" if username else "useradd"
    elif intent == IntentType.USER_DELETE:
        username = parameters.get("username", "")
        return f"userdel {username}" if username else "userdel"
    elif intent == IntentType.USER_LIST:
        return "cat /etc/passwd"
    elif intent == IntentType.ENVIRONMENT_DETECT:
        return "uname -a"
    else:
        return "echo 'unknown operation'"


def confirmation_gate(state: AgentState) -> AgentState:
    """Handle user confirmation for risky operations.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with confirmation status
    """
    # If confirmation is not required, proceed
    if not state["confirmation_required"]:
        return {
            **state,
            "user_confirmed": True,
        }

    # If already confirmed, proceed
    if state["user_confirmed"]:
        return state

    # Wait for user confirmation
    # This is handled externally, so we just return the state
    return state


def should_confirm(state: AgentState) -> Literal["confirm", "proceed"]:
    """Determine if confirmation is needed.

    Args:
        state: Current agent state

    Returns:
        "confirm" if confirmation needed, "proceed" otherwise
    """
    if state["confirmation_required"] and not state["user_confirmed"]:
        return "confirm"
    return "proceed"


def task_planner(state: AgentState) -> AgentState:
    """Plan the execution steps for the operation.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with execution plan
    """
    intent = state["intent"]
    parameters = state["intent_parameters"]

    # Create execution plan based on intent
    if intent == IntentType.MULTI_STEP:
        # For multi-step, use parameters as plan
        steps = parameters.get("steps", [])
        plan = [{"step": i + 1, "action": step} for i, step in enumerate(steps)]
    else:
        # Single step operation - store tool name (not the tool object) for serialization
        plan = [
            {
                "step": 1,
                "action": intent.value,
                "parameters": parameters,
                "tool": intent.value,  # Store intent value as tool reference, not the tool object
            }
        ]

    return {
        **state,
        "execution_plan": plan,
        "current_step": 0,
    }


async def tool_router(state: AgentState) -> AgentState:
    """Route to appropriate tool and execute the operation.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with tool results
    """
    try:
        intent = state["intent"]
        parameters = state["intent_parameters"]

        # Get the appropriate tool
        intent_to_tool = _get_intent_to_tool()
        tool = intent_to_tool.get(intent)

        if tool is None:
            if intent == IntentType.MULTI_STEP:
                # Handle multi-step operations
                return await _execute_multi_step(state)
            else:
                return {
                    **state,
                    "error": f"No tool available for intent: {intent}",
                    "tool_results": [],
                }

        # Invoke the tool
        result = await tool.ainvoke(parameters)

        # Convert tool result to API-compatible format
        # The API expects tool results with: tool_name, command, success, exit_code, stdout, stderr, duration_ms
        # But also needs to preserve the original tool output for response formatting
        api_result = {
            "tool_name": tool.name,
            "command": result.get("command", ""),
            "success": result.get("success", False),
            "exit_code": 0 if result.get("success") else -1,
            "stdout": str(result.get("stdout", result.get("summary", ""))),
            "stderr": result.get("error", ""),
            "duration_ms": result.get("duration_ms", 0),
        }

        # Store both the API format and the original data for response formatting
        # We'll add a "_raw" field with the original tool result
        api_result["_raw"] = result

        return {
            **state,
            "tool_results": [api_result],
            "current_step": state["current_step"] + 1,
        }

    except Exception as e:
        logger.error(f"Error in tool_router node: {e}")
        return {
            **state,
            "error": f"Tool execution error: {str(e)}",
            "tool_results": [],
        }


async def _execute_multi_step(state: AgentState) -> AgentState:
    """Execute multi-step operations.

    Args:
        state: Current agent state

    Returns:
        Updated state with multi-step results
    """
    parse_intent_async = _get_parse_intent_async()
    steps = state["intent_parameters"].get("steps", [])
    results = []

    for i, step in enumerate(steps):
        try:
            # Parse each step as an intent
            step_result = await parse_intent_async(step)
            intent_to_tool = _get_intent_to_tool()
            tool = intent_to_tool.get(step_result.intent)

            if tool:
                result = await tool.ainvoke(step_result.parameters)
                results.append(result)
        except Exception as e:
            logger.error(f"Error executing step {i + 1}: {e}")
            results.append({"error": str(e), "step": i + 1})

    return {
        **state,
        "tool_results": results,
        "current_step": len(steps),
    }


def response_formatter(state: AgentState) -> AgentState:
    """Format the final response for the user.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with final response
    """
    try:
        # Get the original user message
        user_message = ""
        for msg in state["messages"]:
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        # Determine success by checking tool results
        # Success if: no error AND at least one tool result succeeded
        success = state["error"] is None
        if success and state.get("tool_results"):
            # Check if any tool actually succeeded
            any_tool_success = any(
                tr.get("success", False) for tr in state["tool_results"]
            )
            success = any_tool_success

        error = state["error"]

        # Prepare data
        data = {
            "intent": state["intent"].value,
            "parameters": state["intent_parameters"],
            "tool_results": state["tool_results"],
            "risk_level": state["risk_level"].value,
        }

        # Format response
        format_template_response = _get_format_template_response()
        response = format_template_response(
            intent=state["intent"],
            success=success,
            data=data,
            error=error,
        )

        return {
            **state,
            "final_response": response,
        }

    except Exception as e:
        logger.error(f"Error in response_formatter node: {e}")
        return {
            **state,
            "final_response": f"I encountered an error: {str(e)}",
        }


__all__ = [
    "intent_parser",
    "intent_parser_async",
    "safety_check",
    "confirmation_gate",
    "should_confirm",
    "task_planner",
    "tool_router",
    "response_formatter",
    "INTENT_TO_TOOL",
]
