"""Intent parsing chain for understanding user requests.

This module uses an LLM to classify user requests into intent types
and extract relevant parameters for execution.
"""

from __future__ import annotations

import json
import logging
import re
from difflib import SequenceMatcher
from typing import Optional, List, Dict, Any

try:
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.output_parsers import StrOutputParser
    LLM_LIBS_AVAILABLE = True
except ImportError:
    ChatOpenAI = Any
    ChatPromptTemplate = None
    StrOutputParser = None
    LLM_LIBS_AVAILABLE = False

from pydantic import BaseModel, Field

from src.graph.state import IntentType
from src.utils.config import settings
from src.utils.nlu import extract_port_reference, normalize_port_mention


logger = logging.getLogger(__name__)


_FUZZY_INTENT_PHRASES: Dict[IntentType, List[str]] = {
    IntentType.DISK_MONITOR: [
        "\u67e5\u770b\u78c1\u76d8",
        "\u68c0\u67e5\u78c1\u76d8\u7a7a\u95f4",
        "\u78c1\u76d8\u5269\u4f59\u7a7a\u95f4",
        "check disk usage",
    ],
    IntentType.FILE_SEARCH: [
        "\u67e5\u627e\u6587\u4ef6",
        "\u641c\u7d22\u6587\u4ef6",
        "\u627e\u6587\u4ef6",
        "find files",
    ],
    IntentType.PROCESS_MONITOR: [
        "\u663e\u793a\u6b63\u5728\u8fd0\u884c\u7684\u8fdb\u7a0b",
        "\u663e\u793a CPU \u5360\u7528\u6700\u9ad8\u7684\u8fdb\u7a0b",
        "\u663e\u793a\u5185\u5b58\u5360\u7528\u6700\u9ad8\u7684\u8fdb\u7a0b",
        "\u67e5\u770b\u8fdb\u7a0b",
        "show running processes",
    ],
    IntentType.PORT_MONITOR: [
        "\u68c0\u67e5\u7aef\u53e3",
        "\u68c0\u67e5\u53f7\u7aef\u53e3",
        "\u67e5\u770b\u7aef\u53e3",
        "check port",
    ],
    IntentType.USER_CREATE: [
        "\u521b\u5efa\u7528\u6237",
        "\u65b0\u589e\u7528\u6237",
        "\u6dfb\u52a0\u7528\u6237",
        "create user",
    ],
    IntentType.USER_DELETE: [
        "\u5220\u9664\u7528\u6237",
        "\u79fb\u9664\u7528\u6237",
        "delete user",
    ],
    IntentType.USER_LIST: [
        "\u5217\u51fa\u7528\u6237",
        "\u7528\u6237\u5217\u8868",
        "\u67e5\u770b\u7528\u6237",
        "list users",
    ],
    IntentType.ENVIRONMENT_DETECT: [
        "\u67e5\u770b\u5f53\u524d\u7cfb\u7edf\u73af\u5883",
        "\u7cfb\u7edf\u4fe1\u606f",
        "\u67e5\u770b\u73af\u5883",
        "system info",
    ],
}


def _normalize_for_fuzzy_match(text: str) -> str:
    """Normalize text for lightweight fuzzy intent matching."""
    lowered = (text or "").strip().lower()
    lowered = re.sub(r"\d+", "", lowered)
    return re.sub(r"[\s`~!@#$%^&*()\-_=+\[\]{}\\|;:'\",.<>/?，。！？；：、（）【】《》“”‘’]+", "", lowered)


def _partial_similarity(text: str, phrase: str) -> float:
    """Compute a containment-friendly similarity score for short commands."""
    if not text or not phrase:
        return 0.0
    if text == phrase:
        return 1.0

    shorter, longer = (text, phrase) if len(text) <= len(phrase) else (phrase, text)
    best = 0.0

    if shorter in longer:
        best = len(shorter) / max(len(longer), 1)

    best = max(best, SequenceMatcher(None, text, phrase).ratio())

    window_size = len(shorter)
    if window_size and len(longer) > window_size:
        for start in range(0, len(longer) - window_size + 1):
            window = longer[start : start + window_size]
            best = max(best, SequenceMatcher(None, shorter, window).ratio())
            if best >= 0.99:
                break

    return best


def _fuzzy_threshold(phrase_length: int) -> float:
    """Use stricter thresholds for shorter phrases to avoid false positives."""
    if phrase_length <= 4:
        return 0.75
    if phrase_length <= 6:
        return 0.8
    return 0.72


def _match_fuzzy_intent(user_input: str) -> Optional[tuple[IntentType, float, str]]:
    """Match truncated or slightly incomplete commands to a known intent."""
    normalized_input = _normalize_for_fuzzy_match(user_input)
    if len(normalized_input) < 3:
        return None

    best_match: Optional[tuple[IntentType, float, str]] = None

    for intent, phrases in _FUZZY_INTENT_PHRASES.items():
        for phrase in phrases:
            normalized_phrase = _normalize_for_fuzzy_match(phrase)
            if len(normalized_phrase) < 3:
                continue

            score = _partial_similarity(normalized_input, normalized_phrase)
            if score < _fuzzy_threshold(len(normalized_phrase)):
                continue

            if best_match is None or score > best_match[1]:
                best_match = (intent, score, phrase)

    return best_match


def _build_heuristic_result(
    intent: IntentType,
    text: str,
    confidence: float,
    reasoning: str,
) -> IntentChainResult:
    """Build a heuristic result with lightweight parameter extraction."""
    path_match = re.search(r"(/[^\s]+)", text)
    port_value = _extract_port_reference(text)

    def username_from_text() -> Optional[str]:
        match = re.search(r"(?:user|\u7528\u6237)\s+([a-zA-Z0-9._-]+)", text, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    parameters: Dict[str, Any] = {}
    if intent == IntentType.DISK_MONITOR:
        parameters = {"path": path_match.group(1) if path_match else "/"}
    elif intent == IntentType.FILE_SEARCH:
        parameters = {
            "pattern": _extract_file_search_pattern(text) or "*",
            "path": _extract_file_search_path(text) or "/",
        }
    elif intent == IntentType.PORT_MONITOR:
        parameters = {"port": port_value}
    elif intent in {IntentType.USER_CREATE, IntentType.USER_DELETE}:
        parameters = {"username": username_from_text() or "testuser"}

    return IntentChainResult(
        intent=intent,
        parameters=parameters,
        confidence=confidence,
        reasoning=reasoning,
    )


def _extract_file_search_path(user_input: str) -> Optional[str]:
    """Extract an explicit search path from a file-search request."""
    if not user_input:
        return None

    scoped_match = re.search(
        r"(?:\b(?:in|under|inside|within|at|from)\b|在)\s+(/[^\s]+)",
        user_input,
        re.IGNORECASE,
    )
    raw_path = scoped_match.group(1) if scoped_match else None
    if raw_path is None:
        fallback_match = re.search(r"(/[^\s]+)", user_input)
        raw_path = fallback_match.group(1) if fallback_match else None

    if raw_path is None:
        return None

    return raw_path.rstrip(".,!?;:)'\"")


def _extract_file_search_pattern(user_input: str) -> Optional[str]:
    """Extract an explicit filename or wildcard from a file-search request."""
    if not user_input:
        return None

    lowered = user_input.lower()
    alias_patterns = {
        r"\blog files?\b": "*.log",
        r"\btext files?\b": "*.txt",
        r"\btxt files?\b": "*.txt",
        r"\bjson files?\b": "*.json",
    }
    for phrase, normalized_pattern in alias_patterns.items():
        if re.search(phrase, lowered):
            return normalized_pattern

    explicit_target = re.search(
        r"(?:\b(?:find|search|look for)\b|查找|搜索)\s+(.+?)\s+(?:\b(?:in|under|inside|within|at|from)\b|在)\s+/",
        user_input,
        re.IGNORECASE,
    )
    if explicit_target:
        candidate = explicit_target.group(1).strip().strip("'\"")
        candidate = re.sub(r"^(?:all|any)\s+", "", candidate, flags=re.IGNORECASE)
        if re.fullmatch(r"\*?[\w.-]*\.[\w.*-]+", candidate):
            return candidate

    token_match = re.search(
        r"(?:^|[\s'\"`])(\*?[\w.-]*\.[\w.*-]+)(?=$|[\s'\"`,;:!?])",
        user_input,
    )
    if token_match:
        return token_match.group(1)

    return None


def _extract_port_reference(user_input: str) -> Optional[int]:
    """Extract a port number from mixed English/Chinese phrasing."""
    return extract_port_reference(user_input)


def _normalize_intent_parameters(
    user_input: str,
    intent: IntentType,
    parameters: Dict[str, Any],
) -> Dict[str, Any]:
    """Apply lightweight post-processing to extracted parameters."""
    cleaned = {k: v for k, v in parameters.items() if v is not None}

    if intent == IntentType.FILE_SEARCH:
        extracted_path = _extract_file_search_path(user_input)
        extracted_pattern = _extract_file_search_pattern(user_input)

        if ("path" not in cleaned or cleaned["path"] in {"", "/", "."}) and extracted_path:
            cleaned["path"] = extracted_path

        if ("pattern" not in cleaned or cleaned["pattern"] in {"", "*"}) and extracted_pattern:
            cleaned["pattern"] = extracted_pattern

        cleaned.setdefault("path", extracted_path or "/")
        cleaned.setdefault("pattern", extracted_pattern or "*")

    if intent == IntentType.PORT_MONITOR:
        extracted_port = _extract_port_reference(user_input)
        if extracted_port is not None and cleaned.get("port") != extracted_port:
            cleaned["port"] = extracted_port

    if intent == IntentType.PROCESS_MONITOR:
        lowered = user_input.lower()

        if "process_name" not in cleaned and "filter" in cleaned:
            cleaned["process_name"] = cleaned["filter"]

        if any(token in lowered for token in ["memory", "mem", "内存", "記憶體"]):
            cleaned["filter_by"] = "memory"
        elif any(token in lowered for token in ["cpu", "处理器", "處理器"]):
            cleaned["filter_by"] = "cpu"

        if "process_name" not in cleaned:
            english_match = re.search(
                r"\b(?:show|list|check|display)\s+([a-zA-Z][\w.-]*)\s+process(?:es)?\b",
                user_input,
                re.IGNORECASE,
            )
            chinese_match = re.search(r"([a-zA-Z][\w.-]*)\s*进程", user_input)
            match = english_match or chinese_match
            if match:
                candidate = match.group(1)
                if candidate.lower() not in {"running", "current", "top", "all"}:
                    cleaned["process_name"] = candidate

        if cleaned.get("filter_by") in {"cpu", "memory"} and "limit" not in cleaned:
            cleaned["limit"] = 8

    return cleaned


def _heuristic_parse_intent(user_input: str) -> IntentChainResult:
    """Best-effort fallback parser for local development without LLM libs."""
    text = user_input.strip()
    lowered = text.lower()

    def username_from_text() -> Optional[str]:
        match = re.search(r"(?:user|用户)\s+([a-zA-Z0-9._-]+)", text, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

    import re

    if any(word in lowered for word in ["disk", "filesystem", "storage", "磁盘", "硬盘"]):
        path_match = re.search(r"(/[^\s]+)", text)
        return IntentChainResult(
            intent=IntentType.DISK_MONITOR,
            parameters={"path": path_match.group(1) if path_match else "/"},
            confidence=0.85,
            reasoning="Heuristic fallback matched disk-monitor keywords",
        )

    if any(word in lowered for word in ["find", "search", "查找", "搜索"]):
        pattern_match = re.search(r"(?:for|name|named|查找|搜索)\s+([^\s]+)", text, re.IGNORECASE)
        return IntentChainResult(
            intent=IntentType.FILE_SEARCH,
            parameters={"pattern": pattern_match.group(1) if pattern_match else "*", "path": "/"},
            confidence=0.75,
            reasoning="Heuristic fallback matched file-search keywords",
        )

    if any(word in lowered for word in ["process", "cpu", "memory", "进程"]):
        return IntentChainResult(
            intent=IntentType.PROCESS_MONITOR,
            parameters={},
            confidence=0.8,
            reasoning="Heuristic fallback matched process-monitor keywords",
        )

    if any(word in lowered for word in ["port", "listen", "端口"]):
        port_match = re.search(r"\b(\d{2,5})\b", text)
        return IntentChainResult(
            intent=IntentType.PORT_MONITOR,
            parameters={"port": int(port_match.group(1)) if port_match else None},
            confidence=0.8,
            reasoning="Heuristic fallback matched port-monitor keywords",
        )

    if any(word in lowered for word in ["create user", "add user", "创建用户", "新增用户"]):
        return IntentChainResult(
            intent=IntentType.USER_CREATE,
            parameters={"username": username_from_text() or "testuser"},
            confidence=0.8,
            reasoning="Heuristic fallback matched user-create keywords",
        )

    if any(word in lowered for word in ["delete user", "remove user", "删除用户"]):
        return IntentChainResult(
            intent=IntentType.USER_DELETE,
            parameters={"username": username_from_text() or "testuser"},
            confidence=0.8,
            reasoning="Heuristic fallback matched user-delete keywords",
        )

    if any(word in lowered for word in ["list users", "show users", "用户列表", "列出用户"]):
        return IntentChainResult(
            intent=IntentType.USER_LIST,
            parameters={},
            confidence=0.8,
            reasoning="Heuristic fallback matched user-list keywords",
        )

    if any(word in lowered for word in ["environment", "system info", "os", "系统环境", "系统信息", "当前系统"]):
        return IntentChainResult(
            intent=IntentType.ENVIRONMENT_DETECT,
            parameters={},
            confidence=0.85,
            reasoning="Heuristic fallback matched environment-detect keywords",
        )

    fuzzy_match = _match_fuzzy_intent(text)
    if fuzzy_match:
        matched_intent, score, phrase = fuzzy_match
        return _build_heuristic_result(
            intent=matched_intent,
            text=text,
            confidence=min(0.84, round(score, 2)),
            reasoning=f"Heuristic fallback fuzzy-matched '{phrase}'",
        )

    return IntentChainResult(
        intent=IntentType.UNKNOWN,
        parameters={},
        confidence=0.3,
        reasoning="Heuristic fallback could not confidently classify the request",
    )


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
- Treat speech-recognition spacing like "端口80 0 0" as the concrete port 8000 when surrounding words clearly indicate a port check
- For ambiguous requests, choose the most likely intent but set lower confidence
- Use reasonable defaults when parameters aren't specified
- Consider conversation context when available

**IMPORTANT: Multi-Intent Detection**
- If the user request contains multiple operations connected by "和"/"and"/"还有"/"以及" (e.g., "检查磁盘和内存"), classify as multi_step
- Examples of multi-intent requests:
  * "检查磁盘和内存" → multi_step with steps: ["检查磁盘", "检查内存"]
  * "查看端口和进程" → multi_step with steps: ["查看端口", "查看进程"]
  * "搜索日志和检查用户" → multi_step with steps: ["搜索日志", "检查用户"]
- For multi_step, extract steps as an array of operation descriptions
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
    if not LLM_LIBS_AVAILABLE:
        raise RuntimeError("LLM dependencies are not installed")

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
    if not LLM_LIBS_AVAILABLE:
        raise RuntimeError("LLM dependencies are not installed")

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
    if not LLM_LIBS_AVAILABLE:
        result = _heuristic_parse_intent(user_input)
        result.parameters = _normalize_intent_parameters(user_input, result.intent, result.parameters)
        return result

    # Fast path: For clear, unambiguous intents, skip LLM and use heuristic directly
    # This prevents context pollution from affecting simple commands
    lowered = user_input.lower().strip()
    clear_intent_keywords = {
        IntentType.USER_LIST: ["用户列表", "列出用户", "list users", "show users", "all users"],
        IntentType.DISK_MONITOR: ["磁盘", "硬盘", "disk usage", "filesystem"],
        IntentType.PROCESS_MONITOR: ["进程", "cpu占用", "内存占用", "进程列表"],
        IntentType.ENVIRONMENT_DETECT: ["系统环境", "系统信息", "system info", "environment"],
    }

    for intent, keywords in clear_intent_keywords.items():
        if any(keyword in lowered for keyword in keywords):
            # For user_list, environment_detect, and other read-only operations, skip context
            if intent in {IntentType.USER_LIST, IntentType.ENVIRONMENT_DETECT}:
                result = _heuristic_parse_intent(user_input)
                result.parameters = _normalize_intent_parameters(user_input, result.intent, result.parameters)
                logger.info(f"Fast path matched intent {intent} for input: {user_input}")
                return result

    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.0)

        # Create the chain
        chain = _create_intent_chain(llm)
        normalized_input = normalize_port_mention(user_input)

        # Prepare input
        chain_input = {"user_input": normalized_input}
        if context:
            # Add context to help with ambiguous requests
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]  # Last 3 messages
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {normalized_input}"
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

        raw_params = raw_result.get("parameters", {})
        cleaned_params = _normalize_intent_parameters(user_input, intent, raw_params)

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
    if not LLM_LIBS_AVAILABLE:
        result = _heuristic_parse_intent(user_input)
        result.parameters = _normalize_intent_parameters(user_input, result.intent, result.parameters)
        return result

    try:
        # Create or use provided LLM
        if llm is None:
            llm = _create_llm(temperature=0.0)

        # Create the chain
        chain = _create_intent_chain(llm)
        normalized_input = normalize_port_mention(user_input)

        # Prepare input
        chain_input = {"user_input": normalized_input}
        if context:
            context_str = "\n".join(
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in context[-3:]
            )
            chain_input["user_input"] = (
                f"Conversation context:\n{context_str}\n\n"
                f"Current request: {normalized_input}"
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

        raw_params = raw_result.get("parameters", {})
        cleaned_params = _normalize_intent_parameters(user_input, intent, raw_params)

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
