"""Ambiguity resolution chain for short or under-specified requests."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

try:
    from openai import OpenAI, AsyncOpenAI

    OPENAI_SDK_AVAILABLE = True
except ImportError:
    OpenAI = Any
    AsyncOpenAI = Any
    OPENAI_SDK_AVAILABLE = False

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
from src.utils.compat import BaseMessage, HumanMessage, AIMessage
from src.utils.config import settings
from src.utils.nlu import (
    extract_port_reference,
    has_explicit_port_context,
    normalize_port_mention,
)


logger = logging.getLogger(__name__)

AMBIGUITY_SYSTEM_PROMPT = """You resolve ambiguous user requests for a Linux operations assistant.

Allowed intents:
- disk_monitor
- file_search
- process_monitor
- port_monitor
- user_create
- user_delete
- user_list
- environment_detect
- multi_step
- unknown

Rules:
- Use the current parser guess as a hint, not a requirement.
- Use recent conversation context when the current request is short, truncated, or vague.
- Only return parameters that are strongly supported by the request or recent context.
- If the user already names a concrete port, prefer intent "port_monitor" directly instead of asking a follow-up.
- Treat speech-recognition spacing like "端口80 0 0" as the concrete port 8000 when surrounding words clearly indicate a port check.
- If the request is still ambiguous, set needs_clarification to true and ask one concise question.
- Do not invent actions outside the allowed intents.

Respond with valid JSON only:
{
  "intent": "port_monitor",
  "parameters": {"port": 8000},
  "confidence": 0.78,
  "needs_clarification": false,
  "clarifying_question": "",
  "reasoning": "Short sysops request with a port-like number and recent port context."
}
"""

CLARIFICATION_SYSTEM_PROMPT = """You resolve follow-up replies during an ongoing clarification for a Linux operations assistant.

Allowed intents:
- disk_monitor
- file_search
- process_monitor
- port_monitor
- user_create
- user_delete
- user_list
- environment_detect
- multi_step
- unknown

You are given:
- the latest user reply
- the clarification question asked last turn
- the candidate intent and parameters from the previous turn
- recent conversation context

Return valid JSON only:
{
  "action": "resolve",
  "intent": "port_monitor",
  "parameters": {"port": 8000},
  "confidence": 0.93,
  "needs_clarification": false,
  "clarifying_question": "",
  "reasoning": "The user confirmed the proposed 8000 port check."
}

Rules:
- If the user confirms, resolve to the candidate intent and parameters unless the reply clearly changes them.
- If the user names a category such as port/process/disk/system, map to that intent and keep compatible parameters from the candidate when possible.
- If the pending clarification includes numbered/listed options, replies such as "first", "second", "1", "2",
  "第一个", "第二个", "第一项", or "第二项" should resolve to the matching option.
- If the user rejects or changes direction, update the intent accordingly or ask one concise follow-up question.
- If the reply is still too vague, set action to "clarify" and ask one concise question.
- Do not invent actions outside the allowed intents.
"""


class AmbiguityResolutionResult(BaseModel):
    """Result of ambiguity resolution."""

    intent: IntentType = Field(default=IntentType.UNKNOWN)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_clarification: bool = Field(default=False)
    clarifying_question: Optional[str] = Field(default=None)
    reasoning: str = Field(default="")
    resolution_source: str = Field(default="ambiguity_resolver")
    candidate_intent: Optional[IntentType] = Field(default=None)
    candidate_parameters: Dict[str, Any] = Field(default_factory=dict)


class ClarificationResolutionResult(BaseModel):
    """Result of resolving a clarification follow-up."""

    action: str = Field(default="clarify")
    intent: IntentType = Field(default=IntentType.UNKNOWN)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_clarification: bool = Field(default=False)
    clarifying_question: Optional[str] = Field(default=None)
    reasoning: str = Field(default="")
    resolution_source: str = Field(default="clarification_resolver")


def _parse_json_output(output: str) -> Dict[str, Any]:
    """Parse JSON from LLM output, handling markdown code fences."""
    if "```json" in output:
        output = output.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in output:
        output = output.split("```", 1)[1].split("```", 1)[0].strip()

    try:
        return json.loads(output)
    except json.JSONDecodeError:
        start = output.find("{")
        end = output.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(output[start:end])
        raise


def _openai_client_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {"api_key": settings.llm.api_key}
    if settings.llm.api_base:
        kwargs["base_url"] = settings.llm.api_base
    return kwargs


def _create_openai_client() -> OpenAI:
    """Create a sync OpenAI-compatible client for the configured model provider."""
    if not OPENAI_SDK_AVAILABLE:
        raise RuntimeError("openai SDK is not installed")
    if not settings.llm.api_key:
        raise RuntimeError("No LLM API key configured")
    return OpenAI(**_openai_client_kwargs())


def _create_async_openai_client() -> AsyncOpenAI:
    """Create an async OpenAI-compatible client for the configured model provider."""
    if not OPENAI_SDK_AVAILABLE:
        raise RuntimeError("openai SDK is not installed")
    if not settings.llm.api_key:
        raise RuntimeError("No LLM API key configured")
    return AsyncOpenAI(**_openai_client_kwargs())


def _content_to_text(content: Any) -> str:
    """Normalize SDK message content into plain text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text") or item.get("content") or ""
                if text:
                    parts.append(str(text))
            else:
                text = getattr(item, "text", None) or getattr(item, "content", None)
                if text:
                    parts.append(str(text))
        return "\n".join(parts)
    return str(content)


def _run_model_json(
    system_prompt: str,
    user_prompt: str,
) -> Dict[str, Any]:
    """Call the configured OpenAI-compatible chat model and parse JSON output."""
    client = _create_openai_client()
    completion = client.chat.completions.create(
        model=settings.llm.model,
        temperature=0.0,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        timeout=settings.llm.timeout,
    )
    message = completion.choices[0].message if completion.choices else None
    return _parse_json_output(_content_to_text(message.content if message else ""))


async def _arun_model_json(
    system_prompt: str,
    user_prompt: str,
) -> Dict[str, Any]:
    """Async version of _run_model_json."""
    client = _create_async_openai_client()
    completion = await client.chat.completions.create(
        model=settings.llm.model,
        temperature=0.0,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        timeout=settings.llm.timeout,
    )
    message = completion.choices[0].message if completion.choices else None
    return _parse_json_output(_content_to_text(message.content if message else ""))


def _create_llm(
    model: Optional[str] = None,
    temperature: float = 0.0,
    timeout: Optional[int] = None,
) -> ChatOpenAI:
    """Create an LLM instance for ambiguity resolution."""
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

    if settings.llm.api_key:
        kwargs["api_key"] = settings.llm.api_key
    if settings.llm.api_base:
        kwargs["base_url"] = settings.llm.api_base

    return ChatOpenAI(**kwargs)


def _create_disambiguation_chain(llm: ChatOpenAI):
    """Create the structured ambiguity-resolution chain."""
    if not LLM_LIBS_AVAILABLE:
        raise RuntimeError("LLM dependencies are not installed")

    parser = StrOutputParser()
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", AMBIGUITY_SYSTEM_PROMPT),
            (
                "user",
                "Current request: {user_input}\n"
                "Current parser guess: {current_intent}\n"
                "Current parameters: {current_parameters}\n"
                "Current confidence: {current_confidence}\n"
                "Recent context:\n{context}\n"
                "Resolve the ambiguity.",
            ),
        ]
    )
    return prompt | llm | parser


def _message_role(message: BaseMessage) -> str:
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    return "message"


def _build_context(messages: Optional[List[BaseMessage]], current_user_input: str) -> str:
    """Render the most recent messages as compact context."""
    if not messages:
        return "(none)"

    rendered: List[str] = []
    current_trimmed = (current_user_input or "").strip()

    for message in messages[-6:]:
        content = getattr(message, "content", "")
        if not content:
            continue
        if _message_role(message) == "user" and content.strip() == current_trimmed:
            continue
        rendered.append(f"{_message_role(message)}: {content}")

    return "\n".join(rendered) if rendered else "(none)"


def _contains_chinese(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def _clarification_question(user_input: str, candidate: Optional[str] = None) -> str:
    """Build a concise clarification question."""
    if _contains_chinese(user_input):
        if candidate:
            return f"\u4f60\u662f\u60f3\u67e5 {candidate} \u5417\uff1f"
        return "\u6211\u9700\u8981\u518d\u786e\u8ba4\u4e00\u4e0b\uff1a\u4f60\u662f\u60f3\u67e5\u7aef\u53e3\u3001\u8fdb\u7a0b\u3001\u78c1\u76d8\uff0c\u8fd8\u662f\u7cfb\u7edf\u73af\u5883\uff1f"
    if candidate:
        return f"Do you want me to check {candidate}?"
    return "Do you want me to check a port, process, disk resource, or system environment?"


def _fallback_resolve_ambiguity(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Dict[str, Any],
    current_confidence: float,
) -> AmbiguityResolutionResult:
    """Fallback resolution when an LLM is unavailable or fails."""
    text = normalize_port_mention((user_input or "").strip())
    lowered = text.lower()
    context = _build_context(messages, user_input)
    context_lower = context.lower()
    port_number = extract_port_reference(text)

    if port_number is not None:
        if has_explicit_port_context(text):
            return AmbiguityResolutionResult(
                intent=IntentType.PORT_MONITOR,
                parameters={"port": port_number},
                confidence=max(current_confidence, 0.86),
                needs_clarification=False,
                clarifying_question=None,
                reasoning="Concrete port wording is specific enough to run directly.",
                resolution_source="ambiguity_resolver_fallback",
                candidate_intent=IntentType.PORT_MONITOR,
                candidate_parameters={"port": port_number},
            )

        strong_port_context = any(token in lowered for token in ["port", "\u7aef", "\u53f7"])
        strong_port_context = strong_port_context or any(
            token in context_lower for token in ["port", "\u7aef\u53e3", "\u68c0\u67e5 8000", "\u68c0\u67e5\u7aef\u53e3"]
        )

        if strong_port_context:
            return AmbiguityResolutionResult(
                intent=IntentType.PORT_MONITOR,
                parameters={"port": port_number},
                confidence=0.76,
                needs_clarification=False,
                clarifying_question=None,
                reasoning="Port-like number paired with recent or local port context.",
                resolution_source="ambiguity_resolver_fallback",
                candidate_intent=IntentType.PORT_MONITOR,
                candidate_parameters={"port": port_number},
            )

        if any(token in lowered for token in ["check", "show", "\u68c0", "\u67e5", "\u770b"]):
            return AmbiguityResolutionResult(
                intent=IntentType.UNKNOWN,
                parameters={},
                confidence=max(current_confidence, 0.45),
                needs_clarification=True,
                clarifying_question=_clarification_question(user_input, f"{port_number} \u7aef\u53e3"),
                reasoning="The request contains a number but not enough object detail.",
                resolution_source="ambiguity_resolver_fallback",
                candidate_intent=IntentType.PORT_MONITOR,
                candidate_parameters={"port": port_number},
            )

    if current_intent != IntentType.UNKNOWN and current_confidence >= 0.75:
        return AmbiguityResolutionResult(
            intent=current_intent,
            parameters=current_parameters,
            confidence=current_confidence,
            needs_clarification=False,
            clarifying_question=None,
            reasoning="Current parser result is already confident enough.",
            resolution_source="intent_parser",
            candidate_intent=current_intent,
            candidate_parameters=current_parameters,
        )

    if current_intent == IntentType.UNKNOWN:
        return AmbiguityResolutionResult(
            intent=IntentType.UNKNOWN,
            parameters={},
            confidence=max(current_confidence, 0.35),
            needs_clarification=True,
            clarifying_question=_clarification_question(user_input),
            reasoning="Fallback resolver could not safely infer a single intent.",
            resolution_source="ambiguity_resolver_fallback",
        )

    return AmbiguityResolutionResult(
        intent=current_intent,
        parameters=current_parameters,
        confidence=current_confidence,
        needs_clarification=False,
        clarifying_question=None,
        reasoning="Fallback resolver kept the parser result.",
        resolution_source="ambiguity_resolver_fallback",
        candidate_intent=current_intent,
        candidate_parameters=current_parameters,
    )


def _should_attempt_llm(llm: Optional[Any]) -> bool:
    if llm is not None:
        return True
    if not OPENAI_SDK_AVAILABLE:
        return False
    return bool(settings.llm.api_key)


def _build_ambiguity_user_prompt(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Dict[str, Any],
    current_confidence: float,
) -> str:
    normalized_input = normalize_port_mention(user_input)
    return (
        f"Current request: {user_input}\n"
        f"Normalized request hint: {normalized_input}\n"
        f"Current parser guess: {current_intent.value}\n"
        f"Current parameters: {json.dumps(current_parameters, ensure_ascii=False)}\n"
        f"Current confidence: {current_confidence}\n"
        f"Recent context:\n{_build_context(messages, user_input)}\n"
        "Resolve the ambiguity."
    )


def resolve_ambiguity(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Dict[str, Any],
    current_confidence: float,
    llm: Optional[Any] = None,
) -> AmbiguityResolutionResult:
    """Resolve short or ambiguous user requests into a structured decision."""
    if not _should_attempt_llm(llm):
        return _fallback_resolve_ambiguity(
            user_input,
            messages,
            current_intent,
            current_parameters,
            current_confidence,
        )

    try:
        if llm is not None and hasattr(llm, "invoke"):
            raw_output = llm.invoke(
                _build_ambiguity_user_prompt(
                    user_input,
                    messages,
                    current_intent,
                    current_parameters,
                    current_confidence,
                )
            )
            payload = _parse_json_output(str(raw_output))
        else:
            payload = _run_model_json(
                AMBIGUITY_SYSTEM_PROMPT,
                _build_ambiguity_user_prompt(
                    user_input,
                    messages,
                    current_intent,
                    current_parameters,
                    current_confidence,
                ),
            )
        intent_value = payload.get("intent", IntentType.UNKNOWN.value)
        try:
            intent = IntentType(intent_value)
        except ValueError:
            intent = IntentType.UNKNOWN

        return AmbiguityResolutionResult(
            intent=intent,
            parameters=payload.get("parameters", {}) or {},
            confidence=float(payload.get("confidence", current_confidence or 0.0)),
            needs_clarification=bool(payload.get("needs_clarification", False)),
            clarifying_question=payload.get("clarifying_question") or None,
            reasoning=payload.get("reasoning", ""),
            resolution_source="ambiguity_resolver_llm",
            candidate_intent=IntentType(payload["candidate_intent"]) if payload.get("candidate_intent") in set(item.value for item in IntentType) else None,
            candidate_parameters=payload.get("candidate_parameters", {}) or {},
        )
    except Exception as exc:
        logger.warning("Ambiguity resolver LLM failed, using fallback: %s", exc)
        return _fallback_resolve_ambiguity(
            user_input,
            messages,
            current_intent,
            current_parameters,
            current_confidence,
        )


async def resolve_ambiguity_async(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Dict[str, Any],
    current_confidence: float,
    llm: Optional[Any] = None,
) -> AmbiguityResolutionResult:
    """Async version of ambiguity resolution."""
    if not _should_attempt_llm(llm):
        return _fallback_resolve_ambiguity(
            user_input,
            messages,
            current_intent,
            current_parameters,
            current_confidence,
        )

    try:
        if llm is not None and hasattr(llm, "ainvoke"):
            raw_output = await llm.ainvoke(
                _build_ambiguity_user_prompt(
                    user_input,
                    messages,
                    current_intent,
                    current_parameters,
                    current_confidence,
                )
            )
            payload = _parse_json_output(str(raw_output))
        else:
            payload = await _arun_model_json(
                AMBIGUITY_SYSTEM_PROMPT,
                _build_ambiguity_user_prompt(
                    user_input,
                    messages,
                    current_intent,
                    current_parameters,
                    current_confidence,
                ),
            )
        intent_value = payload.get("intent", IntentType.UNKNOWN.value)
        try:
            intent = IntentType(intent_value)
        except ValueError:
            intent = IntentType.UNKNOWN

        return AmbiguityResolutionResult(
            intent=intent,
            parameters=payload.get("parameters", {}) or {},
            confidence=float(payload.get("confidence", current_confidence or 0.0)),
            needs_clarification=bool(payload.get("needs_clarification", False)),
            clarifying_question=payload.get("clarifying_question") or None,
            reasoning=payload.get("reasoning", ""),
            resolution_source="ambiguity_resolver_llm",
            candidate_intent=IntentType(payload["candidate_intent"]) if payload.get("candidate_intent") in set(item.value for item in IntentType) else None,
            candidate_parameters=payload.get("candidate_parameters", {}) or {},
        )
    except Exception as exc:
        logger.warning("Ambiguity resolver LLM failed, using fallback: %s", exc)
        return _fallback_resolve_ambiguity(
            user_input,
            messages,
            current_intent,
            current_parameters,
            current_confidence,
        )


def _fallback_resolve_clarification(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    pending_clarification: Dict[str, Any],
) -> ClarificationResolutionResult:
    """Fallback clarification resolver when model calls are unavailable."""
    text = (user_input or "").strip().lower()
    candidate_intent = pending_clarification.get("candidate_intent") or IntentType.UNKNOWN.value
    candidate_parameters = pending_clarification.get("candidate_parameters", {}) or {}
    options = pending_clarification.get("options", []) or []

    ordinal_selection = None
    if text in {"1", "1.", "first", "the first one", "\u7b2c\u4e00\u4e2a", "\u7b2c\u4e00\u9879", "\u7b2c1\u4e2a", "\u7b2c1\u9879"}:
        ordinal_selection = 0
    elif text in {"2", "2.", "second", "the second one", "\u7b2c\u4e8c\u4e2a", "\u7b2c\u4e8c\u9879", "\u7b2c2\u4e2a", "\u7b2c2\u9879"}:
        ordinal_selection = 1

    if ordinal_selection is not None and 0 <= ordinal_selection < len(options):
        chosen = options[ordinal_selection]
        chosen_intent = chosen.get("intent", candidate_intent)
        chosen_parameters = chosen.get("parameters", candidate_parameters) or {}
        return ClarificationResolutionResult(
            action="resolve",
            intent=IntentType(chosen_intent),
            parameters=chosen_parameters,
            confidence=0.91,
            needs_clarification=False,
            reasoning="The user selected one of the numbered clarification options.",
            resolution_source="clarification_resolver_fallback",
        )

    if text in {"yes", "y", "ok", "okay", "\u662f", "\u662f\u7684", "\u5bf9", "\u5bf9\u7684", "\u6069", "\u884c"}:
        return ClarificationResolutionResult(
            action="resolve",
            intent=IntentType(candidate_intent),
            parameters=candidate_parameters,
            confidence=0.9,
            needs_clarification=False,
            reasoning="The user explicitly confirmed the candidate action.",
            resolution_source="clarification_resolver_fallback",
        )

    if any(token in text for token in ["\u7aef\u53e3", "port"]):
        parameters = dict(candidate_parameters)
        return ClarificationResolutionResult(
            action="resolve",
            intent=IntentType.PORT_MONITOR,
            parameters=parameters,
            confidence=0.86,
            needs_clarification=False,
            reasoning="The user selected the port category during clarification.",
            resolution_source="clarification_resolver_fallback",
        )

    return ClarificationResolutionResult(
        action="clarify",
        intent=IntentType.UNKNOWN,
        parameters={},
        confidence=0.4,
        needs_clarification=True,
        clarifying_question=_clarification_question(user_input),
        reasoning="Fallback clarification resolver still needs more detail.",
        resolution_source="clarification_resolver_fallback",
    )


def _build_clarification_user_prompt(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    pending_clarification: Dict[str, Any],
) -> str:
    return (
        f"Latest user reply: {user_input}\n"
        f"Previous clarification question: {pending_clarification.get('question', '')}\n"
        f"Candidate intent: {pending_clarification.get('candidate_intent', 'unknown')}\n"
        f"Candidate parameters: {json.dumps(pending_clarification.get('candidate_parameters', {}), ensure_ascii=False)}\n"
        f"Clarification options: {json.dumps(pending_clarification.get('options', []), ensure_ascii=False)}\n"
        f"Recent context:\n{_build_context(messages, user_input)}\n"
        "Resolve this clarification reply."
    )


def resolve_clarification(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    pending_clarification: Dict[str, Any],
    llm: Optional[Any] = None,
) -> ClarificationResolutionResult:
    """Resolve a reply to a previously asked clarification question."""
    if not _should_attempt_llm(llm):
        return _fallback_resolve_clarification(user_input, messages, pending_clarification)

    try:
        if llm is not None and hasattr(llm, "invoke"):
            raw_output = llm.invoke(
                _build_clarification_user_prompt(user_input, messages, pending_clarification)
            )
            payload = _parse_json_output(str(raw_output))
        else:
            payload = _run_model_json(
                CLARIFICATION_SYSTEM_PROMPT,
                _build_clarification_user_prompt(user_input, messages, pending_clarification),
            )

        intent_value = payload.get("intent", IntentType.UNKNOWN.value)
        try:
            intent = IntentType(intent_value)
        except ValueError:
            intent = IntentType.UNKNOWN

        return ClarificationResolutionResult(
            action=payload.get("action", "clarify"),
            intent=intent,
            parameters=payload.get("parameters", {}) or {},
            confidence=float(payload.get("confidence", 0.0)),
            needs_clarification=bool(payload.get("needs_clarification", False)),
            clarifying_question=payload.get("clarifying_question") or None,
            reasoning=payload.get("reasoning", ""),
            resolution_source="clarification_resolver_llm",
        )
    except Exception as exc:
        logger.warning("Clarification resolver LLM failed, using fallback: %s", exc)
        return _fallback_resolve_clarification(user_input, messages, pending_clarification)


async def resolve_clarification_async(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    pending_clarification: Dict[str, Any],
    llm: Optional[Any] = None,
) -> ClarificationResolutionResult:
    """Async version of resolve_clarification."""
    if not _should_attempt_llm(llm):
        return _fallback_resolve_clarification(user_input, messages, pending_clarification)

    try:
        if llm is not None and hasattr(llm, "ainvoke"):
            raw_output = await llm.ainvoke(
                _build_clarification_user_prompt(user_input, messages, pending_clarification)
            )
            payload = _parse_json_output(str(raw_output))
        else:
            payload = await _arun_model_json(
                CLARIFICATION_SYSTEM_PROMPT,
                _build_clarification_user_prompt(user_input, messages, pending_clarification),
            )

        intent_value = payload.get("intent", IntentType.UNKNOWN.value)
        try:
            intent = IntentType(intent_value)
        except ValueError:
            intent = IntentType.UNKNOWN

        return ClarificationResolutionResult(
            action=payload.get("action", "clarify"),
            intent=intent,
            parameters=payload.get("parameters", {}) or {},
            confidence=float(payload.get("confidence", 0.0)),
            needs_clarification=bool(payload.get("needs_clarification", False)),
            clarifying_question=payload.get("clarifying_question") or None,
            reasoning=payload.get("reasoning", ""),
            resolution_source="clarification_resolver_llm",
        )
    except Exception as exc:
        logger.warning("Clarification resolver LLM failed, using fallback: %s", exc)
        return _fallback_resolve_clarification(user_input, messages, pending_clarification)
