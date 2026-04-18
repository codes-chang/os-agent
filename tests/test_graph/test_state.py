"""Tests for core graph state models."""

import pytest

from src.graph.state import AgentState, RiskLevel, IntentType


def test_agent_state_initialization():
    """Test that AgentState can be initialized with default values."""
    state = AgentState(
        messages=[],
        intent=None,
        intent_parameters={},
        risk_level=RiskLevel.UNKNOWN,
        risk_reasoning="",
        confirmation_required=False,
        user_confirmed=False,
        execution_plan=[],
        current_step=0,
        tool_results=[],
        final_response=None,
        error=None,
        session_id="test-session",
        start_time="2024-01-01T00:00:00",
    )
    assert state["messages"] == []
    assert state["intent"] is None
    assert state["risk_level"] == RiskLevel.UNKNOWN


def test_risk_level_ordering():
    """Test that risk levels can be compared."""
    assert RiskLevel.CRITICAL > RiskLevel.HIGH
    assert RiskLevel.SAFE < RiskLevel.MEDIUM
    assert RiskLevel.LOW < RiskLevel.HIGH
    assert RiskLevel.MEDIUM < RiskLevel.CRITICAL


def test_intent_type_values():
    """Test that all intent types are defined."""
    assert IntentType.DISK_MONITOR == "disk_monitor"
    assert IntentType.FILE_SEARCH == "file_search"
    assert IntentType.PROCESS_MONITOR == "process_monitor"
    assert IntentType.PORT_MONITOR == "port_monitor"
    assert IntentType.USER_CREATE == "user_create"
    assert IntentType.USER_DELETE == "user_delete"
    assert IntentType.ENVIRONMENT_DETECT == "environment_detect"
    assert IntentType.MULTI_STEP == "multi_step"
    assert IntentType.UNKNOWN == "unknown"


def test_agent_state_with_confirmation():
    """Test state with confirmation required."""
    state = AgentState(
        messages=[],
        risk_level=RiskLevel.MEDIUM,
        confirmation_required=True,
        user_confirmed=False,
    )
    assert state["confirmation_required"] is True
    assert state["user_confirmed"] is False
    assert state["risk_level"] == RiskLevel.MEDIUM


def test_risk_level_all_values():
    """Test that all risk levels are defined."""
    assert RiskLevel.UNKNOWN == "UNKNOWN"
    assert RiskLevel.SAFE == "SAFE"
    assert RiskLevel.LOW == "LOW"
    assert RiskLevel.MEDIUM == "MEDIUM"
    assert RiskLevel.HIGH == "HIGH"
    assert RiskLevel.CRITICAL == "CRITICAL"


def test_risk_level_equality():
    """Test risk level equality."""
    assert RiskLevel.HIGH == RiskLevel.HIGH
    assert RiskLevel.SAFE != RiskLevel.CRITICAL


def test_agent_state_with_intent():
    """Test state with intent and parameters."""
    state = AgentState(
        messages=[],
        intent=IntentType.FILE_SEARCH,
        intent_parameters={"path": "/var/log", "pattern": "*.log"},
    )
    assert state["intent"] == IntentType.FILE_SEARCH
    assert state["intent_parameters"] == {"path": "/var/log", "pattern": "*.log"}


def test_intent_type_equality():
    """Test intent type equality."""
    assert IntentType.USER_CREATE == IntentType.USER_CREATE
    assert IntentType.DISK_MONITOR != IntentType.FILE_SEARCH
