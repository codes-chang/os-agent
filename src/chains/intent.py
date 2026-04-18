"""Intent parsing chain for understanding user requests.

This module uses an LLM to classify user requests into intent types
and extract relevant parameters for execution.
"""

import json
import logging
from typing import Optional, List, Dict, Any

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from pydantic import BaseModel, Field

from src.graph.state import IntentType
from src.utils.config import settings


logger = logging.getLogger(__name__)


# System prompt for intent parsing
# Note: Using double braces {{}} to escape in f-string templates
INTENT_SYSTEM_PROMPT = """You are an intelligent intent parser for a Linux system operations agent.

Your task is to analyze user requests and classify them into one of the following intent types:

1. disk_monitor - User wants to check disk usage, filesystem information, or disk space
   Parameters to extract: path (optional), threshold_mb (optional), human_readable (optional)

2. file_search - User wants to find files or directories matching a pattern
   Parameters to extract: pattern (required), path (optional, default: current), file_type (optional)

3. process_monitor - User wants to check running processes, CPU/memory usage
   Parameters to extract: process_name (optional), filter_by (optional: cpu/memory)

4. port_monitor - User wants to check what's listening on a port or network connections
   Parameters to extract: port (optional), protocol (optional: tcp/udp), state (optional)

5. user_create - User wants to create a new user account
   Parameters to extract: username (required), home_dir (optional), shell (optional), groups (optional)

6. user_delete - User wants to delete a user account
   Parameters to extract: username (required), remove_home (optional, default: false)

7. user_list - User wants to list existing users, see what users are on the system, or query user information
   Parameters to extract: (none required), may include filter (optional) to filter users

8. environment_detect - User wants to know system information (OS, distribution, kernel, etc.)
   Parameters to extract: (none required, may include specific_info)

8. multi_step - User wants to perform multiple operations or a complex workflow
   Parameters to extract: steps (array of operations), dependencies (optional)

9. unknown - Unable to determine the intent confidently
   Parameters to extract: (none)

Response format (JSON):
Respond ONLY with valid JSON, no markdown formatting.
Example format:
{{"intent": "intent_type", "parameters": {{"param1": "value1"}}, "confidence": 0.95, "reasoning": "explanation"}}

Guidelines:
- Set confidence between 0.0 and 1.0 based on how clear the intent is
- Extract all relevant parameters mentioned in the user request
- For ambiguous requests, choose the most likely intent but set lower confidence
- Use reasonable defaults when parameters aren't specified
- Consider conversation context when available
"""


class IntentChainResult(BaseModel):
    """Result from intent parsing chain.

    Attributes:
        intent: The classified intent type
        parameters: Extracted parameters for the intent
        confidence: Confidence score from 0.0 to 1.0
        reasoning: Explanation of why this intent was chosen
    """

    intent: IntentType
    parameters: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    reasoning: str = Field(default="")


# Create the intent parsing chain
def _parse_json_output(output: str) -> Dict[str, Any]:
    """Parse JSON from LLM output, handling markdown code blocks.

    Args:
        output: Raw LLM output string

    Returns:
        Parsed JSON dictionary
    """
    # Remove markdown code blocks if present
    if "```json" in output:
        output = output.split("```json")[1].split("```")[0].strip()
    elif "```" in output:
        output = output.split("```")[1].split("```")[0].strip()

    try:
        return json.loads(output)
    except json.JSONDecodeError:
        # Try to find JSON object in the output
        start = output.find("{")
        end = output.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(output[start:end])
            except json.JSONDecodeError:
                pass
        raise


def _create_intent_chain(llm: ChatOpenAI):
    """Create the intent parsing chain.

    Args:
        llm: The LLM instance to use for parsing

    Returns:
        A LangChain chain that parses intent from user input
    """
    parser = StrOutputParser()

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", INTENT_SYSTEM_PROMPT + "\n\nRespond ONLY with valid JSON, no markdown formatting."),
            ("user", "User request: {user_input}"),
        ]
    )

    return prompt | llm | parser


def _create_llm(
    model: Optional[str] = None,
    temperature: float = 0.0,
    timeout: Optional[int] = None,
) -> ChatOpenAI:
    """Create an LLM instance for intent parsing.

    Args:
        model: Model name to use (defaults to settings)
        temperature: Temperature for generation (default: 0 for consistent parsing)
        timeout: Request timeout in seconds

    Returns:
        Configured ChatOpenAI instance
    """
    if model is None:
        model = settings.llm.model
    if timeout is None:
        timeout = settings.llm.timeout

    kwargs = {
        "model": model,
        "temperature": temperature,
        "timeout": timeout,
    }

    # Add API key and base URL if configured
    if settings.llm.api_key:
        kwargs["api_key"] = settings.llm.api_key
    if settings.llm.api_base:
        kwargs["base_url"] = settings.llm.api_base

    return ChatOpenAI(**kwargs)


def parse_intent(
    user_input: str,
    context: Optional[List[Dict[str, Any]]] = None,
    llm: Optional[ChatOpenAI] = None,
) -> IntentChainResult:
    """Parse user input to determine intent and extract parameters.

    Args:
        user_input: The user's natural language request
        context: Optional conversation history for context
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        IntentChainResult with classified intent and extracted parameters

    Example:
        >>> result = parse_intent("Check disk usage for /home")
        >>> result.intent
        <IntentType.DISK_MONITOR>
        >>> result.parameters
        {'path': '/home'}
    """
    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.0)

        # Create the chain
        chain = _create_intent_chain(llm)

        # Prepare input
        chain_input = {"user_input": user_input}
        if context:
            # Add context to help with ambiguous requests
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]  # Last 3 messages
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {user_input}"
            )

        # Invoke the chain
        raw_output = chain.invoke(chain_input)

        # Parse JSON from the output
        try:
            raw_result = _parse_json_output(raw_output)
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse LLM output as JSON: {e}")
            return IntentChainResult(
                intent=IntentType.UNKNOWN,
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}",
            )

        # Parse and validate the result
        intent_str = raw_result.get("intent", "unknown")
        try:
            intent = IntentType(intent_str)
        except ValueError:
            logger.warning(f"Unknown intent type: {intent_str}")
            intent = IntentType.UNKNOWN

        # Clean parameters: remove None values to let schema defaults apply
        raw_params = raw_result.get("parameters", {})
        cleaned_params = {k: v for k, v in raw_params.items() if v is not None}

        return IntentChainResult(
            intent=intent,
            parameters=cleaned_params,
            confidence=float(raw_result.get("confidence", 0.5)),
            reasoning=raw_result.get("reasoning", ""),
        )

    except Exception as e:
        logger.error(f"Error parsing intent: {e}")
        # Return a safe default on error
        return IntentChainResult(
            intent=IntentType.UNKNOWN,
            parameters={},
            confidence=0.0,
            reasoning=f"Error during intent parsing: {str(e)}",
        )


async def parse_intent_async(
    user_input: str,
    context: Optional[List[Dict[str, Any]]] = None,
    llm: Optional[ChatOpenAI] = None,
) -> IntentChainResult:
    """Async version of parse_intent.

    Args:
        user_input: The user's natural language request
        context: Optional conversation history for context
        llm: Optional LLM instance (creates default if not provided)

    Returns:
        IntentChainResult with classified intent and extracted parameters
    """
    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.0)

        # Create the chain
        chain = _create_intent_chain(llm)

        # Prepare input
        chain_input = {"user_input": user_input}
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
        raw_output = await chain.ainvoke(chain_input)

        # Parse JSON from the output
        try:
            raw_result = _parse_json_output(raw_output)
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse LLM output as JSON: {e}")
            return IntentChainResult(
                intent=IntentType.UNKNOWN,
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}",
            )

        # Parse and validate the result
        intent_str = raw_result.get("intent", "unknown")
        try:
            intent = IntentType(intent_str)
        except ValueError:
            logger.warning(f"Unknown intent type: {intent_str}")
            intent = IntentType.UNKNOWN

        # Clean parameters: remove None values to let schema defaults apply
        raw_params = raw_result.get("parameters", {})
        cleaned_params = {k: v for k, v in raw_params.items() if v is not None}

        return IntentChainResult(
            intent=intent,
            parameters=cleaned_params,
            confidence=float(raw_result.get("confidence", 0.5)),
            reasoning=raw_result.get("reasoning", ""),
        )

    except Exception as e:
        logger.error(f"Error parsing intent: {e}")
        return IntentChainResult(
            intent=IntentType.UNKNOWN,
            parameters={},
            confidence=0.0,
            reasoning=f"Error during intent parsing: {str(e)}",
        )


class IntentParser:
    """Reusable intent parser with configuration.

    This class provides a configurable intent parser that can be
    instantiated once and reused across multiple requests.
    """

    def __init__(
        self,
        llm: Optional[ChatOpenAI] = None,
        model: Optional[str] = None,
        temperature: float = 0.0,
    ):
        """Initialize the intent parser.

        Args:
            llm: Optional LLM instance
            model: Model name (if llm not provided)
            temperature: Temperature for generation
        """
        if llm is not None:
            self.llm = llm
        else:
            self.llm = _create_llm(model=model, temperature=temperature)

        self._chain = _create_intent_chain(self.llm)

    def parse(
        self,
        user_input: str,
        context: Optional[List[Dict[str, Any]]] = None,
    ) -> IntentChainResult:
        """Parse user input to determine intent.

        Args:
            user_input: The user's natural language request
            context: Optional conversation history

        Returns:
            IntentChainResult with classified intent
        """
        return parse_intent(user_input, context, self.llm)

    async def parse_async(
        self,
        user_input: str,
        context: Optional[List[Dict[str, Any]]] = None,
    ) -> IntentChainResult:
        """Async version of parse.

        Args:
            user_input: The user's natural language request
            context: Optional conversation history

        Returns:
            IntentChainResult with classified intent
        """
        return await parse_intent_async(user_input, context, self.llm)


# Global parser instance
_parser: Optional[IntentParser] = None


def get_parser() -> IntentParser:
    """Get the global intent parser instance.

    Returns:
        The shared IntentParser instance
    """
    global _parser
    if _parser is None:
        _parser = IntentParser()
    return _parser


__all__ = [
    "parse_intent",
    "parse_intent_async",
    "IntentParser",
    "IntentChainResult",
    "INTENT_SYSTEM_PROMPT",
    "get_parser",
]
