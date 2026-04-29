"""Tests for API schemas."""

import pytest
from datetime import datetime

from src.api.schemas import (
    RiskLevelEnum,
    ChatRequest,
    ChatResponse,
    ConfirmationRequest,
    ConfirmationResponse,
    ToolExecution,
    AuditLogEntry,
    ServerInfo,
    VoiceTranscriptionRequest,
    VoiceTranscriptionResponse,
)


def test_risk_level_enum_values():
    """Test that all risk level enum values are defined."""
    assert RiskLevelEnum.UNKNOWN == "UNKNOWN"
    assert RiskLevelEnum.SAFE == "SAFE"
    assert RiskLevelEnum.LOW == "LOW"
    assert RiskLevelEnum.MEDIUM == "MEDIUM"
    assert RiskLevelEnum.HIGH == "HIGH"
    assert RiskLevelEnum.CRITICAL == "CRITICAL"


def test_chat_request_validation():
    """Test ChatRequest model validation."""
    req = ChatRequest(message="Check disk usage")
    assert req.message == "Check disk usage"
    assert req.session_id is None
    assert req.server_info is None

    req_with_session = ChatRequest(
        message="List files", session_id="test-session-123"
    )
    assert req_with_session.session_id == "test-session-123"


def test_chat_request_with_server_info():
    """Test ChatRequest with server information."""
    server = ServerInfo(
        hostname="example.com", port=22, username="admin", ssh_key_path="/path/to/key"
    )
    req = ChatRequest(message="Check disk", server_info=server)
    assert req.server_info.hostname == "example.com"
    assert req.server_info.port == 22


def test_chat_response_validation():
    """Test ChatResponse model validation."""
    resp = ChatResponse(
        response="Disk usage is at 80%",
        intent="disk_monitor",
        risk_level=RiskLevelEnum.SAFE,
        confirmation_required=False,
        session_id="session-123",
    )
    assert resp.response == "Disk usage is at 80%"
    assert resp.intent == "disk_monitor"
    assert resp.intent_confidence == 0.0
    assert resp.intent_reasoning == ""
    assert resp.risk_level == RiskLevelEnum.SAFE
    assert resp.confirmation_required is False
    assert resp.needs_clarification is False
    assert resp.clarifying_question is None
    assert resp.resolution_source == "intent_parser"
    assert resp.session_id == "session-123"
    assert resp.audit_log_id is None


def test_confirmation_request_validation():
    """Test ConfirmationRequest model validation."""
    req = ConfirmationRequest(session_id="session-123", confirmed=True)
    assert req.session_id == "session-123"
    assert req.confirmed is True


def test_confirmation_response_validation():
    """Test ConfirmationResponse model validation."""
    resp = ConfirmationResponse(
        success=True, message="Operation confirmed", execution_started=True
    )
    assert resp.success is True
    assert resp.message == "Operation confirmed"
    assert resp.execution_started is True


def test_tool_execution_validation():
    """Test ToolExecution model validation."""
    tool = ToolExecution(
        tool_name="ssh_command",
        command="df -h",
        success=True,
        exit_code=0,
        stdout="Filesystem Size Used Avail Use%",
        stderr="",
        duration_ms=150,
    )
    assert tool.tool_name == "ssh_command"
    assert tool.command == "df -h"
    assert tool.success is True
    assert tool.exit_code == 0
    assert tool.duration_ms == 150


def test_audit_log_entry_validation():
    """Test AuditLogEntry model validation."""
    entry = AuditLogEntry(
        id="log-123",
        session_id="session-456",
        timestamp=datetime.now(),
        user_message="Check disk usage",
        intent="disk_monitor",
        risk_level=RiskLevelEnum.SAFE,
        execution_plan=[],
        tool_executions=[],
        confirmation_required=False,
        user_confirmed=True,
    )
    assert entry.id == "log-123"
    assert entry.session_id == "session-456"
    assert entry.intent == "disk_monitor"
    assert entry.risk_level == RiskLevelEnum.SAFE
    assert entry.confirmation_required is False
    assert entry.user_confirmed is True
    assert entry.error is None


def test_server_info_validation():
    """Test ServerInfo model validation."""
    # With password
    server1 = ServerInfo(hostname="example.com", port=2222, username="user", password="pass")
    assert server1.hostname == "example.com"
    assert server1.port == 2222
    assert server1.password == "pass"
    assert server1.ssh_key_path is None

    # With SSH key
    server2 = ServerInfo(
        hostname="example.com", username="user", ssh_key_path="/home/user/.ssh/id_rsa"
    )
    assert server2.port == 22  # default
    assert server2.ssh_key_path == "/home/user/.ssh/id_rsa"
    assert server2.password is None


def test_voice_transcription_request_validation():
    """Test VoiceTranscriptionRequest model validation."""
    req = VoiceTranscriptionRequest(audio_data=b"fake_audio_data", language="en")
    assert req.audio_data == b"fake_audio_data"
    assert req.language == "en"


def test_voice_transcription_response_validation():
    """Test VoiceTranscriptionResponse model validation."""
    resp = VoiceTranscriptionResponse(
        text="Check disk usage", confidence=0.95, language="en"
    )
    assert resp.text == "Check disk usage"
    assert resp.confidence == 0.95
    assert resp.language == "en"


def test_chat_response_with_tool_results():
    """Test ChatResponse with tool execution results."""
    tools = [
        ToolExecution(
            tool_name="ssh_command",
            command="df -h",
            success=True,
            exit_code=0,
            stdout="output",
            stderr="",
            duration_ms=100,
        )
    ]
    resp = ChatResponse(
        response="Disk checked",
        intent="disk_monitor",
        risk_level=RiskLevelEnum.SAFE,
        confirmation_required=False,
        tool_results=tools,
        session_id="session-123",
        audit_log_id="audit-456",
    )
    assert len(resp.tool_results) == 1
    assert resp.tool_results[0].tool_name == "ssh_command"
    assert resp.resolution_source == "intent_parser"
    assert resp.audit_log_id == "audit-456"
