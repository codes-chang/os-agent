"""Tests for ambiguity resolution."""

import src.chains.disambiguation as disambiguation_module

from src.chains.disambiguation import resolve_ambiguity, resolve_clarification
from src.graph.state import IntentType
from src.utils.compat import HumanMessage, AIMessage


def test_resolve_ambiguity_fallback_uses_recent_port_context(monkeypatch):
    """Short numeric follow-ups should reuse recent port context."""
    monkeypatch.setattr(disambiguation_module, "OPENAI_SDK_AVAILABLE", False)
    messages = [
        HumanMessage(content="\u68c0\u67e58000\u53f7\u7aef\u53e3"),
        AIMessage(content="\u7aef\u53e3 8000 \u6ca1\u6709\u88ab\u5360\u7528\u3002"),
        HumanMessage(content="\u68c0\u67e58000"),
    ]

    result = resolve_ambiguity(
        user_input="\u68c0\u67e58000",
        messages=messages,
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.3,
    )

    assert result.intent == IntentType.PORT_MONITOR
    assert result.parameters == {"port": 8000}
    assert result.needs_clarification is False
    assert result.resolution_source == "ambiguity_resolver_fallback"


def test_resolve_ambiguity_fallback_requests_clarification_without_context(monkeypatch):
    """Unknown short numeric commands should ask a question when context is missing."""
    monkeypatch.setattr(disambiguation_module, "OPENAI_SDK_AVAILABLE", False)
    result = resolve_ambiguity(
        user_input="\u68c0\u67e58000",
        messages=[HumanMessage(content="\u68c0\u67e58000")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.3,
    )

    assert result.intent == IntentType.UNKNOWN
    assert result.needs_clarification is True
    assert result.clarifying_question is not None
    assert "8000" in result.clarifying_question
    assert result.candidate_intent == IntentType.PORT_MONITOR
    assert result.candidate_parameters == {"port": 8000}


def test_resolve_ambiguity_fallback_normalizes_spaced_port_digits(monkeypatch):
    """Explicit port wording should resolve directly even when digits are split."""
    monkeypatch.setattr(disambiguation_module, "OPENAI_SDK_AVAILABLE", False)

    result = resolve_ambiguity(
        user_input="端口80 0 0",
        messages=[HumanMessage(content="端口80 0 0")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.2,
    )

    assert result.intent == IntentType.PORT_MONITOR
    assert result.parameters == {"port": 8000}
    assert result.needs_clarification is False


def test_resolve_ambiguity_rechecks_confident_but_suspicious_numeric_parse(monkeypatch):
    """A confident first-pass parse should still be rechecked for short numeric commands."""
    monkeypatch.setattr(disambiguation_module, "OPENAI_SDK_AVAILABLE", False)
    result = resolve_ambiguity(
        user_input="check 8000",
        messages=[HumanMessage(content="check 8000")],
        current_intent=IntentType.DISK_MONITOR,
        current_parameters={"path": "/"},
        current_confidence=0.84,
    )

    assert result.needs_clarification is True
    assert result.intent == IntentType.UNKNOWN


def test_resolve_clarification_uses_model_result_for_confirmation():
    """Clarification replies should resolve with the model-provided intent and parameters."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Latest user reply" in prompt
            return (
                '{"action":"resolve","intent":"port_monitor","parameters":{"port":8000},'
                '"confidence":0.94,"needs_clarification":false,'
                '"clarifying_question":"","reasoning":"The user confirmed the proposed port."}'
            )

    result = resolve_clarification(
        user_input="\u662f\u7684",
        messages=[
            HumanMessage(content="\u68c0\u67e58000"),
            AIMessage(content="\u4f60\u662f\u60f3\u67e5 8000 \u7aef\u53e3 \u5417\uff1f"),
            HumanMessage(content="\u662f\u7684"),
        ],
        pending_clarification={
            "question": "\u4f60\u662f\u60f3\u67e5 8000 \u7aef\u53e3 \u5417\uff1f",
            "candidate_intent": IntentType.PORT_MONITOR.value,
            "candidate_parameters": {"port": 8000},
        },
        llm=MockLLM(),
    )

    assert result.action == "resolve"
    assert result.intent == IntentType.PORT_MONITOR
    assert result.parameters == {"port": 8000}
    assert result.resolution_source == "clarification_resolver_llm"


def test_resolve_clarification_fallback_supports_numbered_option_selection(monkeypatch):
    """Ordinal replies like '第一个' should resolve to the stored clarification option."""
    monkeypatch.setattr(disambiguation_module, "OPENAI_SDK_AVAILABLE", False)

    result = resolve_clarification(
        user_input="第一个",
        messages=[
            HumanMessage(content="8000号"),
            AIMessage(content="1. 检查端口 8000 是否被占用\n2. 查看 8000 端口当前监听的服务或进程"),
            HumanMessage(content="第一个"),
        ],
        pending_clarification={
            "question": "你是想做哪一种与 8000 相关的检查？",
            "candidate_intent": IntentType.PORT_MONITOR.value,
            "candidate_parameters": {"port": 8000},
            "options": [
                {
                    "label": "检查端口 8000 是否被占用",
                    "intent": IntentType.PORT_MONITOR.value,
                    "parameters": {"port": 8000},
                },
                {
                    "label": "查看 8000 端口当前监听的服务或进程",
                    "intent": IntentType.PORT_MONITOR.value,
                    "parameters": {"port": 8000},
                },
            ],
        },
    )

    assert result.action == "resolve"
    assert result.intent == IntentType.PORT_MONITOR
    assert result.parameters == {"port": 8000}
    assert result.resolution_source == "clarification_resolver_fallback"
