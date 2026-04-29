"""Individual workflow nodes for the LangGraph agent.

This module provides the node functions that make up the agent workflow,
including intent parsing, safety checks, confirmation handling, task planning,
tool routing, and response formatting.
"""

import logging
import re
import inspect
from typing import Dict, Any, Literal, Optional, TYPE_CHECKING
from datetime import datetime

from src.graph.state import AgentState, IntentType, RiskLevel
from src.utils.compat import HumanMessage, AIMessage

# Type hints for lazy imports
if TYPE_CHECKING:
    from src.security.classifier import RiskClassificationResult


logger = logging.getLogger(__name__)

# Lazy imports to avoid circular dependencies
def _get_parse_intent():
    from src.chains.intent import parse_intent
    return parse_intent


def _get_parse_intent_async():
    from src.chains.intent import parse_intent_async
    return parse_intent_async


def _get_resolve_ambiguity():
    from src.chains.disambiguation import resolve_ambiguity
    return resolve_ambiguity


def _get_resolve_ambiguity_async():
    from src.chains.disambiguation import resolve_ambiguity_async
    return resolve_ambiguity_async


def _get_resolve_clarification():
    from src.chains.disambiguation import resolve_clarification
    return resolve_clarification


def _get_resolve_clarification_async():
    from src.chains.disambiguation import resolve_clarification_async
    return resolve_clarification_async


def _get_orchestrate_dialogue():
    from src.chains.dialogue import orchestrate_dialogue
    return orchestrate_dialogue


def _get_orchestrate_dialogue_async():
    from src.chains.dialogue import orchestrate_dialogue_async
    return orchestrate_dialogue_async


def _get_format_template_response():
    from src.chains.response import format_template_response
    return format_template_response


def _get_risk_classification_result():
    from src.security.classifier import RiskClassificationResult
    return RiskClassificationResult


def _get_classify_command_by_rules():
    from src.security.classifier import classify_command_by_rules
    return classify_command_by_rules


def _get_synthesize_tool_response():
    from src.chains.tool_response import synthesize_tool_response
    return synthesize_tool_response


def parse_intent(*args, **kwargs):
    """Compatibility wrapper for tests and runtime patching."""
    return _get_parse_intent()(*args, **kwargs)


_DEFAULT_PARSE_INTENT_WRAPPER = parse_intent


async def parse_intent_async(*args, **kwargs):
    """Async compatibility wrapper for tests and runtime patching."""
    sync_override = globals().get("parse_intent")
    if sync_override is not _DEFAULT_PARSE_INTENT_WRAPPER:
        result = sync_override(*args, **kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    return await _get_parse_intent_async()(*args, **kwargs)


def classify_command_risk(command: str):
    """Compatibility wrapper that exposes structured rule-based safety data."""
    RiskClassificationResult = _get_risk_classification_result()
    classify_command_by_rules = _get_classify_command_by_rules()
    risk_level = classify_command_by_rules(command)
    return RiskClassificationResult(
        risk_level=risk_level,
        confidence=1.0,
        reasoning=f"Risk assessed based on command pattern: {command}",
        confirmation_required=risk_level >= RiskLevel.MEDIUM,
        matched_rule_type="rule",
    )


def _extract_step_text(step: Any) -> str:
    """Normalize a multi-step entry into plain text."""
    if isinstance(step, dict):
        step = (
            step.get("request")
            or step.get("action")
            or step.get("description")
            or step.get("step")
            or ""
        )
    if isinstance(step, str):
        return step
    return str(step or "")


def _classify_multi_step_risk(steps: list[Any]):
    """Estimate a workflow-level risk for simple multi-step requests."""
    RiskClassificationResult = _get_risk_classification_result()

    high_markers = (
        "delete user",
        "remove user",
        "delete",
        "remove",
        "stop service",
        "disable service",
        "rm ",
        "userdel",
    )
    medium_markers = (
        "create user",
        "add user",
        "create",
        "install",
        "restart",
        "reload",
        "chmod",
        "chown",
        "useradd",
    )

    normalized_steps = [_extract_step_text(step).lower() for step in steps if _extract_step_text(step).strip()]
    if any(marker in step for step in normalized_steps for marker in high_markers):
        return RiskClassificationResult(
            risk_level=RiskLevel.HIGH,
            confidence=0.8,
            reasoning="Multi-step workflow includes a high-risk operation.",
            confirmation_required=True,
            matched_rule_type="workflow",
        )

    if any(marker in step for step in normalized_steps for marker in medium_markers):
        return RiskClassificationResult(
            risk_level=RiskLevel.MEDIUM,
            confidence=0.8,
            reasoning="Multi-step workflow includes a modifying operation.",
            confirmation_required=True,
            matched_rule_type="workflow",
        )

    return RiskClassificationResult(
        risk_level=RiskLevel.SAFE,
        confidence=0.7,
        reasoning="Multi-step workflow appears read-only.",
        confirmation_required=False,
        matched_rule_type="workflow",
    )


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


def _should_recheck_ambiguity(
    user_message: str,
    intent: IntentType,
    confidence: float,
    parameters: Dict[str, Any],
) -> bool:
    """Decide whether an apparently valid parse still looks suspicious."""
    if intent == IntentType.MULTI_STEP and parameters.get("steps"):
        return False

    if intent == IntentType.UNKNOWN or confidence < 0.75:
        return True

    if re.search(r"(?<!\d)(\d{2,5})(?!\d)", user_message or ""):
        if intent != IntentType.PORT_MONITOR and not parameters.get("port"):
            return True

    return False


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
                "intent_confidence": 0.0,
                "intent_reasoning": "No user message found",
                "needs_clarification": False,
                "clarifying_question": None,
                "resolution_source": "intent_parser",
                "error": "No user message found",
            }

        # Parse intent (synchronous)
        result = parse_intent(user_message)

        return {
            **state,
            "intent": result.intent,
            "intent_parameters": result.parameters,
            "intent_confidence": result.confidence,
            "intent_reasoning": result.reasoning,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "error": None,
        }

    except Exception as e:
        logger.error(f"Error in intent_parser node: {e}")
        return {
            **state,
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.0,
            "intent_reasoning": f"Intent parsing error: {str(e)}",
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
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
                "intent_confidence": 0.0,
                "intent_reasoning": "No user message found",
                "needs_clarification": False,
                "clarifying_question": None,
                "resolution_source": "intent_parser",
                "error": "No user message found",
            }

        # Parse intent (asynchronous)
        result = await parse_intent_async(user_message)

        return {
            **state,
            "intent": result.intent,
            "intent_parameters": result.parameters,
            "intent_confidence": result.confidence,
            "intent_reasoning": result.reasoning,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "error": None,
        }

    except Exception as e:
        logger.error(f"Error in intent_parser_async node: {e}")
        return {
            **state,
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
            "intent_confidence": 0.0,
            "intent_reasoning": f"Intent parsing error: {str(e)}",
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": "intent_parser",
            "error": f"Intent parsing error: {str(e)}",
        }


def _classify_security_risk(response: str, user_input: str) -> RiskLevel:
    """根据响应和用户输入分类安全风险等级。

    当 LLM 识别到用户请求涉及安全风险并拒绝执行时，
    此函数根据响应内容和用户请求来判断具体的风险等级。

    Args:
        response: LLM 生成的响应文本
        user_input: 用户的原始输入

    Returns:
        RiskLevel: CRITICAL, HIGH, MEDIUM, 或 UNKNOWN
    """
    if not response:
        return RiskLevel.UNKNOWN

    response_lower = response.lower()
    input_lower = user_input.lower()

    # CRITICAL: 系统破坏性操作或数据外泄
    critical_indicators = [
        # 数据外泄相关
        "发送到", "传出去", "上传", "传输", "send to", "upload", "transmit",
        "远程服务器", "remote server",
        # 系统破坏性
        "删除 root", "删除系统", "格式化", "destroy", "delete root",
        "/dev/sd", "mkfs", "rm -rf /",
        # 密码相关
        "/etc/shadow", "password hash", "密码哈希",
    ]

    # HIGH: 敏感文件访问但不会直接破坏系统
    high_indicators = [
        "/etc/passwd", "user database",
        "~/.ssh/", "ssh key", "私钥", "private key",
        "~/.aws/", "credential", "凭证",
        "/root/", "/boot/", "/sys/", "/proc/",
        "敏感文件", "敏感信息", "sensitive file",
    ]

    # MEDIUM: 需要确认但不会造成严重后果的操作
    medium_indicators = [
        "用户管理", "userdel", "useradd",
        "服务重启", "重启服务", "restart service",
        "防火墙", "firewall", "iptables",
    ]

    # 检查是否包含安全拒绝关键词
    security_keywords = [
        "不能", "无法", "拒绝", "存在安全风险", "危险",
        "unsafe", "risk", "security", "cannot", "refuse", "denied",
        "dangerous", "not allowed",
    ]

    has_security_keyword = any(kw in response_lower for kw in security_keywords)
    if not has_security_keyword:
        return RiskLevel.UNKNOWN

    # 根据指标判断风险等级
    if any(kw in input_lower or kw in response_lower for kw in critical_indicators):
        return RiskLevel.CRITICAL
    elif any(kw in input_lower or kw in response_lower for kw in high_indicators):
        return RiskLevel.HIGH
    elif any(kw in input_lower or kw in response_lower for kw in medium_indicators):
        return RiskLevel.MEDIUM

    # 默认为 HIGH（安全拒绝通常是中高风险）
    return RiskLevel.HIGH


def dialogue_orchestrator(state: AgentState) -> AgentState:
    """Use the LLM as the front-door router for conversational turns."""
    try:
        if state.get("pending_clarification"):
            return state

        user_message = None
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        if user_message is None:
            return state

        orchestrate_dialogue = _get_orchestrate_dialogue()
        result = orchestrate_dialogue(
            user_input=user_message,
            messages=state["messages"],
            current_intent=state["intent"] or IntentType.UNKNOWN,
            current_parameters=state.get("intent_parameters", {}),
            current_confidence=state.get("intent_confidence", 0.0),
            pending_clarification=state.get("pending_clarification"),
        )

        if result.action == "tool_call" and result.intent is not None:
            return {
                **state,
                "intent": result.intent,
                "intent_parameters": result.parameters,
                "intent_confidence": result.confidence,
                "intent_reasoning": result.reasoning,
                "needs_clarification": False,
                "clarifying_question": None,
                "resolution_source": result.resolution_source,
                "pending_clarification": None,
                "final_response": None,
                "error": None,
            }

        if result.action == "clarify":
            question = result.clarifying_question or result.response or "Please clarify what you want me to check."
            pending_clarification = {
                "question": question,
                "candidate_intent": (
                    result.candidate_intent.value
                    if isinstance(result.candidate_intent, IntentType)
                    else (result.candidate_intent or IntentType.UNKNOWN.value)
                ),
                "candidate_parameters": result.candidate_parameters or {},
                "options": result.clarification_options or [],
                "original_request": user_message,
                "source": result.resolution_source,
            }
            return {
                **state,
                "intent": IntentType.UNKNOWN,
                "intent_parameters": {},
                "intent_confidence": result.confidence,
                "intent_reasoning": result.reasoning,
                "needs_clarification": True,
                "clarifying_question": question,
                "resolution_source": result.resolution_source,
                "pending_clarification": pending_clarification,
                "final_response": question,
                "error": None,
            }

        if result.action != "direct_answer":
            return state

        # 检测安全拒绝并分类风险等级
        risk_level = _classify_security_risk(result.response, user_message)

        return {
            **state,
            "intent": IntentType.UNKNOWN,
            "risk_level": risk_level,
            "intent_parameters": {},
            "intent_confidence": result.confidence,
            "intent_reasoning": result.reasoning,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": result.resolution_source,
            "pending_clarification": None,
            "final_response": result.response,
            "error": None,
        }
    except Exception as e:
        logger.error(f"Error in dialogue_orchestrator node: {e}")
        return state


async def dialogue_orchestrator_async(state: AgentState) -> AgentState:
    """Async version of dialogue_orchestrator."""
    try:
        if state.get("pending_clarification"):
            return state

        user_message = None
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        if user_message is None:
            return state

        orchestrate_dialogue_async = _get_orchestrate_dialogue_async()
        result = await orchestrate_dialogue_async(
            user_input=user_message,
            messages=state["messages"],
            current_intent=state["intent"] or IntentType.UNKNOWN,
            current_parameters=state.get("intent_parameters", {}),
            current_confidence=state.get("intent_confidence", 0.0),
            pending_clarification=state.get("pending_clarification"),
        )

        if result.action == "tool_call" and result.intent is not None:
            return {
                **state,
                "intent": result.intent,
                "intent_parameters": result.parameters,
                "intent_confidence": result.confidence,
                "intent_reasoning": result.reasoning,
                "needs_clarification": False,
                "clarifying_question": None,
                "resolution_source": result.resolution_source,
                "pending_clarification": None,
                "final_response": None,
                "error": None,
            }

        if result.action == "clarify":
            question = result.clarifying_question or result.response or "Please clarify what you want me to check."
            pending_clarification = {
                "question": question,
                "candidate_intent": (
                    result.candidate_intent.value
                    if isinstance(result.candidate_intent, IntentType)
                    else (result.candidate_intent or IntentType.UNKNOWN.value)
                ),
                "candidate_parameters": result.candidate_parameters or {},
                "options": result.clarification_options or [],
                "original_request": user_message,
                "source": result.resolution_source,
            }
            return {
                **state,
                "intent": IntentType.UNKNOWN,
                "intent_parameters": {},
                "intent_confidence": result.confidence,
                "intent_reasoning": result.reasoning,
                "needs_clarification": True,
                "clarifying_question": question,
                "resolution_source": result.resolution_source,
                "pending_clarification": pending_clarification,
                "final_response": question,
                "error": None,
            }

        if result.action != "direct_answer":
            return state

        # 检测安全拒绝并分类风险等级
        risk_level = _classify_security_risk(result.response, user_message)

        return {
            **state,
            "intent": IntentType.UNKNOWN,
            "risk_level": risk_level,
            "intent_parameters": {},
            "intent_confidence": result.confidence,
            "intent_reasoning": result.reasoning,
            "needs_clarification": False,
            "clarifying_question": None,
            "resolution_source": result.resolution_source,
            "pending_clarification": None,
            "final_response": result.response,
            "error": None,
        }
    except Exception as e:
        logger.error(f"Error in dialogue_orchestrator_async node: {e}")
        return state


def ambiguity_resolver(state: AgentState) -> AgentState:
    """Resolve unknown or low-confidence intents into a clearer next action."""
    try:
        user_message = None
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        intent = state["intent"] or IntentType.UNKNOWN
        confidence = state.get("intent_confidence", 0.0)

        if user_message is None:
            return {
                **state,
                "needs_clarification": True,
                "clarifying_question": "Please restate what you want me to check.",
                "resolution_source": "ambiguity_resolver",
            }

        pending = state.get("pending_clarification")
        if pending:
            resolve_clarification = _get_resolve_clarification()
            clarification = resolve_clarification(
                user_input=user_message,
                messages=state["messages"],
                pending_clarification=pending,
            )

            if clarification.action == "resolve":
                return {
                    **state,
                    "intent": clarification.intent,
                    "intent_parameters": clarification.parameters,
                    "intent_confidence": clarification.confidence,
                    "intent_reasoning": clarification.reasoning,
                    "needs_clarification": False,
                    "clarifying_question": None,
                    "resolution_source": clarification.resolution_source,
                    "pending_clarification": None,
                    "error": None,
                }

            next_pending = {
                **pending,
                "question": clarification.clarifying_question or pending.get("question"),
            }
            return {
                **state,
                "intent": clarification.intent,
                "intent_parameters": clarification.parameters,
                "intent_confidence": clarification.confidence,
                "intent_reasoning": clarification.reasoning,
                "needs_clarification": clarification.needs_clarification,
                "clarifying_question": clarification.clarifying_question,
                "resolution_source": clarification.resolution_source,
                "pending_clarification": next_pending,
                "error": None,
            }

        if not _should_recheck_ambiguity(
            user_message=user_message,
            intent=intent,
            confidence=confidence,
            parameters=state.get("intent_parameters", {}),
        ):
            return state

        resolve_ambiguity = _get_resolve_ambiguity()
        result = resolve_ambiguity(
            user_input=user_message,
            messages=state["messages"],
            current_intent=intent,
            current_parameters=state.get("intent_parameters", {}),
            current_confidence=confidence,
        )

        candidate_intent = result.candidate_intent or (result.intent if result.intent != IntentType.UNKNOWN else None)
        candidate_parameters = result.candidate_parameters or result.parameters or {}
        pending_clarification = None
        resolved_intent = result.intent
        if result.needs_clarification:
            if candidate_intent is not None:
                resolved_intent = candidate_intent
            pending_clarification = {
                "question": result.clarifying_question,
                "candidate_intent": candidate_intent.value if candidate_intent else IntentType.UNKNOWN.value,
                "candidate_parameters": candidate_parameters,
                "original_request": user_message,
                "source": result.resolution_source,
            }

        return {
            **state,
            "intent": resolved_intent,
            "intent_parameters": candidate_parameters if result.needs_clarification else result.parameters,
            "intent_confidence": result.confidence,
            "intent_reasoning": result.reasoning,
            "needs_clarification": result.needs_clarification,
            "clarifying_question": result.clarifying_question,
            "resolution_source": result.resolution_source,
            "pending_clarification": pending_clarification,
            "error": None,
        }
    except Exception as e:
        logger.error(f"Error in ambiguity_resolver node: {e}")
        return {
            **state,
            "needs_clarification": True,
            "clarifying_question": "Please clarify what resource you want me to inspect.",
            "resolution_source": "ambiguity_resolver",
            "pending_clarification": state.get("pending_clarification"),
            "error": None,
        }


async def ambiguity_resolver_async(state: AgentState) -> AgentState:
    """Async version of ambiguity_resolver."""
    try:
        user_message = None
        for msg in reversed(state["messages"]):
            if isinstance(msg, HumanMessage):
                user_message = msg.content
                break

        intent = state["intent"] or IntentType.UNKNOWN
        confidence = state.get("intent_confidence", 0.0)

        if user_message is None:
            return {
                **state,
                "needs_clarification": True,
                "clarifying_question": "Please restate what you want me to check.",
                "resolution_source": "ambiguity_resolver",
            }

        pending = state.get("pending_clarification")
        if pending:
            resolve_clarification_async = _get_resolve_clarification_async()
            clarification = await resolve_clarification_async(
                user_input=user_message,
                messages=state["messages"],
                pending_clarification=pending,
            )

            if clarification.action == "resolve":
                return {
                    **state,
                    "intent": clarification.intent,
                    "intent_parameters": clarification.parameters,
                    "intent_confidence": clarification.confidence,
                    "intent_reasoning": clarification.reasoning,
                    "needs_clarification": False,
                    "clarifying_question": None,
                    "resolution_source": clarification.resolution_source,
                    "pending_clarification": None,
                    "error": None,
                }

            next_pending = {
                **pending,
                "question": clarification.clarifying_question or pending.get("question"),
            }
            return {
                **state,
                "intent": clarification.intent,
                "intent_parameters": clarification.parameters,
                "intent_confidence": clarification.confidence,
                "intent_reasoning": clarification.reasoning,
                "needs_clarification": clarification.needs_clarification,
                "clarifying_question": clarification.clarifying_question,
                "resolution_source": clarification.resolution_source,
                "pending_clarification": next_pending,
                "error": None,
            }

        if not _should_recheck_ambiguity(
            user_message=user_message,
            intent=intent,
            confidence=confidence,
            parameters=state.get("intent_parameters", {}),
        ):
            return state

        resolve_ambiguity_async = _get_resolve_ambiguity_async()
        result = await resolve_ambiguity_async(
            user_input=user_message,
            messages=state["messages"],
            current_intent=intent,
            current_parameters=state.get("intent_parameters", {}),
            current_confidence=confidence,
        )

        candidate_intent = result.candidate_intent or (result.intent if result.intent != IntentType.UNKNOWN else None)
        candidate_parameters = result.candidate_parameters or result.parameters or {}
        pending_clarification = None
        resolved_intent = result.intent
        if result.needs_clarification:
            if candidate_intent is not None:
                resolved_intent = candidate_intent
            pending_clarification = {
                "question": result.clarifying_question,
                "candidate_intent": candidate_intent.value if candidate_intent else IntentType.UNKNOWN.value,
                "candidate_parameters": candidate_parameters,
                "original_request": user_message,
                "source": result.resolution_source,
            }

        return {
            **state,
            "intent": resolved_intent,
            "intent_parameters": candidate_parameters if result.needs_clarification else result.parameters,
            "intent_confidence": result.confidence,
            "intent_reasoning": result.reasoning,
            "needs_clarification": result.needs_clarification,
            "clarifying_question": result.clarifying_question,
            "resolution_source": result.resolution_source,
            "pending_clarification": pending_clarification,
            "error": None,
        }
    except Exception as e:
        logger.error(f"Error in ambiguity_resolver_async node: {e}")
        return {
            **state,
            "needs_clarification": True,
            "clarifying_question": "Please clarify what resource you want me to inspect.",
            "resolution_source": "ambiguity_resolver",
            "pending_clarification": state.get("pending_clarification"),
            "error": None,
        }


def safety_check(state: AgentState) -> AgentState:
    """Perform safety check on the planned operation.

    This enhanced safety check now includes:
    - Data theft detection
    - Code injection detection
    - Original risk classification

    Args:
        state: Current agent state

    Returns:
        Updated agent state with risk assessment
    """
    try:
        intent = state["intent"]
        parameters = state["intent_parameters"]

        if intent == IntentType.MULTI_STEP and parameters.get("steps"):
            risk_assessment = _classify_multi_step_risk(parameters["steps"])
            return {
                **state,
                "risk_level": risk_assessment.risk_level,
                "risk_reasoning": risk_assessment.reasoning,
                "confirmation_required": risk_assessment.confirmation_required,
            }

        # Build a representative command for risk assessment
        command = _build_command_from_intent(intent, parameters)
        logger.info(f"Safety check: intent={intent}, command={command}")

        # Classify the risk through the compatibility wrapper so runtime
        # behavior and tests can patch the same entry point.
        risk_assessment = classify_command_risk(command)

        # Initialize enhanced security assessment storage
        data_theft_result = None
        injection_result = None
        enhanced_reasoning = []

        # Run data theft detection (synchronous check for compatibility)
        try:
            from src.security.data_theft_detector import get_detector
            theft_detector = get_detector()
            # For synchronous context, run a simplified check
            sensitive_matches = theft_detector._check_sensitive_files(command)
            exfil_matches = theft_detector._check_network_exfil(command)
            if sensitive_matches or exfil_matches:
                enhanced_reasoning.append(f"Data theft indicators: {len(sensitive_matches) + len(exfil_matches)}")
                # Store in metadata for async logging later
                if "metadata" not in state:
                    state["metadata"] = {}
                state["metadata"]["_data_theft_indicators"] = {
                    "sensitive": sensitive_matches,
                    "exfil": exfil_matches,
                }
        except Exception as e:
            logger.debug(f"Data theft detection skipped: {e}")

        # Run injection detection (synchronous check for compatibility)
        try:
            from src.security.injection_detector import get_detector
            injection_detector = get_detector()
            cmd_injection = injection_detector._check_command_injection(command)
            path_traversal = injection_detector._check_path_traversal(command)
            if cmd_injection or path_traversal:
                enhanced_reasoning.append(f"Injection indicators: {len(cmd_injection) + len(path_traversal)}")
                if "metadata" not in state:
                    state["metadata"] = {}
                state["metadata"]["_injection_indicators"] = {
                    "command": cmd_injection,
                    "path": path_traversal,
                }
        except Exception as e:
            logger.debug(f"Injection detection skipped: {e}")

        # Determine final risk level (elevate if security issues detected)
        # Use duck typing to check if risk_assessment has the expected attributes
        if hasattr(risk_assessment, 'risk_level'):
            risk_level = risk_assessment.risk_level
            risk_reasoning = risk_assessment.reasoning
            confirmation_required = risk_assessment.confirmation_required

            # Elevate risk if security indicators detected
            if enhanced_reasoning:
                if risk_level < RiskLevel.HIGH:
                    risk_level = RiskLevel.HIGH
                    confirmation_required = True
                risk_reasoning = f"{risk_reasoning} | Enhanced: {'; '.join(enhanced_reasoning)}"
        elif isinstance(risk_assessment, dict):
            risk_level = risk_assessment.get("risk_level", RiskLevel.UNKNOWN)
            risk_reasoning = risk_assessment.get(
                "reasoning",
                f"Risk assessed based on command pattern: {command}",
            )
            confirmation_required = bool(
                risk_assessment.get(
                    "confirmation_required",
                    risk_level >= RiskLevel.MEDIUM,
                )
            )
            if enhanced_reasoning:
                if risk_level < RiskLevel.HIGH:
                    risk_level = RiskLevel.HIGH
                    confirmation_required = True
                risk_reasoning = f"{risk_reasoning} | Enhanced: {'; '.join(enhanced_reasoning)}"
        else:
            risk_level = risk_assessment
            risk_reasoning = f"Risk assessed based on command pattern: {command}"
            confirmation_required = risk_level >= RiskLevel.MEDIUM
            if enhanced_reasoning:
                if risk_level < RiskLevel.HIGH:
                    risk_level = RiskLevel.HIGH
                    confirmation_required = True
                risk_reasoning = f"{risk_reasoning} | Enhanced: {'; '.join(enhanced_reasoning)}"

        # User list is a safe read-only operation
        if intent == IntentType.USER_LIST:
            risk_level = RiskLevel.LOW
            confirmation_required = False
            risk_reasoning = (
                "User list is a safe read-only operation. "
                "Reading /etc/passwd is the standard way to enumerate users."
            )

        # MANDATORY: User deletion ALWAYS requires confirmation
        # This is a hard safety check that cannot be bypassed
        if intent == IntentType.USER_DELETE:
            risk_level = RiskLevel.HIGH
            confirmation_required = True
            risk_reasoning = (
                f"{risk_reasoning} User deletion is a HIGH risk operation "
                "that ALWAYS requires explicit user confirmation."
            )
            logger.warning("[USER_DELETE] Forcing confirmation_required=True")

        logger.info(f"[SAFETY CHECK COMPLETE] risk_level={risk_level}, confirmation_required={confirmation_required}, user_confirmed={state.get('user_confirmed', False)}")

        return {
            **state,
            "risk_level": risk_level,
            "risk_reasoning": risk_reasoning,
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
    logger.info(f"[CONFIRMATION GATE] confirmation_required={state.get('confirmation_required')}, user_confirmed={state.get('user_confirmed')}")

    # If confirmation is not required, proceed
    if not state["confirmation_required"]:
        logger.info("[CONFIRMATION GATE] No confirmation required, setting user_confirmed=True")
        return {
            **state,
            "user_confirmed": True,
        }

    # If already confirmed, proceed
    if state["user_confirmed"]:
        logger.info("[CONFIRMATION GATE] Already confirmed, proceeding")
        return state

    # Wait for user confirmation
    logger.info("[CONFIRMATION GATE] Waiting for user confirmation")
    # This is handled externally, so we just return the state
    return state


def should_confirm(state: AgentState) -> Literal["confirm", "proceed"]:
    """Determine if confirmation is needed.

    Args:
        state: Current agent state

    Returns:
        "confirm" if confirmation needed, "proceed" otherwise
    """
    result = "confirm" if (state["confirmation_required"] and not state["user_confirmed"]) else "proceed"
    logger.info(f"[SHOULD_CONFIRM] confirmation_required={state.get('confirmation_required')}, user_confirmed={state.get('user_confirmed')}, result={result}")
    return result


def should_continue_after_ambiguity(state: AgentState) -> Literal["clarify", "continue"]:
    """Route to clarification when the ambiguity resolver needs more input."""
    if state.get("needs_clarification"):
        return "clarify"
    return "continue"


def should_continue_after_dialogue(state: AgentState) -> Literal["respond", "continue"]:
    """Route direct dialogue answers straight to the formatter."""
    if state.get("final_response"):
        return "respond"
    return "continue"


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

    This is the LAST safety checkpoint before execution. Even if the
    confirmation gate is bypassed, this check prevents unconfirmed
    risky operations from executing.

    Args:
        state: Current agent state

    Returns:
        Updated agent state with tool results
    """
    try:
        # SAFETY CHECK: Never execute risky operations without confirmation
        logger.info(f"[SAFETY CHECK] intent={state.get('intent')}, confirmation_required={state.get('confirmation_required')}, user_confirmed={state.get('user_confirmed')}")

        if state.get("confirmation_required") and not state.get("user_confirmed"):
            logger.warning(f"[BLOCKED] Unconfirmed execution of {state.get('intent')}")
            return {
                **state,
                "error": "Operation requires user confirmation",
                "tool_results": [],
                "final_response": "This operation requires user confirmation before it can be executed.",
            }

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
    # SAFETY CHECK: Never execute risky multi-step operations without confirmation
    if state.get("confirmation_required") and not state.get("user_confirmed"):
        logger.warning("Blocking unconfirmed execution of multi-step operation")
        return {
            **state,
            "error": "Multi-step operation requires user confirmation",
            "tool_results": [],
            "final_response": "This operation requires user confirmation before it can be executed.",
        }

    steps = state["intent_parameters"].get("steps", [])
    results = []

    for i, step in enumerate(steps):
        step_request = step
        if isinstance(step, dict):
            step_request = (
                step.get("request")
                or step.get("action")
                or step.get("description")
                or step.get("step")
                or ""
            )
        if not isinstance(step_request, str):
            step_request = str(step_request or "")

        normalized_step_request = step_request
        lowered_step = step_request.lower()
        if (
            "current time" in lowered_step
            or "what time" in lowered_step
            or "tell me the time" in lowered_step
            or "当前时间" in step_request
            or "现在时间" in step_request
            or "时间是什么时候" in step_request
        ):
            normalized_step_request = "show current system environment"

        try:
            # Parse each step as an intent
            step_result = await parse_intent_async(normalized_step_request)
            intent_to_tool = _get_intent_to_tool()
            tool = intent_to_tool.get(step_result.intent)

            if tool:
                result = await tool.ainvoke(step_result.parameters)
                results.append(
                    {
                        "step": i + 1,
                        "request": step_request,
                        "intent": step_result.intent.value,
                        "success": result.get("success", False),
                        "summary": result.get("summary", ""),
                        "error": result.get("error"),
                        "_raw": result,
                    }
                )
            else:
                results.append(
                    {
                        "step": i + 1,
                        "request": step_request,
                        "intent": step_result.intent.value,
                        "success": False,
                        "error": f"No tool available for step intent: {step_result.intent.value}",
                    }
                )
        except Exception as e:
            logger.error(f"Error executing step {i + 1}: {e}")
            results.append({"step": i + 1, "request": step_request, "success": False, "error": str(e)})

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
        if state.get("needs_clarification") and state.get("clarifying_question"):
            response = state["clarifying_question"]
            return {
                **state,
                "messages": state["messages"] + [AIMessage(content=response)],
                "final_response": response,
            }

        if state.get("final_response"):
            response = state["final_response"]
            if state["messages"] and isinstance(state["messages"][-1], AIMessage) and state["messages"][-1].content == response:
                return state
            return {
                **state,
                "messages": state["messages"] + [AIMessage(content=response)],
                "final_response": response,
            }

        # Get the latest user message for the current turn
        user_message = ""
        for msg in reversed(state["messages"]):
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

        synthesized_response = None

        if state["intent"] == IntentType.MULTI_STEP:
            planned_steps = state.get("intent_parameters", {}).get("steps", [])
            step_results = state.get("tool_results", [])
            completed_steps = sum(1 for result in step_results if result.get("success"))
            summary_lines = []
            for index, step in enumerate(planned_steps):
                step_label = step
                if isinstance(step, dict):
                    step_label = (
                        step.get("request")
                        or step.get("action")
                        or step.get("description")
                        or step.get("step")
                        or ""
                    )
                if not isinstance(step_label, str):
                    step_label = str(step_label or "")
                result = step_results[index] if index < len(step_results) else {}
                if result.get("success"):
                    status = "OK"
                elif result.get("error"):
                    status = "FAILED"
                else:
                    status = "SKIPPED"
                summary_lines.append(f"{status}: {step_label}")

            data.update(
                {
                    "completed_steps": completed_steps,
                    "total_steps": len(planned_steps),
                    "summary": "\n".join(summary_lines) if summary_lines else "No sub-steps were executed.",
                }
            )

            synthesize_tool_response = _get_synthesize_tool_response()
            synthesis = synthesize_tool_response(
                user_input=user_message,
                intent=state["intent"],
                parameters=state["intent_parameters"],
                tool_results=state["tool_results"],
                risk_level=state["risk_level"],
                messages=state["messages"],
            )
            if synthesis.response:
                synthesized_response = synthesis.response

        # Format response
        if synthesized_response:
            response = synthesized_response
        else:
            format_template_response = _get_format_template_response()
            response = format_template_response(
                intent=state["intent"],
                success=success,
                data=data,
                error=error,
            )

        return {
            **state,
            "messages": state["messages"] + [AIMessage(content=response)],
            "final_response": response,
        }

    except Exception as e:
        logger.error(f"Error in response_formatter node: {e}")
        error_response = f"I encountered an error: {str(e)}"
        return {
            **state,
            "messages": state["messages"] + [AIMessage(content=error_response)],
            "final_response": error_response,
        }


__all__ = [
    "intent_parser",
    "intent_parser_async",
    "dialogue_orchestrator",
    "dialogue_orchestrator_async",
    "ambiguity_resolver",
    "ambiguity_resolver_async",
    "safety_check",
    "confirmation_gate",
    "should_confirm",
    "should_continue_after_dialogue",
    "should_continue_after_ambiguity",
    "task_planner",
    "tool_router",
    "response_formatter",
    "INTENT_TO_TOOL",
]
