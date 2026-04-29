"""Tests for dialogue orchestration."""

from datetime import datetime, timezone

import src.chains.dialogue as dialogue_module
import src.chains.tool_response as tool_response_module

from src.chains.dialogue import orchestrate_dialogue, _detect_multi_step_candidates
from src.chains.tool_response import synthesize_tool_response
from src.graph.state import IntentType
from src.utils.compat import HumanMessage, AIMessage


def test_orchestrate_dialogue_uses_model_for_capability_question():
    """Capability questions should be answerable directly by the model path."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Current request" in prompt
            return (
                '{"action":"direct_answer","response":"I can inspect ports and summarize the chat.",'
                '"confidence":0.91,"reasoning":"Capability question."}'
            )

    result = orchestrate_dialogue(
        user_input="What can you do?",
        messages=[HumanMessage(content="What can you do?")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
        llm=MockLLM(),
    )

    assert result.action == "direct_answer"
    assert "summarize" in result.response
    assert result.resolution_source == "dialogue_orchestrator_llm"


def test_orchestrate_dialogue_includes_current_datetime_in_model_prompt():
    """General prompts should pass explicit current local datetime to the model."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Current local date/time:" in prompt
            return (
                '{"action":"direct_answer","response":"25 days from now is 2026-05-16 (Saturday).",'
                '"confidence":0.95,"reasoning":"Date math question using provided local time."}'
            )

    result = orchestrate_dialogue(
        user_input="what can you do",
        messages=[HumanMessage(content="what can you do")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
        llm=MockLLM(),
    )

    assert result.action == "direct_answer"
    assert "2026-05-16" in result.response
    assert result.resolution_source == "dialogue_orchestrator_llm"


def test_orchestrate_dialogue_fallback_answers_model_question(monkeypatch):
    """Without an SDK-backed model, meta questions should still be answered directly."""
    monkeypatch.setattr(dialogue_module, "OPENAI_SDK_AVAILABLE", False)

    result = orchestrate_dialogue(
        user_input="\u4f60\u662f\u54ea\u4e2a\u6a21\u578b",
        messages=[HumanMessage(content="\u4f60\u662f\u54ea\u4e2a\u6a21\u578b")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
    )

    assert result.action == "direct_answer"
    assert dialogue_module.settings.llm.model in result.response
    assert result.resolution_source == "dialogue_orchestrator_fallback"


def test_orchestrate_dialogue_fallback_answers_relative_date_question(monkeypatch):
    """Relative-day questions should produce an exact calendar answer from local time context."""
    monkeypatch.setattr(dialogue_module, "OPENAI_SDK_AVAILABLE", False)
    monkeypatch.setattr(
        dialogue_module,
        "_current_local_datetime",
        lambda: datetime(2026, 4, 21, 22, 45, 0, tzinfo=timezone.utc),
    )

    result = orchestrate_dialogue(
        user_input="\u6211\u60f3\u77e5\u905325\u5929\u540e\u662f\u4ec0\u4e48\u65e5\u5b50",
        messages=[HumanMessage(content="\u6211\u60f3\u77e5\u905325\u5929\u540e\u662f\u4ec0\u4e48\u65e5\u5b50")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
    )

    assert result.action == "direct_answer"
    assert "2026-05-16" in result.response
    assert "\u661f\u671f\u516d" in result.response
    assert result.resolution_source == "dialogue_orchestrator_fallback"


def test_orchestrate_dialogue_passes_deterministic_facts_to_llm(monkeypatch):
    """Mixed date/news questions should still go through the LLM with deterministic facts."""
    monkeypatch.setattr(
        dialogue_module,
        "_current_local_datetime",
        lambda: datetime(2026, 4, 21, 22, 52, 0, tzinfo=timezone.utc),
    )

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Deterministic dialogue facts:" in prompt
            assert "Today is 2026-04-21 (Tuesday)." in prompt
            assert "Live news access is unavailable" in prompt
            return (
                '{"action":"direct_answer",'
                '"response":"今天是2026-04-21，星期二。关于最近新闻：当前项目还没有接入联网新闻检索能力。",'
                '"confidence":0.97,'
                '"reasoning":"Used deterministic date facts and honest news limitation."}'
            )

    result = orchestrate_dialogue(
        user_input="\u4eca\u5929\u661f\u671f\u51e0\uff0c\u6700\u8fd1\u6709\u4ec0\u4e48\u65b0\u95fb",
        messages=[HumanMessage(content="\u4eca\u5929\u661f\u671f\u51e0\uff0c\u6700\u8fd1\u6709\u4ec0\u4e48\u65b0\u95fb")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
        llm=MockLLM(),
    )

    assert result.action == "direct_answer"
    assert "\u661f\u671f\u4e8c" in result.response
    assert "\u65b0\u95fb" in result.response
    assert result.resolution_source == "dialogue_orchestrator_llm"


def test_orchestrate_dialogue_passes_month_day_assumption_to_llm(monkeypatch):
    """Month-day questions without a year should still go through the LLM with an explicit assumption."""
    monkeypatch.setattr(
        dialogue_module,
        "_current_local_datetime",
        lambda: datetime(2026, 4, 21, 22, 57, 0, tzinfo=timezone.utc),
    )

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Using the current-year assumption, 2026-03-01 is Sunday." in prompt
            return (
                '{"action":"direct_answer",'
                '"response":"如果你指的是2026年3月1日，那天是星期日。我可以帮你查看端口、进程、磁盘、环境信息等。",'
                '"confidence":0.98,'
                '"reasoning":"Used the provided current-year weekday fact for the month-day question."}'
            )

    result = orchestrate_dialogue(
        user_input="\u0033\u6708\u0031\u65e5\u662f\u661f\u671f\u51e0\uff1f\u4f60\u80fd\u4e3a\u6211\u505a\u4ec0\u4e48\uff1f",
        messages=[HumanMessage(content="\u0033\u6708\u0031\u65e5\u662f\u661f\u671f\u51e0\uff1f\u4f60\u80fd\u4e3a\u6211\u505a\u4ec0\u4e48\uff1f")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
        llm=MockLLM(),
    )

    assert result.action == "direct_answer"
    assert "2026年3月1日" in result.response
    assert "\u661f\u671f\u65e5" in result.response
    assert result.resolution_source == "dialogue_orchestrator_llm"


def test_orchestrate_dialogue_returns_tool_call_for_supported_live_check(monkeypatch):
    """Supported live system checks should continue to the tool workflow."""
    monkeypatch.setattr(dialogue_module, "OPENAI_SDK_AVAILABLE", False)

    result = orchestrate_dialogue(
        user_input="\u68c0\u67e58000\u53f7\u7aef\u53e3",
        messages=[
            HumanMessage(content="\u68c0\u67e58000\u53f7\u7aef\u53e3"),
            AIMessage(content="\u7aef\u53e3\u7ed3\u679c"),
        ],
        current_intent=IntentType.PORT_MONITOR,
        current_parameters={"port": 8000},
        current_confidence=0.9,
    )

    assert result.action == "tool_call"
    assert result.response == ""
    assert result.resolution_source == "dialogue_orchestrator_fallback"


def test_orchestrate_dialogue_fallback_normalizes_spaced_port_digits(monkeypatch):
    """Explicit port phrases should go straight to tool_call instead of option lists."""
    monkeypatch.setattr(dialogue_module, "OPENAI_SDK_AVAILABLE", False)

    result = orchestrate_dialogue(
        user_input="端口80 0 0",
        messages=[HumanMessage(content="端口80 0 0")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.2,
    )

    assert result.action == "tool_call"
    assert result.intent == IntentType.PORT_MONITOR
    assert result.parameters == {"port": 8000}
    assert result.clarifying_question is None


def test_orchestrate_dialogue_can_return_multi_step_plan():
    """Compound operational requests should be decomposed into a multi-step tool plan."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Current request" in prompt
            assert "Potential multi-step supported operations detected" in prompt
            assert "Current parser guess: unknown" in prompt
            return (
                '{"action":"tool_call",'
                '"response":"",'
                '"confidence":0.96,'
                '"reasoning":"The user asked for multiple supported operations in one turn.",'
                '"intent":"multi_step",'
                '"parameters":{"steps":["check port 8000","show running processes","show current system environment"]}}'
            )

    result = orchestrate_dialogue(
        user_input="check port 8000 and show running processes and tell me the time",
        messages=[HumanMessage(content="check port 8000 and show running processes and tell me the time")],
        current_intent=IntentType.PORT_MONITOR,
        current_parameters={"port": 8000},
        current_confidence=0.7,
        llm=MockLLM(),
    )

    assert result.action == "tool_call"
    assert result.intent == IntentType.MULTI_STEP
    assert result.parameters["steps"][0] == "check port 8000"
    assert result.parameters["steps"][2] == "show current system environment"
    assert result.resolution_source == "dialogue_orchestrator_llm"


def test_detect_multi_step_candidates_preserves_request_order():
    """Candidate tool steps should follow the order they appear in the user's request."""

    candidates = _detect_multi_step_candidates(
        "时间是什么时候。告诉我你是谁检查8000号端口"
    )

    assert candidates == [
        "show current system environment",
        "check port 8000",
    ]


def test_orchestrate_dialogue_can_upgrade_mixed_request_to_multi_step_with_dialogue_tasks():
    """Mixed tool + dialogue requests should preserve both parts in one AI plan."""

    class MockLLM:
        def __init__(self):
            self.calls = 0

        def invoke(self, prompt: str) -> str:
            self.calls += 1
            if self.calls == 1:
                assert "Current request" in prompt
                return (
                    '{"action":"direct_answer",'
                    '"response":"I am OS Agent.",'
                    '"confidence":0.62,'
                    '"reasoning":"Answered the assistant-identity part but missed the tool checks."}'
                )

            assert "Candidate steps" in prompt
            return (
                '{"action":"tool_call",'
                '"response":"",'
                '"confidence":0.95,'
                '"reasoning":"The request mixes supported live checks with direct dialogue asks, so it should be preserved as one multi-step plan.",'
                '"intent":"multi_step",'
                '"parameters":{"steps":["check port 8000","show running processes","show current system environment"],'
                '"dialogue_tasks":[{"request":"tell me who you are","goal":"assistant_identity"},{"request":"I feel sad, what should I do?","goal":"emotional_support"}]}}'
            )

    result = orchestrate_dialogue(
        user_input="check port 8000, show running processes, tell me the time, tell me who you are, and I feel sad",
        messages=[HumanMessage(content="check port 8000, show running processes, tell me the time, tell me who you are, and I feel sad")],
        current_intent=IntentType.UNKNOWN,
        current_parameters={},
        current_confidence=0.1,
        llm=MockLLM(),
    )

    assert result.action == "tool_call"
    assert result.intent == IntentType.MULTI_STEP
    assert result.parameters["steps"][1] == "show running processes"
    assert result.parameters["dialogue_tasks"][0]["goal"] == "assistant_identity"
    assert result.parameters["dialogue_tasks"][1]["goal"] == "emotional_support"
    assert result.resolution_source == "dialogue_orchestrator_multistep_llm"


def test_synthesize_tool_response_uses_llm_for_multi_step():
    """Tool results should be synthesized by the model into one integrated reply."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Structured tool results" in prompt
            assert "check port 8000" in prompt
            return (
                '{"response":"端口 8000 当前空闲。当前列出了 8 个运行中的进程。系统时间是 2026-04-22 00:12:34 CST。",'
                '"confidence":0.93,'
                '"reasoning":"Combined three tool outputs into one grounded Chinese summary."}'
            )

    result = synthesize_tool_response(
        user_input="检查8000号端口，告诉我现在的进程有哪些，时间是什么时候",
        intent=IntentType.MULTI_STEP,
        parameters={
            "steps": [
                "check port 8000",
                "show running processes",
                "show current system environment",
            ]
        },
        tool_results=[
            {"step": 1, "request": "check port 8000", "success": True, "_raw": {"summary": "Port 8000 is free."}},
            {"step": 2, "request": "show running processes", "success": True, "_raw": {"processes": [{"pid": 1}]}},
            {
                "step": 3,
                "request": "show current system environment",
                "success": True,
                "_raw": {"environment": {"current_time": "2026-04-22 00:12:34 CST"}},
            },
        ],
        risk_level=tool_response_module.RiskLevel.SAFE,
        messages=[HumanMessage(content="检查8000号端口，告诉我现在的进程有哪些，时间是什么时候")],
        llm=MockLLM(),
    )

    assert "端口 8000" in result.response
    assert "系统时间" in result.response
    assert result.resolution_source == "tool_response_synthesizer_llm"


def test_synthesize_tool_response_adds_process_detail_guidance_when_user_asks_which_processes():
    """Process-list questions should force the prompt to preserve explicit process names."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Required detail guidance:" in prompt
            assert "Process commands to mention explicitly" in prompt
            assert "/sbin/init" in prompt
            assert "/usr/lib/systemd/systemd-journald" in prompt
            return (
                '{"response":"当前运行的进程包括 /sbin/init、/usr/lib/systemd/systemd-journald。",'
                '"confidence":0.94,'
                '"reasoning":"Preserved explicit process names because the user asked which processes are running."}'
            )

    result = synthesize_tool_response(
        user_input="告诉我现在的进程有哪些",
        intent=IntentType.MULTI_STEP,
        parameters={"steps": ["show running processes"]},
        tool_results=[
            {
                "step": 1,
                "request": "show running processes",
                "success": True,
                "_raw": {
                    "processes": [
                        {"pid": 1, "command": "/sbin/init"},
                        {"pid": 42, "command": "/usr/lib/systemd/systemd-journald"},
                    ]
                },
            }
        ],
        risk_level=tool_response_module.RiskLevel.SAFE,
        messages=[HumanMessage(content="告诉我现在的进程有哪些")],
        llm=MockLLM(),
    )

    assert "/sbin/init" in result.response
    assert "journald" in result.response
    assert result.resolution_source == "tool_response_synthesizer_llm"


def test_synthesize_tool_response_prompt_is_current_turn_only():
    """Previous-turn emotional context should not be reintroduced during result synthesis."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Current-turn scope:" in prompt
            assert "Ordering rule:" in prompt
            assert "我很难过" not in prompt
            return (
                '{"response":"系统时间为 2026-04-22 10:01:58 CST。我是 OS Agent。端口 8000 当前空闲。",'
                '"confidence":0.95,'
                '"reasoning":"Answered only the current-turn asks in current-turn order."}'
            )

    result = synthesize_tool_response(
        user_input="时间是什么时候。告诉我你是谁检查8000号端口",
        intent=IntentType.MULTI_STEP,
        parameters={
            "steps": [
                "show current system environment",
                "check port 8000",
            ],
            "dialogue_tasks": [
                {"request": "tell me who you are", "goal": "assistant_identity"},
            ],
        },
        tool_results=[
            {
                "step": 1,
                "request": "show current system environment",
                "success": True,
                "_raw": {"environment": {"current_time": "2026-04-22 10:01:58 CST"}},
            },
            {"step": 2, "request": "check port 8000", "success": True, "_raw": {"summary": "Port 8000 is free."}},
        ],
        risk_level=tool_response_module.RiskLevel.SAFE,
        messages=[
            HumanMessage(content="检查8000号端口，告诉我现在的进程有哪些，时间是什么时候。告诉我你是谁。我很难过，现在怎么办"),
            AIMessage(content="上一轮回复"),
            HumanMessage(content="时间是什么时候。告诉我你是谁检查8000号端口"),
        ],
        llm=MockLLM(),
    )

    assert "我是 OS Agent" in result.response
    assert "端口 8000" in result.response
    assert "很难过" not in result.response
    assert result.resolution_source == "tool_response_synthesizer_llm"


def test_synthesize_tool_response_repairs_missing_process_names():
    """If the first synthesis omits required process names, the repair path should add them back."""

    class MockLLM:
        def __init__(self):
            self.calls = 0

        def invoke(self, prompt: str) -> str:
            self.calls += 1
            if self.calls == 1:
                assert "Process commands to mention explicitly" in prompt
                return (
                    '{"response":"系统中当前共运行着 2 个进程，包含核心系统服务。",'
                    '"confidence":0.90,'
                    '"reasoning":"Initial summary was concise but omitted exact names."}'
                )

            assert "Required named items" in prompt
            return (
                '{"response":"系统中当前共运行着 2 个进程：/sbin/init、/usr/lib/systemd/systemd-journald。",'
                '"confidence":0.96,'
                '"reasoning":"Repaired the draft to include the required explicit process names."}'
            )

    result = synthesize_tool_response(
        user_input="告诉我现在的进程有哪些",
        intent=IntentType.MULTI_STEP,
        parameters={"steps": ["show running processes"]},
        tool_results=[
            {
                "step": 1,
                "request": "show running processes",
                "success": True,
                "_raw": {
                    "processes": [
                        {"pid": 1, "command": "/sbin/init"},
                        {"pid": 42, "command": "/usr/lib/systemd/systemd-journald"},
                    ]
                },
            }
        ],
        risk_level=tool_response_module.RiskLevel.SAFE,
        messages=[HumanMessage(content="告诉我现在的进程有哪些")],
        llm=MockLLM(),
    )

    assert "/sbin/init" in result.response
    assert "/usr/lib/systemd/systemd-journald" in result.response
    assert result.resolution_source == "tool_response_synthesizer_repair_llm"


def test_synthesize_tool_response_can_include_dialogue_tasks():
    """The synthesis layer should integrate non-tool dialogue asks with tool-grounded results."""

    class MockLLM:
        def invoke(self, prompt: str) -> str:
            assert "Dialogue tasks:" in prompt
            assert "assistant_identity" in prompt
            assert "emotional_support" in prompt
            return (
                '{"response":"端口 8000 当前空闲，当前时间是 2026-04-22 02:12:47 CST。'
                '我是 OS Agent，由 qwen-plus 驱动。你现在很难过的话，可以先找一个信任的人聊聊，也可以让我继续陪你把系统问题查清楚。",'
                '"confidence":0.95,'
                '"reasoning":"Integrated grounded tool output with the preserved dialogue tasks."}'
            )

    result = synthesize_tool_response(
        user_input="检查8000号端口，告诉我时间。告诉我你是谁。我很难过，现在怎么办",
        intent=IntentType.MULTI_STEP,
        parameters={
            "steps": [
                "check port 8000",
                "show current system environment",
            ],
            "dialogue_tasks": [
                {"request": "tell me who you are", "goal": "assistant_identity"},
                {"request": "I feel sad, what should I do?", "goal": "emotional_support"},
            ],
        },
        tool_results=[
            {"step": 1, "request": "check port 8000", "success": True, "_raw": {"summary": "Port 8000 is free."}},
            {
                "step": 2,
                "request": "show current system environment",
                "success": True,
                "_raw": {"environment": {"current_time": "2026-04-22 02:12:47 CST"}},
            },
        ],
        risk_level=tool_response_module.RiskLevel.SAFE,
        messages=[HumanMessage(content="检查8000号端口，告诉我时间。告诉我你是谁。我很难过，现在怎么办")],
        llm=MockLLM(),
    )

    assert "我是 OS Agent" in result.response
    assert "很难过" in result.response
    assert result.resolution_source == "tool_response_synthesizer_llm"
