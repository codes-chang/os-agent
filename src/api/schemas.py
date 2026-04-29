"""Pydantic models for API requests and responses."""

from datetime import datetime
from typing import List, Dict, Any, Optional
from enum import Enum

from pydantic import BaseModel, Field


class RiskLevelEnum(str, Enum):
    """Risk classification levels for API responses."""

    UNKNOWN = "UNKNOWN"
    SAFE = "SAFE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""

    message: str = Field(..., description="User message to process")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    server_info: Optional["ServerInfo"] = Field(None, description="Target server information")


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""

    response: str = Field(..., description="Agent's natural language response")
    intent: Optional[str] = Field(None, description="Detected intent type")
    intent_confidence: float = Field(0.0, description="Confidence score for the detected intent")
    intent_reasoning: str = Field("", description="Reasoning from the latest intent resolution step")
    risk_level: RiskLevelEnum = Field(..., description="Risk level of the operation")
    confirmation_required: bool = Field(False, description="Whether confirmation was needed")
    needs_clarification: bool = Field(False, description="Whether the agent needs clarification before executing")
    clarifying_question: Optional[str] = Field(None, description="Follow-up question for ambiguous requests")
    resolution_source: str = Field("intent_parser", description="Which layer resolved the current intent")
    tool_results: Optional[List["ToolExecution"]] = Field(None, description="Executed tools")
    session_id: str = Field(..., description="Session ID for this conversation")
    audit_log_id: Optional[str] = Field(None, description="Audit log entry ID")


class ConfirmationRequest(BaseModel):
    """Request model for confirming an operation."""

    session_id: str = Field(..., description="Session ID for the operation to confirm")
    confirmed: bool = Field(..., description="Whether user confirms the operation")


class ConfirmationResponse(BaseModel):
    """Response model for confirmation endpoint."""

    success: bool = Field(..., description="Whether confirmation was processed")
    message: str = Field(..., description="Status message")
    execution_started: bool = Field(False, description="Whether execution was started")


class ToolExecution(BaseModel):
    """Model for tool execution result."""

    tool_name: str = Field(..., description="Name of the tool that was executed")
    command: str = Field(..., description="Command that was executed")
    success: bool = Field(..., description="Whether the tool execution was successful")
    exit_code: int = Field(..., description="Exit code from the command")
    stdout: str = Field(..., description="Standard output from the command")
    stderr: str = Field(..., description="Standard error from the command")
    duration_ms: int = Field(..., description="Execution duration in milliseconds")


class AuditLogEntry(BaseModel):
    """Model for audit log entries."""

    id: str = Field(..., description="Unique identifier for the log entry")
    session_id: str = Field(..., description="Session ID for this operation")
    timestamp: datetime = Field(..., description="When the operation occurred")
    user_message: str = Field(..., description="Original user request")
    intent: str = Field(..., description="Detected intent type")
    risk_level: RiskLevelEnum = Field(..., description="Assigned risk level")
    execution_plan: List[Dict[str, Any]] = Field(default_factory=list, description="Execution plan")
    tool_executions: List[ToolExecution] = Field(default_factory=list, description="Executed tools")
    confirmation_required: bool = Field(False, description="Whether confirmation was required")
    user_confirmed: bool = Field(False, description="Whether user confirmed")
    error: Optional[str] = Field(None, description="Any error that occurred")


class ServerInfo(BaseModel):
    """Model for server connection information."""

    hostname: str = Field(..., description="Server hostname or IP address")
    port: int = Field(22, description="SSH port")
    username: str = Field(..., description="SSH username")
    name: Optional[str] = Field(None, description="Friendly name for the server")
    password: Optional[str] = Field(None, description="SSH password (not recommended)")
    ssh_key_path: Optional[str] = Field(None, description="Path to SSH private key")


class VoiceTranscriptionRequest(BaseModel):
    """Request model for voice transcription."""

    audio_data: bytes = Field(..., description="Audio data as bytes")
    language: Optional[str] = Field("en", description="Language code for transcription")


class VoiceTranscriptionResponse(BaseModel):
    """Response model for voice transcription."""

    text: str = Field(..., description="Transcribed text")
    confidence: float = Field(..., description="Confidence score of transcription")
    language: str = Field(..., description="Detected or specified language")


# Update forward references
ChatRequest.model_rebuild()
ChatResponse.model_rebuild()
