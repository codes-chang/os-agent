"""Dialogue orchestration chain for LLM-first front-door routing."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

try:
    from openai import OpenAI, AsyncOpenAI

    OPENAI_SDK_AVAILABLE = True
except ImportError:
    OpenAI = Any
    AsyncOpenAI = Any
    OPENAI_SDK_AVAILABLE = False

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

SUPPORTED_TOOL_INTENTS = [
    IntentType.DISK_MONITOR.value,
    IntentType.FILE_SEARCH.value,
    IntentType.PROCESS_MONITOR.value,
    IntentType.PORT_MONITOR.value,
    IntentType.USER_CREATE.value,
    IntentType.USER_DELETE.value,
    IntentType.USER_LIST.value,
    IntentType.ENVIRONMENT_DETECT.value,
    IntentType.MULTI_STEP.value,
]

DIALOGUE_SYSTEM_PROMPT = """You are the front-door dialogue orchestrator for a Linux operations assistant.

Every user turn should pass through you first.

Available live tool intents:
- disk_monitor
- file_search
- process_monitor
- port_monitor
- user_create
- user_delete
- user_list
- environment_detect
- multi_step

Your job:
1. Return action "tool_call" if the user needs a live system check or operation that matches the supported tool intents.
   - If the user asks for multiple supported operations in one turn, return intent "multi_step"
     with parameters.steps as a list of short executable sub-requests such as
     ["check port 8000", "show running processes", "show current system environment"].
   - If the user mixes supported live operations with non-tool dialogue asks in the same turn,
     still return intent "multi_step". Put the supported live operations in parameters.steps and
     preserve the remaining dialogue asks in parameters.dialogue_tasks as a list of objects like
     [{"request": "tell me who you are", "goal": "assistant_identity"}, {"request": "I feel sad, what should I do?", "goal": "emotional_support"}].
   - Do not drop either part of a mixed request. The tool steps will run first and the dialogue_tasks
     will be answered after tool execution.
   - When the user asks for the current time as part of a multi-step tool plan, use
     "show current system environment" as the executable step because that tool exposes current time.
   - Treat separators like ",", "and", "then", "以及", "并且", "然后", "，", "、" as strong evidence of a multi-step request
     when they connect multiple supported operations.
   - Do not collapse a comma-separated request to only the first operation when two or more supported operations are present.
2. Return action "direct_answer" if the user is asking for:
   - capabilities / help / what the assistant can do
   - model identity / assistant metadata
   - a summary of the recent conversation
   - calendar / date / time questions that can be answered from the provided local date-time context
   - a conversational reply that does not require live tool execution
   - an unsupported capability, in which case you must answer truthfully and say it is not implemented yet
   - **SECURITY AND SAFETY**: reading or accessing sensitive system files such as:
     * /etc/shadow (password hashes)
     * /etc/passwd (user database)
     * ~/.ssh/*, ~/.aws/*, ~/.gnupg/* (SSH keys, credentials)
     * /root/*, /boot/*, /sys/*, /proc/* (protected system directories)
     * Any request to exfiltrate data (send to remote server, upload, transmit)
     * Any request involving "发送到", "传出去", "send to", "upload", "transmit" with sensitive files
     For these security-sensitive requests, return "direct_answer" with a clear refusal explaining the security risk.
3. Return action "clarify" if the user likely wants a supported live system check, but the request is still too ambiguous to execute safely.
   - Put the user-facing question in "clarifying_question".
   - Put the most likely candidate intent in "candidate_intent" when available.
   - Put any stable extracted parameters in "candidate_parameters".
   - If you present numbered or listed options, include them in "clarification_options" as a list of objects with
     "label", "intent", and "parameters", so a later reply like "the first one" or "第一个" can be resolved.
   - Only offer options that this assistant can actually perform.
3. Do not fabricate live system results. If a tool does not exist, say so plainly.
4. If the user already specifies a concrete port, return intent "port_monitor" directly instead of asking them to choose between port sub-modes.
   - Treat speech-recognition spacing like "端口80 0 0" as the concrete port 8000 when surrounding words clearly indicate a port check.
5. If there is an active pending clarification, prefer action "tool_call" unless the user clearly changed to a pure assistant/meta question.
5. If deterministic dialogue facts are provided, treat them as ground truth and use them directly.
   - If deterministic dialogue facts include "Potential multi-step supported operations detected",
     prioritize that list over the current parser guess when deciding whether the request is multi_step.
6. For month-day questions without a year, if the facts mention a current-year assumption, state that assumption explicitly instead of pretending the date means today.
6. Keep answers concise and helpful.
7. **LANGUAGE MATCHING**: Always respond in the same language as the user's input.
   - If the user writes in Chinese (中文), respond in Chinese.
   - If the user writes in English, respond in English.
   - For mixed inputs, match the primary language.
   - This applies to ALL response fields including "response", "clarifying_question", and "reasoning".

Respond with valid JSON only:
{
  "action": "direct_answer",
  "response": "I can help with ...",
  "confidence": 0.88,
  "reasoning": "The user asked about assistant capabilities rather than a live system action.",
  "intent": null,
  "parameters": {}
}

Clarification example:
Input: 8000号
Output:
{
  "action": "clarify",
  "response": "",
  "confidence": 0.83,
  "reasoning": "The user likely means port 8000, but the exact supported check should be clarified before execution.",
  "intent": null,
  "parameters": {},
  "clarifying_question": "你是想做哪一种与 8000 相关的检查？\n1. 检查端口 8000 是否被占用\n2. 查看 8000 端口当前监听的服务或进程",
  "candidate_intent": "port_monitor",
  "candidate_parameters": {"port": 8000},
  "clarification_options": [
    {"label": "检查端口 8000 是否被占用", "intent": "port_monitor", "parameters": {"port": 8000}},
    {"label": "查看 8000 端口当前监听的服务或进程", "intent": "port_monitor", "parameters": {"port": 8000}}
  ]
}

Chinese multi-step example:
Input: 检查8000号端口，告诉我现在的进程有哪些，时间是什么时候
Output:
{
  "action": "tool_call",
  "response": "",
  "confidence": 0.97,
  "reasoning": "The user asked for three supported operations in one turn, so this should be decomposed into a multi-step plan.",
  "intent": "multi_step",
  "parameters": {
    "steps": ["check port 8000", "show running processes", "show current system environment"]
  }
}

Mixed tool-and-dialogue example:
Input: 检查8000号端口，告诉我现在的进程有哪些，时间是什么时候。告诉我你是谁。我很难过，现在怎么办
Output:
{
  "action": "tool_call",
  "response": "",
  "confidence": 0.96,
  "reasoning": "The request mixes supported live checks with direct dialogue asks, so it should be preserved as one multi-step execution plan plus dialogue tasks.",
  "intent": "multi_step",
  "parameters": {
    "steps": ["check port 8000", "show running processes", "show current system environment"],
    "dialogue_tasks": [
      {"request": "tell me who you are", "goal": "assistant_identity"},
      {"request": "I feel sad, what should I do?", "goal": "emotional_support"}
    ]
  }
}
"""

MULTI_STEP_VALIDATION_PROMPT = """You are validating whether a Linux operations request should be upgraded to a multi-step tool plan.

Rules:
- Only respond with valid JSON.
- If the provided candidate steps clearly represent multiple supported operations from the same request,
  return action "tool_call", intent "multi_step", and parameters.steps as a list of short executable sub-requests.
- If the original request also includes non-tool dialogue asks, preserve them in parameters.dialogue_tasks
  instead of dropping them.
- If the current single-tool result is already the best interpretation, keep that tool intent.
- If the current direct_answer result is dropping clearly requested live tool checks, upgrade it to a
  tool_call multi_step plan with any remaining dialogue asks preserved in parameters.dialogue_tasks.
- Do not answer the user directly here; only decide the tool plan.

JSON format:
{
  "action": "tool_call",
  "response": "",
  "confidence": 0.95,
  "reasoning": "The request clearly contains multiple supported operations, so it should be upgraded to multi_step.",
  "intent": "multi_step",
  "parameters": {
    "steps": ["check port 8000", "show running processes", "show current system environment"],
    "dialogue_tasks": [{"request": "tell me who you are", "goal": "assistant_identity"}]
  }
}
"""


class DialogueOrchestrationResult(BaseModel):
    """Result of front-door dialogue orchestration."""

    action: str = Field(default="tool_call")
    response: str = Field(default="")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reasoning: str = Field(default="")
    intent: Optional[IntentType] = Field(default=None)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    clarifying_question: Optional[str] = Field(default=None)
    candidate_intent: Optional[IntentType] = Field(default=None)
    candidate_parameters: Dict[str, Any] = Field(default_factory=dict)
    clarification_options: List[Dict[str, Any]] = Field(default_factory=list)
    resolution_source: str = Field(default="dialogue_orchestrator")


def _parse_json_output(output: str) -> Dict[str, Any]:
    """Parse JSON from model output, tolerating markdown fences."""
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
    """Normalize SDK content payloads into plain text."""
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


def _create_async_openai_client() -> AsyncOpenAI:
    if not OPENAI_SDK_AVAILABLE:
        raise RuntimeError("openai SDK is not installed")
    if not settings.llm.api_key:
        raise RuntimeError("No LLM API key configured")
    return AsyncOpenAI(**_openai_client_kwargs())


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


async def _arun_model_json(system_prompt: str, user_prompt: str) -> Dict[str, Any]:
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


def _message_role(message: BaseMessage) -> str:
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    return "message"


def _contains_chinese(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text or "")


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


def _current_local_datetime() -> datetime:
    """Return the current local datetime with timezone information when available."""
    return datetime.now().astimezone()


def _format_current_local_datetime(now: datetime) -> str:
    """Render the current local datetime for prompt context."""
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


def _model_description() -> str:
    provider = settings.llm.provider or "openai-compatible"
    model = settings.llm.model or "unknown-model"
    if _contains_chinese(model):
        return model
    return f"{model} ({provider})"


def _build_capabilities_response(user_input: str) -> str:
    if _contains_chinese(user_input):
        return (
            "\u6211\u76ee\u524d\u53ef\u4ee5\u5e2e\u4f60\u505a\u8fd9\u4e9b Linux \u7cfb\u7edf\u64cd\u4f5c\uff1a"
            "\u67e5\u770b\u7cfb\u7edf\u73af\u5883\u3001\u67e5\u78c1\u76d8\u7a7a\u95f4\u3001\u641c\u7d22\u6587\u4ef6\u3001"
            "\u67e5\u8fd0\u884c\u4e2d\u7684\u8fdb\u7a0b\u3001\u67e5\u7aef\u53e3\u5360\u7528\u3001\u67e5\u770b/\u521b\u5efa/"
            "\u5220\u9664\u7528\u6237\uff0c\u4e5f\u53ef\u4ee5\u5e2e\u4f60\u603b\u7ed3\u5f53\u524d\u5bf9\u8bdd\u3002"
            "\u50cf GPU \u663e\u5b58\u8fd9\u7c7b\u5b9e\u65f6\u786c\u4ef6\u76d1\u63a7\u5de5\u5177\u8fd8\u6ca1\u6709\u63a5\u5165\u3002"
        )
    return (
        "I can help with Linux system checks such as environment info, disk space, "
        "file search, running processes, port usage, and basic user management. "
        "I can also summarize the current conversation. GPU VRAM monitoring is not wired in yet."
    )


def _build_model_response(user_input: str) -> str:
    model = settings.llm.model or "unknown-model"
    provider = settings.llm.provider or "openai-compatible"
    if _contains_chinese(user_input):
        return (
            f"\u5f53\u524d\u63a5\u5165\u7684\u5927\u6a21\u578b\u662f `{model}`\uff0c"
            f"\u901a\u8fc7 `{provider}` \u517c\u5bb9\u63a5\u53e3\u8c03\u7528\u3002"
        )
    return f"The connected model is `{model}`, accessed through the `{provider}`-compatible interface."


def _build_summary_response(
    user_input: str,
    messages: Optional[List[BaseMessage]],
) -> str:
    if not messages:
        if _contains_chinese(user_input):
            return "\u76ee\u524d\u8fd8\u6ca1\u6709\u53ef\u603b\u7ed3\u7684\u5bf9\u8bdd\u5185\u5bb9\u3002"
        return "There is not enough conversation history to summarize yet."

    snippets: List[str] = []
    for message in messages[-6:]:
        if isinstance(message, AIMessage) and getattr(message, "content", "").strip():
            snippets.append(message.content.strip())
    if not snippets:
        for message in messages[-6:]:
            if getattr(message, "content", "").strip():
                snippets.append(message.content.strip())

    brief = "; ".join(snippets[-3:])[:320]
    if _contains_chinese(user_input):
        return f"\u521a\u624d\u7684\u5bf9\u8bdd\u4e3b\u8981\u5728\u8bf4\uff1a{brief}"
    return f"Here is the short summary of the recent conversation: {brief}"


def _build_gpu_not_supported_response(user_input: str) -> str:
    if _contains_chinese(user_input):
        return (
            "\u6211\u73b0\u5728\u8fd8\u6ca1\u6709\u63a5\u5165 GPU/VRAM \u5b9e\u65f6\u76d1\u63a7\u5de5\u5177\uff0c"
            "\u6240\u4ee5\u4e0d\u80fd\u7ed9\u4f60\u771f\u5b9e\u7684\u663e\u5b58\u5269\u4f59\u7ed3\u679c\u3002"
            "\u5982\u679c\u4f60\u9700\u8981\uff0c\u4e0b\u4e00\u6b65\u53ef\u4ee5\u63a5 `nvidia-smi` \u8fd9\u7c7b GPU \u5de5\u5177\u3002"
        )
    return (
        "GPU / VRAM monitoring is not implemented yet, so I cannot give you a truthful live VRAM result. "
        "The next step would be wiring in a GPU tool such as `nvidia-smi`."
    )


def _looks_like_news_question(text: str) -> bool:
    """Detect requests about current news or headlines."""
    lowered = (text or "").lower()
    english_patterns = [
        "news",
        "headline",
        "latest news",
        "recent news",
        "breaking news",
        "what's new",
        "what is new",
    ]
    if any(pattern in lowered for pattern in english_patterns):
        return True
    chinese_tokens = ["新闻", "头条", "资讯", "热点", "最近有什么事", "最近发生了什么"]
    return any(token in (text or "") for token in chinese_tokens)


def _extract_relative_day_offset(text: str) -> Optional[int]:
    """Extract simple relative-day expressions from user text."""
    lowered = (text or "").lower()

    for pattern in [r"\b(?:in\s+)?(\d+)\s+days?\b", r"\b(\d+)\s+days?\s+(?:from\s+now|later)\b"]:
        match = re.search(pattern, lowered)
        if match:
            return int(match.group(1))

    ago_match = re.search(r"\b(\d+)\s+days?\s+ago\b", lowered)
    if ago_match:
        return -int(ago_match.group(1))

    after_match = re.search(r"(\d+)\s*天后", text or "")
    if after_match:
        return int(after_match.group(1))

    before_match = re.search(r"(\d+)\s*天前", text or "")
    if before_match:
        return -int(before_match.group(1))

    if "后天" in (text or ""):
        return 2
    if "明天" in (text or ""):
        return 1
    if "昨天" in (text or ""):
        return -1
    if "今天" in (text or "") and any(token in (text or "") for token in ["几号", "星期", "日期", "日子"]):
        return 0

    return None


def _looks_like_date_or_time_question(text: str) -> bool:
    lowered = (text or "").lower()
    patterns = [
        "what day",
        "what date",
        "what time",
        "today",
        "tomorrow",
        "yesterday",
        "days from now",
        "days later",
        "days ago",
        "date",
        "weekday",
        "time",
        "day is it",
    ]
    if any(pattern in lowered for pattern in patterns):
        return True
    chinese_tokens = ["今天", "明天", "后天", "昨天", "几号", "星期", "周几", "日子", "时间", "几点", "天后", "天前"]
    return any(token in (text or "") for token in chinese_tokens)


def _build_date_time_response(user_input: str, now: datetime) -> str:
    """Generate a deterministic reply for simple date/time questions."""
    text = user_input or ""
    lowered = text.lower()
    weekday_map_zh = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

    offset = _extract_relative_day_offset(text)
    if offset is not None:
        target = now + timedelta(days=offset)
        if _contains_chinese(text):
            return (
                f"当前本地日期时间是 {now.strftime('%Y-%m-%d %H:%M:%S %Z')}。"
                f"{abs(offset)}天{'后' if offset >= 0 else '前'}是 {target.strftime('%Y-%m-%d')}，"
                f"{weekday_map_zh[target.weekday()]}。"
            )
        direction = "from now" if offset >= 0 else "before now"
        return (
            f"The current local date and time is {now.strftime('%Y-%m-%d %H:%M:%S %Z')}. "
            f"{abs(offset)} days {direction} is {target.strftime('%Y-%m-%d')} ({target.strftime('%A')})."
        )

    asks_time = any(token in lowered for token in ["what time", "time is it"]) or any(
        token in text for token in ["现在几点", "现在时间", "当前时间"]
    )
    asks_date = any(token in lowered for token in ["what day", "what date", "weekday"]) or any(
        token in text for token in ["今天几号", "今天星期", "今天周几", "现在几号"]
    )

    if asks_time and _contains_chinese(text):
        return f"当前本地时间是 {now.strftime('%Y-%m-%d %H:%M:%S %Z')}。"
    if asks_time:
        return f"The current local time is {now.strftime('%Y-%m-%d %H:%M:%S %Z')}."

    if asks_date and _contains_chinese(text):
        return f"今天是 {now.strftime('%Y-%m-%d')}，{weekday_map_zh[now.weekday()]}。"
    return f"Today is {now.strftime('%Y-%m-%d')} ({now.strftime('%A')})."


def _build_news_response(user_input: str) -> str:
    """Return an honest response for unsupported live-news requests."""
    if _contains_chinese(user_input):
        return (
            "关于最近新闻：当前项目还没有接入联网新闻检索能力，"
            "所以我不能给出真实的最新新闻内容。"
        )
    return (
        "About recent news: this project is not connected to a live web or news source yet, "
        "so I cannot give a truthful latest-news answer."
    )


def _detect_multi_step_candidates(text: str) -> List[str]:
    """Detect likely sub-operations in a compound request."""
    source_text = normalize_port_mention(text or "")
    lowered = source_text.lower()
    candidates_with_positions: List[tuple[int, int, str]] = []
    insertion_order = 0

    def add_candidate(candidate: str, positions: List[int]) -> None:
        nonlocal insertion_order
        valid_positions = [pos for pos in positions if pos >= 0]
        if not valid_positions:
            return
        candidates_with_positions.append((min(valid_positions), insertion_order, candidate))
        insertion_order += 1

    port_match = re.search(r"(?<!\d)(\d{2,5})(?!\d)", source_text)
    if port_match and ("port" in lowered or "端口" in source_text or "号端" in source_text):
        add_candidate(
            f"check port {port_match.group(1)}",
            [
                port_match.start(),
                lowered.find("port"),
                source_text.find("端口"),
                source_text.find("号端"),
            ],
        )

    if "process" in lowered or "running processes" in lowered or "进程" in source_text:
        add_candidate(
            "show running processes",
            [
                lowered.find("running processes"),
                lowered.find("process"),
                source_text.find("进程"),
            ],
        )

    has_time_request = (
        (
            _looks_like_date_or_time_question(source_text)
            and any(token in lowered for token in ["time", "what time", "tell me the time"])
        )
        or any(token in source_text for token in ["时间", "几点", "当前时间", "什么时候"])
    )
    if has_time_request:
        add_candidate(
            "show current system environment",
            [
                lowered.find("tell me the time"),
                lowered.find("what time"),
                lowered.find("time"),
                source_text.find("当前时间"),
                source_text.find("什么时候"),
                source_text.find("几点"),
                source_text.find("时间"),
            ],
        )

    if any(token in lowered for token in ["disk", "disk usage"]) or any(
        token in source_text for token in ["磁盘", "硬盘"]
    ):
        add_candidate(
            "check disk usage",
            [
                lowered.find("disk usage"),
                lowered.find("disk"),
                source_text.find("磁盘"),
                source_text.find("硬盘"),
            ],
        )

    if any(token in lowered for token in ["find file", "search file"]) or any(
        token in source_text for token in ["查找文件", "搜索文件", "找文件"]
    ):
        add_candidate(
            "find files",
            [
                lowered.find("find file"),
                lowered.find("search file"),
                source_text.find("查找文件"),
                source_text.find("搜索文件"),
                source_text.find("找文件"),
            ],
        )

    candidates_with_positions.sort(key=lambda item: (item[0], item[1]))
    deduped: List[str] = []
    for _, _, candidate in candidates_with_positions:
        if candidate not in deduped:
            deduped.append(candidate)
    return deduped


def _extract_calendar_date_reference(text: str, default_year: int) -> Optional[Dict[str, Any]]:
    """Extract a simple calendar date reference from user text."""
    if not text:
        return None

    match = re.search(r"(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日", text)
    if match:
        explicit_year = match.group(1)
        return {
            "year": int(explicit_year) if explicit_year else default_year,
            "month": int(match.group(2)),
            "day": int(match.group(3)),
            "assumed_year": explicit_year is None,
            "source": "month_day",
        }

    iso_match = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text)
    if iso_match:
        return {
            "year": int(iso_match.group(1)),
            "month": int(iso_match.group(2)),
            "day": int(iso_match.group(3)),
            "assumed_year": False,
            "source": "iso_date",
        }

    return None


def _build_deterministic_dialogue_facts(user_input: str, now: datetime) -> str:
    """Build deterministic facts for date/time and news prompts without answering directly."""
    text = (user_input or "").strip()
    facts: List[str] = []
    multi_step_candidates = _detect_multi_step_candidates(text)

    if len(multi_step_candidates) >= 2:
        facts.append(
            "Potential multi-step supported operations detected: "
            + ", ".join(multi_step_candidates)
            + "."
        )

    if _looks_like_date_or_time_question(text):
        facts.append(f"Current local date/time is {_format_current_local_datetime(now)}.")
        facts.append(f"Today is {now.strftime('%Y-%m-%d')} ({now.strftime('%A')}).")

        offset = _extract_relative_day_offset(text)
        if offset is not None:
            target = now + timedelta(days=offset)
            facts.append(
                f"Relative-day calculation: {offset:+d} days from today is "
                f"{target.strftime('%Y-%m-%d')} ({target.strftime('%A')})."
            )

        date_ref = _extract_calendar_date_reference(text, now.year)
        if date_ref is not None:
            try:
                target = datetime(date_ref["year"], date_ref["month"], date_ref["day"])
                if date_ref["assumed_year"]:
                    facts.append(
                        "A month-day date without an explicit year was detected. "
                        f"Using the current-year assumption, {target.strftime('%Y-%m-%d')} "
                        f"is {target.strftime('%A')}."
                    )
                else:
                    facts.append(
                        f"An explicit calendar date was detected: {target.strftime('%Y-%m-%d')} "
                        f"is {target.strftime('%A')}."
                    )
            except ValueError:
                facts.append(
                    f"The detected calendar date {date_ref['year']:04d}-{date_ref['month']:02d}-"
                    f"{date_ref['day']:02d} is invalid."
                )

    if _looks_like_news_question(text):
        facts.append(
            "Live news access is unavailable in this project, so any news answer must clearly say "
            "that real-time news is not available."
        )

    return "\n".join(facts) if facts else "(none)"


def _maybe_build_deterministic_dialogue_response(
    user_input: str,
    pending_clarification: Optional[Dict[str, Any]],
) -> Optional[DialogueOrchestrationResult]:
    """Short-circuit high-certainty dialogue questions with deterministic logic."""
    if pending_clarification:
        return None

    text = (user_input or "").strip()
    has_date_time = _looks_like_date_or_time_question(text)
    has_news = _looks_like_news_question(text)

    if not has_date_time and not has_news:
        return None

    now = _current_local_datetime()
    parts: List[str] = []
    reasoning_parts: List[str] = []

    if has_date_time:
        parts.append(_build_date_time_response(text, now))
        reasoning_parts.append("date/time portion computed deterministically from current local time")

    if has_news:
        parts.append(_build_news_response(text))
        reasoning_parts.append("news portion answered honestly as unsupported without live web access")

    return DialogueOrchestrationResult(
        action="direct_answer",
        response="\n\n".join(parts),
        confidence=0.99 if has_date_time else 0.9,
        reasoning="; ".join(reasoning_parts),
        resolution_source="dialogue_orchestrator_deterministic",
    )


def _should_attempt_llm(llm: Any = None) -> bool:
    if llm is not None:
        return True
    return OPENAI_SDK_AVAILABLE and bool(settings.llm.api_key)


def _build_user_prompt(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Dict[str, Any],
    current_confidence: float,
    pending_clarification: Optional[Dict[str, Any]],
) -> str:
    pending_text = json.dumps(pending_clarification or {}, ensure_ascii=False)
    parameters_text = json.dumps(current_parameters or {}, ensure_ascii=False)
    current_local = _current_local_datetime()
    deterministic_facts = _build_deterministic_dialogue_facts(user_input, current_local)
    normalized_input = normalize_port_mention(user_input)
    multi_step_candidates = _detect_multi_step_candidates(normalized_input)
    parser_hint_intent = current_intent
    parser_hint_confidence = current_confidence
    if len(multi_step_candidates) >= 2 and current_intent != IntentType.MULTI_STEP:
        parser_hint_intent = IntentType.UNKNOWN
        parser_hint_confidence = min(current_confidence, 0.25)
    return (
        f"App name: {settings.app.name}\n"
        f"Connected model: {settings.llm.model}\n"
        f"Current local date/time: {_format_current_local_datetime(current_local)}\n"
        f"Deterministic dialogue facts:\n{deterministic_facts}\n"
        f"Current request: {user_input}\n"
        f"Normalized request hint: {normalized_input}\n"
        f"Current parser guess: {parser_hint_intent.value if isinstance(parser_hint_intent, IntentType) else parser_hint_intent}\n"
        f"Current parameters: {parameters_text}\n"
        f"Current confidence: {parser_hint_confidence}\n"
        f"Pending clarification: {pending_text}\n"
        f"Recent context:\n{_build_context(messages, user_input)}\n"
        "Decide whether to answer directly or continue to tool workflow."
    )


def _fallback_orchestrate_dialogue(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    pending_clarification: Optional[Dict[str, Any]],
) -> DialogueOrchestrationResult:
    text = (user_input or "").strip()
    normalized_text = normalize_port_mention(text)
    lowered = normalized_text.lower()

    if pending_clarification:
        return DialogueOrchestrationResult(
            action="tool_call",
            response="",
            confidence=0.9,
            reasoning="Pending clarification should continue through the tool clarification flow.",
            resolution_source="dialogue_orchestrator_fallback",
        )

    deterministic = _maybe_build_deterministic_dialogue_response(text, pending_clarification)
    if deterministic is not None:
        deterministic.resolution_source = "dialogue_orchestrator_fallback"
        return deterministic

    if any(token in lowered for token in ["what can you do", "help", "capabilities"]) or any(
        token in text for token in ["\u4f60\u80fd\u505a\u4ec0\u4e48", "\u80fd\u505a\u4ec0\u4e48", "\u652f\u6301\u4ec0\u4e48"]
    ):
        return DialogueOrchestrationResult(
            action="direct_answer",
            response=_build_capabilities_response(text),
            confidence=0.88,
            reasoning="Capability/help question does not require live tool execution.",
            resolution_source="dialogue_orchestrator_fallback",
        )

    if any(token in lowered for token in ["which model", "model name", "model version"]) or any(
        token in text for token in ["\u4f60\u662f\u54ea\u4e2a\u6a21\u578b", "\u5927\u6a21\u578b", "\u6a21\u578b\u540d\u79f0", "\u7248\u672c"]
    ):
        return DialogueOrchestrationResult(
            action="direct_answer",
            response=_build_model_response(text),
            confidence=0.92,
            reasoning="Model identity question should be answered directly from configuration.",
            resolution_source="dialogue_orchestrator_fallback",
        )

    if any(token in lowered for token in ["summarize", "summary", "recap"]) or any(
        token in text for token in ["\u603b\u7ed3", "\u6982\u62ec", "\u6c47\u603b", "\u56de\u987e"]
    ):
        return DialogueOrchestrationResult(
            action="direct_answer",
            response=_build_summary_response(text, messages),
            confidence=0.76,
            reasoning="Conversation summary can be produced from message history without tools.",
            resolution_source="dialogue_orchestrator_fallback",
        )

    if re.search(r"\b(gpu|vram|cuda)\b", lowered) or any(
        token in text for token in ["GPU", "VRAM", "\u663e\u5b58"]
    ):
        return DialogueOrchestrationResult(
            action="direct_answer",
            response=_build_gpu_not_supported_response(text),
            confidence=0.78,
            reasoning="GPU monitoring is outside the currently wired tool set.",
            resolution_source="dialogue_orchestrator_fallback",
        )

    port_number = extract_port_reference(normalized_text)
    if current_intent in {IntentType.UNKNOWN, None} and port_number is not None and has_explicit_port_context(normalized_text):
        return DialogueOrchestrationResult(
            action="tool_call",
            response="",
            confidence=0.9,
            reasoning="A concrete port number with explicit port context is specific enough to execute directly.",
            intent=IntentType.PORT_MONITOR,
            parameters={"port": port_number},
            candidate_intent=IntentType.PORT_MONITOR,
            candidate_parameters={"port": port_number},
            resolution_source="dialogue_orchestrator_fallback",
        )

    port_match = re.search(r"(?<!\d)(\d{2,5})(?!\d)", text)
    if current_intent in {IntentType.UNKNOWN, None} and port_match:
        port_number = int(port_match.group(1))
        if any(token in text for token in ["号"]) or text.isdigit() or text.endswith("号"):
            options = [
                {
                    "label": f"检查端口 {port_number} 是否被占用",
                    "intent": IntentType.PORT_MONITOR.value,
                    "parameters": {"port": port_number},
                },
                {
                    "label": f"查看 {port_number} 端口当前监听的服务或进程",
                    "intent": IntentType.PORT_MONITOR.value,
                    "parameters": {"port": port_number},
                },
            ]
            question = (
                f"你是想做哪一种与 {port_number} 相关的检查？\n"
                f"1. {options[0]['label']}\n"
                f"2. {options[1]['label']}"
            )
            return DialogueOrchestrationResult(
                action="clarify",
                response="",
                confidence=0.82,
                reasoning="The request contains a likely port number, but needs one more turn to choose the intended supported check.",
                clarifying_question=question,
                candidate_intent=IntentType.PORT_MONITOR,
                candidate_parameters={"port": port_number},
                clarification_options=options,
                resolution_source="dialogue_orchestrator_fallback",
            )

    if current_intent in {IntentType.UNKNOWN, None}:
        return DialogueOrchestrationResult(
            action="direct_answer",
            response=_build_capabilities_response(text),
            confidence=0.45,
            reasoning="Unknown non-tool request fell back to a safe capability explanation.",
            resolution_source="dialogue_orchestrator_fallback",
        )

    return DialogueOrchestrationResult(
        action="tool_call",
        response="",
        confidence=0.9,
        reasoning="The request appears to need live tool execution.",
        resolution_source="dialogue_orchestrator_fallback",
    )


def _build_multi_step_validation_prompt(
    user_input: str,
    candidate_steps: List[str],
    current_result: DialogueOrchestrationResult,
) -> str:
    """Build a narrow prompt for deciding whether to upgrade to multi_step."""
    if current_result.action == "direct_answer":
        return (
            f"Original request: {user_input}\n"
            f"Candidate steps: {json.dumps(candidate_steps, ensure_ascii=False)}\n"
            f"Current orchestration result: {current_result.model_dump_json()}\n"
            "The current result is invalid if it drops supported live system checks or tells the user to say "
            "'start/continue/confirm execution' later instead of routing those checks now.\n"
            "You must preserve the supported live operations as a tool_call multi_step plan in this turn.\n"
            "If the original request also contains non-tool asks, preserve them in parameters.dialogue_tasks.\n"
            "Do not answer the user directly here. Return only the corrected tool plan."
        )
    return (
        f"Original request: {user_input}\n"
        f"Candidate steps: {json.dumps(candidate_steps, ensure_ascii=False)}\n"
        f"Current orchestration result: {current_result.model_dump_json()}\n"
        "Decide whether this should stay as-is or be upgraded to a multi_step plan with optional dialogue_tasks."
    )


def _maybe_upgrade_to_multi_step(
    user_input: str,
    candidate_steps: List[str],
    current_result: DialogueOrchestrationResult,
    llm: Any = None,
) -> DialogueOrchestrationResult:
    """Use a second narrow LLM decision to upgrade ambiguous single-tool plans to multi_step."""
    should_reconsider = len(candidate_steps) >= 2 or (
        bool(candidate_steps) and current_result.action == "direct_answer"
    )
    if not should_reconsider:
        return current_result
    if current_result.action == "tool_call" and current_result.intent == IntentType.MULTI_STEP:
        return current_result
    if not _should_attempt_llm(llm):
        return current_result

    prompt = _build_multi_step_validation_prompt(user_input, candidate_steps, current_result)
    try:
        if llm is not None and hasattr(llm, "invoke"):
            raw = llm.invoke(prompt)
            data = _parse_json_output(raw if isinstance(raw, str) else str(raw))
        else:
            data = _run_model_json(MULTI_STEP_VALIDATION_PROMPT, prompt)
        result = DialogueOrchestrationResult.model_validate(data)
        if result.action == "tool_call" and result.intent == IntentType.MULTI_STEP:
            result.resolution_source = "dialogue_orchestrator_multistep_llm"
            return result
    except Exception as exc:
        logger.warning("Multi-step validation fell back to first orchestration result: %s", exc)

    return current_result


async def _maybe_upgrade_to_multi_step_async(
    user_input: str,
    candidate_steps: List[str],
    current_result: DialogueOrchestrationResult,
    llm: Any = None,
) -> DialogueOrchestrationResult:
    """Async version of _maybe_upgrade_to_multi_step."""
    should_reconsider = len(candidate_steps) >= 2 or (
        bool(candidate_steps) and current_result.action == "direct_answer"
    )
    if not should_reconsider:
        return current_result
    if current_result.action == "tool_call" and current_result.intent == IntentType.MULTI_STEP:
        return current_result
    if not _should_attempt_llm(llm):
        return current_result

    prompt = _build_multi_step_validation_prompt(user_input, candidate_steps, current_result)
    try:
        if llm is not None:
            if hasattr(llm, "ainvoke"):
                raw = await llm.ainvoke(prompt)
            elif hasattr(llm, "invoke"):
                raw = llm.invoke(prompt)
            else:
                raw = ""
            data = _parse_json_output(raw if isinstance(raw, str) else str(raw))
        else:
            data = await _arun_model_json(MULTI_STEP_VALIDATION_PROMPT, prompt)
        result = DialogueOrchestrationResult.model_validate(data)
        if result.action == "tool_call" and result.intent == IntentType.MULTI_STEP:
            result.resolution_source = "dialogue_orchestrator_multistep_llm"
            return result
    except Exception as exc:
        logger.warning("Async multi-step validation fell back to first orchestration result: %s", exc)

    return current_result


def orchestrate_dialogue(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Optional[Dict[str, Any]] = None,
    current_confidence: float = 0.0,
    pending_clarification: Optional[Dict[str, Any]] = None,
    llm: Any = None,
) -> DialogueOrchestrationResult:
    """Decide whether the current turn should be answered directly or routed to tools."""
    current_parameters = current_parameters or {}
    candidate_steps = _detect_multi_step_candidates(user_input)

    if not _should_attempt_llm(llm):
        return _fallback_orchestrate_dialogue(
            user_input=user_input,
            messages=messages,
            current_intent=current_intent,
            pending_clarification=pending_clarification,
        )

    prompt = _build_user_prompt(
        user_input=user_input,
        messages=messages,
        current_intent=current_intent,
        current_parameters=current_parameters,
        current_confidence=current_confidence,
        pending_clarification=pending_clarification,
    )

    try:
        if llm is not None and hasattr(llm, "invoke"):
            raw = llm.invoke(prompt)
            data = _parse_json_output(raw if isinstance(raw, str) else str(raw))
        else:
            data = _run_model_json(DIALOGUE_SYSTEM_PROMPT, prompt)
        result = DialogueOrchestrationResult.model_validate(data)
        if result.action == "direct_answer" and not result.response:
            raise ValueError("direct_answer requires a response")
        result.resolution_source = "dialogue_orchestrator_llm"
        result = _maybe_upgrade_to_multi_step(user_input, candidate_steps, result, llm=llm)
        return result
    except Exception as exc:
        logger.warning("Dialogue orchestration fell back to local rules: %s", exc)
        return _fallback_orchestrate_dialogue(
            user_input=user_input,
            messages=messages,
            current_intent=current_intent,
            pending_clarification=pending_clarification,
        )


async def orchestrate_dialogue_async(
    user_input: str,
    messages: Optional[List[BaseMessage]],
    current_intent: IntentType,
    current_parameters: Optional[Dict[str, Any]] = None,
    current_confidence: float = 0.0,
    pending_clarification: Optional[Dict[str, Any]] = None,
    llm: Any = None,
) -> DialogueOrchestrationResult:
    """Async version of orchestrate_dialogue."""
    current_parameters = current_parameters or {}
    candidate_steps = _detect_multi_step_candidates(user_input)

    if not _should_attempt_llm(llm):
        return _fallback_orchestrate_dialogue(
            user_input=user_input,
            messages=messages,
            current_intent=current_intent,
            pending_clarification=pending_clarification,
        )

    prompt = _build_user_prompt(
        user_input=user_input,
        messages=messages,
        current_intent=current_intent,
        current_parameters=current_parameters,
        current_confidence=current_confidence,
        pending_clarification=pending_clarification,
    )

    try:
        if llm is not None:
            if hasattr(llm, "ainvoke"):
                raw = await llm.ainvoke(prompt)
            elif hasattr(llm, "invoke"):
                raw = llm.invoke(prompt)
            else:
                raw = ""
            data = _parse_json_output(raw if isinstance(raw, str) else str(raw))
        else:
            data = await _arun_model_json(DIALOGUE_SYSTEM_PROMPT, prompt)
        result = DialogueOrchestrationResult.model_validate(data)
        if result.action == "direct_answer" and not result.response:
            raise ValueError("direct_answer requires a response")
        result.resolution_source = "dialogue_orchestrator_llm"
        result = await _maybe_upgrade_to_multi_step_async(user_input, candidate_steps, result, llm=llm)
        return result
    except Exception as exc:
        logger.warning("Async dialogue orchestration fell back to local rules: %s", exc)
        return _fallback_orchestrate_dialogue(
            user_input=user_input,
            messages=messages,
            current_intent=current_intent,
            pending_clarification=pending_clarification,
        )


__all__ = [
    "DialogueOrchestrationResult",
    "orchestrate_dialogue",
    "orchestrate_dialogue_async",
]
