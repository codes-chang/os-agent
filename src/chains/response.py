"""Response formatting chain for generating natural language responses.

This module provides both template-based and LLM-based response formatting
to generate clear, helpful natural language responses for users.
"""

import logging
from typing import Optional, List, Dict, Any

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.messages import AIMessage

from src.graph.state import IntentType, RiskLevel
from src.utils.config import settings


logger = logging.getLogger(__name__)


# Template-based responses for common scenarios
_RESPONSE_TEMPLATES = {
    IntentType.DISK_MONITOR: {
        "success": (
            "I've checked the disk usage for {path}. "
            "The filesystem is at {used_percent}% capacity "
            "with {available_gb}GB of space available."
        ),
        "error": "I encountered an error while checking disk usage: {error}",
    },
    IntentType.FILE_SEARCH: {
        "success": (
            "I found {matches} {match_type} matching '{pattern}' in {location}. "
            "{summary}"
        ),
        "error": "I encountered an error while searching for files: {error}",
    },
    IntentType.PROCESS_MONITOR: {
        "success": (
            "I've checked the process status. "
            "{process_info}"
        ),
        "error": "I encountered an error while checking processes: {error}",
    },
    IntentType.PORT_MONITOR: {
        "success": (
            "I've checked the port status. "
            "{port_info}"
        ),
        "error": "I encountered an error while checking ports: {error}",
    },
    IntentType.USER_CREATE: {
        "success": (
            "I've successfully created the user '{username}'. "
            "{additional_info}"
        ),
        "error": "I encountered an error while creating the user: {error}",
    },
    IntentType.USER_DELETE: {
        "success": (
            "I've successfully deleted the user '{username}'. "
            "{additional_info}"
        ),
        "error": "I encountered an error while deleting the user: {error}",
    },
    IntentType.ENVIRONMENT_DETECT: {
        "success": (
            "I've detected the system environment. "
            "{system_info}"
        ),
        "error": "I encountered an error while detecting the environment: {error}",
    },
    IntentType.MULTI_STEP: {
        "success": (
            "I've completed {completed} of {total} operations. "
            "{summary}"
        ),
        "error": "I encountered an error during the multi-step operation: {error}",
    },
    IntentType.UNKNOWN: {
        "success": "I've completed your request. {summary}",
        "error": "I encountered an error: {error}",
    },
}


# System prompt for LLM-based response formatting
_RESPONSE_SYSTEM_PROMPT = """You are a helpful Linux system operations assistant.

Your task is to generate clear, natural language responses to user requests
about system operations.

Guidelines:
- Be clear and concise
- Explain what was done and why
- Include relevant details from the operation results
- If there was an error, explain it in user-friendly terms
- If the operation was risky, mention what safety checks were performed
- Format technical information in a readable way
- Be professional but friendly

Respond with a natural language response only, no markdown formatting unless needed.
"""


def _create_response_chain(llm: ChatOpenAI):
    """Create the response formatting chain.

    Args:
        llm: The LLM instance to use for response generation

    Returns:
        A LangChain chain that formats responses
    """
    parser = StrOutputParser()

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", _RESPONSE_SYSTEM_PROMPT),
            (
                "user",
                "User request: {user_input}\n"
                "Intent: {intent}\n"
                "Success: {success}\n"
                "Data: {data}\n"
                "Error: {error}\n"
                "Risk level: {risk_level}\n"
                "Generate a helpful response:",
            ),
        ]
    )

    return prompt | llm | parser


def _create_llm(
    model: Optional[str] = None,
    temperature: float = 0.7,
    timeout: Optional[int] = None,
) -> ChatOpenAI:
    """Create an LLM instance for response formatting.

    Args:
        model: Model name to use (defaults to settings)
        temperature: Temperature for generation
        timeout: Request timeout in seconds

    Returns:
        Configured ChatOpenAI instance
    """
    if model is None:
        model = settings.llm.model
    if timeout is None:
        timeout = settings.llm.timeout

    return ChatOpenAI(
        model=model,
        temperature=temperature,
        timeout=timeout,
    )


def _format_data_value(data: Dict[str, Any], key: str, default: str = "") -> str:
    """Helper to safely format data values.

    Args:
        data: Data dictionary
        key: Key to look up
        default: Default value if key not found

    Returns:
        Formatted string value
    """
    value = data.get(key, default)
    if value is None:
        return default
    return str(value)


def format_template_response(
    intent: IntentType,
    success: bool,
    data: Dict[str, Any],
    error: Optional[str] = None,
) -> str:
    """Format a response using templates (no LLM required).

    This function provides fast, deterministic responses for common scenarios
    without requiring an LLM call.

    Args:
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed

    Returns:
        Formatted natural language response

    Example:
        >>> response = format_template_response(
        ...     intent=IntentType.DISK_MONITOR,
        ...     success=True,
        ...     data={"path": "/", "used_percent": 75, "available_gb": 25}
        ... )
        >>> print(response)
        I've checked the disk usage for /. The filesystem is at 75% capacity...
    """
    templates = _RESPONSE_TEMPLATES.get(intent, _RESPONSE_TEMPLATES[IntentType.UNKNOWN])
    template_key = "success" if success else "error"
    template = templates.get(template_key, templates["success"])

    try:
        # Format template based on intent type
        if intent == IntentType.DISK_MONITOR and success:
            return template.format(
                path=_format_data_value(data, "path", "/"),
                used_percent=_format_data_value(data, "used_percent", "N/A"),
                available_gb=_format_data_value(data, "available_gb", "N/A"),
            )
        elif intent == IntentType.FILE_SEARCH and success:
            return template.format(
                matches=_format_data_value(data, "matches", "0"),
                match_type=_format_data_value(data, "match_type", "files"),
                pattern=_format_data_value(data, "pattern", ""),
                location=_format_data_value(data, "path", "the specified location"),
                summary=_format_data_value(data, "summary", ""),
            )
        elif intent == IntentType.PROCESS_MONITOR and success:
            process_name = _format_data_value(data, "process_name", "processes")
            return template.format(
                process_info=f"Found information about {process_name}. "
                f"{_format_data_value(data, 'summary', '')}"
            )
        elif intent == IntentType.PORT_MONITOR and success:
            return template.format(
                port_info=f"Port information: {_format_data_value(data, 'summary', 'No issues found')}"
            )
        elif intent == IntentType.USER_CREATE and success:
            return template.format(
                username=_format_data_value(data, "username", "user"),
                additional_info=_format_data_value(data, "additional_info", ""),
            )
        elif intent == IntentType.USER_DELETE and success:
            return template.format(
                username=_format_data_value(data, "username", "user"),
                additional_info=_format_data_value(data, "additional_info", ""),
            )
        elif intent == IntentType.ENVIRONMENT_DETECT and success:
            return template.format(
                system_info=_format_data_value(
                    data, "summary", "System information collected."
                )
            )
        elif intent == IntentType.MULTI_STEP and success:
            return template.format(
                completed=_format_data_value(data, "completed_steps", "0"),
                total=_format_data_value(data, "total_steps", "0"),
                summary=_format_data_value(data, "summary", "All operations completed."),
            )
        elif success:
            return template.format(summary=_format_data_value(data, "summary", "Done."))
        else:
            # Error case
            return template.format(error=error or "An unknown error occurred")

    except (KeyError, ValueError) as e:
        logger.warning(f"Template formatting error: {e}")
        # Fallback response
        if success:
            return f"Operation completed successfully. {_format_data_value(data, 'summary', '')}"
        else:
            return f"Operation failed: {error or 'Unknown error'}"


def format_response(
    user_input: str,
    intent: IntentType,
    success: bool,
    data: Dict[str, Any],
    error: Optional[str] = None,
    risk_level: RiskLevel = RiskLevel.UNKNOWN,
    context: Optional[List[Dict[str, Any]]] = None,
    llm: Optional[ChatOpenAI] = None,
    use_template: bool = False,
) -> str:
    """Format a natural language response for the user.

    This function uses LLM-based formatting by default for more natural
    responses, but can fall back to template-based formatting.

    Args:
        user_input: The original user request
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed
        risk_level: Risk level of the operation (for context)
        context: Optional conversation history
        llm: Optional LLM instance (creates default if not provided)
        use_template: Force template-based formatting instead of LLM

    Returns:
        Formatted natural language response

    Example:
        >>> response = format_response(
        ...     user_input="Check disk usage",
        ...     intent=IntentType.DISK_MONITOR,
        ...     success=True,
        ...     data={"/": {"used_percent": 75}}
        ... )
    """
    # Use template if requested or if data is simple
    if use_template or (llm is None and _is_simple_response(intent, success, data)):
        return format_template_response(intent, success, data, error)

    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.7)

        # Create the chain
        chain = _create_response_chain(llm)

        # Prepare input
        chain_input = {
            "user_input": user_input,
            "intent": intent.value,
            "success": success,
            "data": str(data),
            "error": error or "",
            "risk_level": risk_level.value,
        }

        # Add context if available
        if context:
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {user_input}"
            )

        # Invoke the chain
        response = chain.invoke(chain_input)
        return response

    except Exception as e:
        logger.error(f"Error in LLM response formatting: {e}")
        # Fall back to template
        return format_template_response(intent, success, data, error)


async def format_response_async(
    user_input: str,
    intent: IntentType,
    success: bool,
    data: Dict[str, Any],
    error: Optional[str] = None,
    risk_level: RiskLevel = RiskLevel.UNKNOWN,
    context: Optional[List[Dict[str, Any]]] = None,
    llm: Optional[ChatOpenAI] = None,
    use_template: bool = False,
) -> str:
    """Async version of format_response.

    Args:
        user_input: The original user request
        intent: The type of operation that was performed
        success: Whether the operation succeeded
        data: Operation result data
        error: Error message if operation failed
        risk_level: Risk level of the operation (for context)
        context: Optional conversation history
        llm: Optional LLM instance (creates default if not provided)
        use_template: Force template-based formatting instead of LLM

    Returns:
        Formatted natural language response
    """
    # Use template if requested or if data is simple
    if use_template or (llm is None and _is_simple_response(intent, success, data)):
        return format_template_response(intent, success, data, error)

    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.7)

        # Create the chain
        chain = _create_response_chain(llm)

        # Prepare input
        chain_input = {
            "user_input": user_input,
            "intent": intent.value,
            "success": success,
            "data": str(data),
            "error": error or "",
            "risk_level": risk_level.value,
        }

        # Add context if available
        if context:
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {user_input}"
            )

        # Invoke the chain asynchronously
        response = await chain.ainvoke(chain_input)
        return response

    except Exception as e:
        logger.error(f"Error in LLM response formatting: {e}")
        # Fall back to template
        return format_template_response(intent, success, data, error)


def _is_simple_response(intent: IntentType, success: bool, data: Dict[str, Any]) -> bool:
    """Check if response is simple enough for template formatting.

    Args:
        intent: The operation type
        success: Whether operation succeeded
        data: Operation data

    Returns:
        True if template formatting is sufficient
    """
    # Use template for simple success cases with structured data
    if success and intent in [
        IntentType.DISK_MONITOR,
        IntentType.USER_CREATE,
        IntentType.USER_DELETE,
        IntentType.ENVIRONMENT_DETECT,
    ]:
        return bool(data)  # Has structured data
    return False


class ResponseFormatter:
    """Reusable response formatter with configuration.

    This class provides a configurable response formatter that can be
    instantiated once and reused across multiple requests.
    """

    def __init__(
        self,
        llm: Optional[ChatOpenAI] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        prefer_template: bool = False,
    ):
        """Initialize the response formatter.

        Args:
            llm: Optional LLM instance
            model: Model name (if llm not provided)
            temperature: Temperature for generation
            prefer_template: Whether to prefer templates over LLM
        """
        if llm is not None:
            self.llm = llm
        else:
            self.llm = _create_llm(model=model, temperature=temperature)

        self.prefer_template = prefer_template

    def format(
        self,
        user_input: str,
        intent: IntentType,
        success: bool,
        data: Dict[str, Any],
        error: Optional[str] = None,
        risk_level: RiskLevel = RiskLevel.UNKNOWN,
        context: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Format a natural language response.

        Args:
            user_input: The original user request
            intent: The type of operation that was performed
            success: Whether the operation succeeded
            data: Operation result data
            error: Error message if operation failed
            risk_level: Risk level of the operation
            context: Optional conversation history

        Returns:
            Formatted natural language response
        """
        return format_response(
            user_input=user_input,
            intent=intent,
            success=success,
            data=data,
            error=error,
            risk_level=risk_level,
            context=context,
            llm=self.llm,
            use_template=self.prefer_template,
        )

    async def format_async(
        self,
        user_input: str,
        intent: IntentType,
        success: bool,
        data: Dict[str, Any],
        error: Optional[str] = None,
        risk_level: RiskLevel = RiskLevel.UNKNOWN,
        context: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Async version of format.

        Args:
            user_input: The original user request
            intent: The type of operation that was performed
            success: Whether the operation succeeded
            data: Operation result data
            error: Error message if operation failed
            risk_level: Risk level of the operation
            context: Optional conversation history

        Returns:
            Formatted natural language response
        """
        return await format_response_async(
            user_input=user_input,
            intent=intent,
            success=success,
            data=data,
            error=error,
            risk_level=risk_level,
            context=context,
            llm=self.llm,
            use_template=self.prefer_template,
        )


# Global formatter instance
_formatter: Optional[ResponseFormatter] = None


def get_formatter() -> ResponseFormatter:
    """Get the global response formatter instance.

    Returns:
        The shared ResponseFormatter instance
    """
    global _formatter
    if _formatter is None:
        _formatter = ResponseFormatter()
    return _formatter


__all__ = [
    "format_response",
    "format_response_async",
    "format_template_response",
    "ResponseFormatter",
    "get_formatter",
]
