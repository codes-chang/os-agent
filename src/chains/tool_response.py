"""LLM-grounded synthesis of tool execution results into final user replies."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

try:
    from openai import OpenAI

    OPENAI_SDK_AVAILABLE = True
except ImportError:
    OpenAI = Any
    OPENAI_SDK_AVAILABLE = False

from pydantic import BaseModel, Field

from src.graph.state import IntentType, RiskLevel
from src.utils.compat import BaseMessage, HumanMessage, AIMessage
from src.utils.config import settings


logger = logging.getLogger(__name__)

TOOL_RESPONSE_SYSTEM_PROMPT = """You are the tool-result synthesis layer for a Linux operations assistant.

Your job is to transform structured tool execution results into one concise, natural final answer.

Rules:
- Ground every claim in the provided tool results and recent context.
- Do not invent live system facts, tool outputs, or unsupported capabilities.
- Preserve the user's language. If the user wrote in Chinese, answer in Chinese. Otherwise answer in English.
- If some steps failed, say so plainly and keep successful results separate from failures.
- For multi-step requests, integrate the sub-results into a single answer instead of listing raw OK/FAILED markers.
- When the user explicitly asks "which/list/what are/有哪些/列出" and the structured results include named items,
  explicitly list those returned items instead of replacing them with a generic summary.
- Follow the order of the current request when presenting tool results and dialogue-task answers.
- If intent parameters include dialogue_tasks, answer those dialogue asks too in the same final reply.
- When dialogue_tasks include identity/help/supportive conversation, address them naturally after the grounded tool summary.
- Only answer the current turn's request and the current turn's dialogue_tasks. Do not revive prior-turn emotional,
  identity, help, or meta asks unless they are explicitly included again in the current request or current dialogue_tasks.
- When current time appears in environment data, you may quote it directly.
- Keep the answer concise but informative.

Respond with valid JSON only:
{
  "response": "端口 8000 当前空闲。当前列出了 8 个运行中的进程。系统时间是 2026-04-22 00:12:34 CST。",
  "confidence": 0.91,
  "reasoning": "Integrated three successful tool results into one Chinese summary."
}
"""

TOOL_RESPONSE_REPAIR_PROMPT = """You are repairing a tool-result synthesis response for a Linux operations assistant.

Rules:
- Keep the response grounded in the provided tool results and prior draft.
- Preserve the user's language.
- You must include the required named items explicitly when detail guidance says they must be listed.
- Do not drop successful tool results or dialogue-task answers that were already present in the draft.
- Return valid JSON only:
{
  "response": "revised answer",
  "confidence": 0.95,
  "reasoning": "..."
}
"""


class ToolResponseSynthesisResult(BaseModel):
    """Result of synthesizing structured tool output into a final reply."""

    response: str = Field(default="")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning: str = Field(default="")
    resolution_source: str = Field(default="tool_response_synthesizer")


def _parse_json_output(output: str) -> Dict[str, Any]:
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


def _content_to_text(content: Any) -> str:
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


def _openai_client_kwargs() -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {"api_key": settings.llm.api_key}
    if settings.llm.api_base:
        kwargs["base_url"] = settings.llm.api_base
    return kwargs


def _create_openai_client() -> OpenAI:
    if not OPENAI_SDK_AVAILABLE:
        raise RuntimeError("openai SDK is not installed")
    if not settings.llm.api_key:
        raise RuntimeError("No LLM API key configured")
    return OpenAI(**_openai_client_kwargs())


def _run_model_json(system_prompt: str, user_prompt: str) -> Dict[str, Any]:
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


def _message_role(message: BaseMessage) -> str:
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    return "message"


def _build_context(messages: Optional[List[BaseMessage]], current_user_input: str) -> str:
    if not messages:
        return "(none)"

    rendered: List[str] = []
    current_trimmed = (current_user_input or "").strip()
    for message in messages[-8:]:
        content = getattr(message, "content", "")
        if not content:
            continue
        if _message_role(message) == "user" and content.strip() == current_trimmed:
            continue
        rendered.append(f"{_message_role(message)}: {content}")

    return "\n".join(rendered) if rendered else "(none)"


def _compact_tool_result(result: Dict[str, Any]) -> Dict[str, Any]:
    compact: Dict[str, Any] = {}
    for key in ("step", "request", "intent", "tool_name", "success", "summary", "error"):
        if key in result and result.get(key) not in (None, ""):
            compact[key] = result.get(key)

    raw = result.get("_raw")
    if isinstance(raw, dict):
        raw_compact: Dict[str, Any] = {}
        for key, value in raw.items():
            if key in {"stdout", "stderr", "command", "duration_ms"}:
                continue
            if value in (None, "", [], {}):
                continue
            raw_compact[key] = value
        if raw_compact:
            compact["raw"] = raw_compact

    return compact


def _extract_required_named_items(
    user_input: str,
    tool_results: List[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """Extract named items that should be preserved explicitly in the final answer."""
    text = (user_input or "").strip()
    lowered = text.lower()
    wants_named_items = (
        "哪些" in text
        or "列出" in text
        or "有哪些" in text
        or "show" in lowered
        or "which" in lowered
        or "what are" in lowered
        or "list" in lowered
    )
    if not wants_named_items:
        return {}

    required: Dict[str, List[str]] = {}
    asks_for_processes = "进程" in text or "process" in lowered
    if asks_for_processes:
        for result in tool_results:
            raw = result.get("_raw")
            if not isinstance(raw, dict):
                continue
            processes = raw.get("processes")
            if not isinstance(processes, list) or not processes:
                continue
            process_names = [
                str(item.get("command") or item.get("name") or "").strip()
                for item in processes[:8]
                if isinstance(item, dict) and (item.get("command") or item.get("name"))
            ]
            if process_names:
                required["process_commands"] = process_names
                break

    return required


def _build_detail_guidance(
    user_input: str,
    tool_results: List[Dict[str, Any]],
) -> str:
    """Build extra guidance when the user explicitly asked to list named items."""
    required_items = _extract_required_named_items(user_input, tool_results)
    guidance: List[str] = []
    process_names = required_items.get("process_commands", [])
    if process_names:
        guidance.append(
            "The user explicitly asked which processes are running. "
            "In the final answer, list the returned process commands explicitly "
            "(up to 8 items) rather than summarizing them generically."
        )
        guidance.append(
            "Process commands to mention explicitly: "
            + json.dumps(process_names, ensure_ascii=False)
        )

    return "\n".join(guidance) if guidance else "(none)"


def _item_aliases(item: str) -> List[str]:
    aliases: List[str] = []
    cleaned = str(item or "").strip()
    if not cleaned:
        return aliases

    aliases.append(cleaned)

    first_token = cleaned.split()[0]
    aliases.append(first_token)

    slash_parts = first_token.rstrip("/").split("/")
    if slash_parts:
        aliases.append(slash_parts[-1])

    bare = cleaned.strip("()")
    aliases.append(bare)

    if bare.startswith("/"):
        aliases.append(bare.split("/")[-1])

    # Preserve order while deduplicating
    ordered: List[str] = []
    for alias in aliases:
        alias = alias.strip()
        if alias and alias not in ordered:
            ordered.append(alias)
    return ordered


def _response_mentions_required_items(
    response: str,
    required_items: Dict[str, List[str]],
) -> bool:
    """Check whether the synthesized response preserved required named items."""
    response_text = str(response or "")
    process_names = required_items.get("process_commands", [])
    if not process_names:
        return True

    matched = 0
    for item in process_names:
        aliases = _item_aliases(item)
        if any(alias and alias in response_text for alias in aliases):
            matched += 1

    return matched >= len(process_names)


def _build_repair_prompt(
    user_input: str,
    required_items: Dict[str, List[str]],
    first_response: str,
) -> str:
    return (
        f"Original request: {user_input}\n"
        f"Required named items: {json.dumps(required_items, ensure_ascii=False)}\n"
        f"Current draft response: {first_response}\n"
        "Rewrite the draft so it explicitly includes all required named items while keeping the grounded tool summary and any dialogue-task answers."
    )


def _append_required_items_fallback(
    user_input: str,
    response: str,
    required_items: Dict[str, List[str]],
) -> str:
    """Final fallback that preserves required named items if the model still omits them."""
    text = (user_input or "").strip()
    process_names = required_items.get("process_commands", [])
    if not process_names:
        return response

    listing = "、".join(process_names)
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        suffix = f"\n\n当前列出的进程包括：{listing}。"
    else:
        suffix = f"\n\nThe listed processes are: {', '.join(process_names)}."

    if listing in response:
        return response
    return f"{response}{suffix}".strip()


def _build_user_prompt(
    user_input: str,
    intent: IntentType,
    parameters: Dict[str, Any],
    tool_results: List[Dict[str, Any]],
    risk_level: RiskLevel,
    messages: Optional[List[BaseMessage]],
) -> str:
    compact_results = [_compact_tool_result(result) for result in tool_results]
    detail_guidance = _build_detail_guidance(user_input, tool_results)
    return (
        f"App name: {settings.app.name}\n"
        f"Connected model: {settings.llm.model}\n"
        f"Original request: {user_input}\n"
        "Current-turn scope: Answer only the current request above and the current turn's dialogue_tasks below. "
        "Ignore prior-turn asks unless they are repeated in the current request.\n"
        "Ordering rule: Present tool results and dialogue-task answers in the same order the user asked for them in the original request.\n"
        f"Overall intent: {intent.value}\n"
        f"Intent parameters: {json.dumps(parameters or {}, ensure_ascii=False)}\n"
        f"Dialogue tasks: {json.dumps((parameters or {}).get('dialogue_tasks', []), ensure_ascii=False)}\n"
        f"Required detail guidance:\n{detail_guidance}\n"
        f"Risk level: {risk_level.value}\n"
        f"Structured tool results:\n{json.dumps(compact_results, ensure_ascii=False)}\n"
        "Synthesize the final assistant reply."
    )


def _fallback_multi_step_response(
    parameters: Dict[str, Any],
    tool_results: List[Dict[str, Any]],
) -> str:
    planned_steps = parameters.get("steps", []) if isinstance(parameters, dict) else []
    completed_steps = sum(1 for result in tool_results if result.get("success"))
    summary_lines: List[str] = []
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
        result = tool_results[index] if index < len(tool_results) else {}
        if result.get("success"):
            status = "OK"
        elif result.get("error"):
            status = "FAILED"
        else:
            status = "SKIPPED"
        summary_lines.append(f"{status}: {step_label}")

    return (
        f"I've completed {completed_steps} of {len(planned_steps)} operations. "
        + ("\n".join(summary_lines) if summary_lines else "No sub-steps were executed.")
    )


def synthesize_tool_response(
    user_input: str,
    intent: IntentType,
    parameters: Dict[str, Any],
    tool_results: List[Dict[str, Any]],
    risk_level: RiskLevel,
    messages: Optional[List[BaseMessage]] = None,
    llm: Any = None,
) -> ToolResponseSynthesisResult:
    """Synthesize final natural language from tool results.

    This is designed to be general, but can be wired into selected flows step by step.
    """
    if not tool_results:
        return ToolResponseSynthesisResult(
            response="",
            confidence=0.0,
            reasoning="No tool results were available to synthesize.",
            resolution_source="tool_response_synthesizer",
        )

    required_items = _extract_required_named_items(user_input, tool_results)
    prompt = _build_user_prompt(
        user_input=user_input,
        intent=intent,
        parameters=parameters,
        tool_results=tool_results,
        risk_level=risk_level,
        messages=messages,
    )

    try:
        if llm is not None and hasattr(llm, "invoke"):
            raw = llm.invoke(prompt)
            data = _parse_json_output(raw if isinstance(raw, str) else str(raw))
        elif OPENAI_SDK_AVAILABLE and settings.llm.api_key:
            data = _run_model_json(TOOL_RESPONSE_SYSTEM_PROMPT, prompt)
        else:
            raise RuntimeError("LLM synthesis unavailable")

        result = ToolResponseSynthesisResult.model_validate(data)
        if result.response:
            if required_items and not _response_mentions_required_items(result.response, required_items):
                repair_prompt = _build_repair_prompt(user_input, required_items, result.response)
                if llm is not None and hasattr(llm, "invoke"):
                    repaired_raw = llm.invoke(repair_prompt)
                    repaired_data = _parse_json_output(
                        repaired_raw if isinstance(repaired_raw, str) else str(repaired_raw)
                    )
                elif OPENAI_SDK_AVAILABLE and settings.llm.api_key:
                    repaired_data = _run_model_json(TOOL_RESPONSE_REPAIR_PROMPT, repair_prompt)
                else:
                    repaired_data = {}

                if repaired_data:
                    repaired = ToolResponseSynthesisResult.model_validate(repaired_data)
                    if repaired.response:
                        if not _response_mentions_required_items(repaired.response, required_items):
                            repaired.response = _append_required_items_fallback(
                                user_input=user_input,
                                response=repaired.response,
                                required_items=required_items,
                            )
                        repaired.resolution_source = "tool_response_synthesizer_repair_llm"
                        return repaired

                result.response = _append_required_items_fallback(
                    user_input=user_input,
                    response=result.response,
                    required_items=required_items,
                )

            result.resolution_source = "tool_response_synthesizer_llm"
            return result
        raise ValueError("Synthesized response was empty")
    except Exception as exc:
        logger.warning("Tool response synthesis fell back to local summary: %s", exc)
        if intent == IntentType.MULTI_STEP:
            return ToolResponseSynthesisResult(
                response=_fallback_multi_step_response(parameters, tool_results),
                confidence=0.55,
                reasoning="Fallback multi-step summary used because LLM synthesis was unavailable.",
                resolution_source="tool_response_synthesizer_fallback",
            )
        return ToolResponseSynthesisResult(
            response="",
            confidence=0.0,
            reasoning="Fallback did not override the template formatter for this intent.",
            resolution_source="tool_response_synthesizer_fallback",
        )


__all__ = [
    "ToolResponseSynthesisResult",
    "synthesize_tool_response",
]
