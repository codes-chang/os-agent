"""FastAPI application for the OS Agent HTTP API.

This module provides the main FastAPI application with endpoints for:
- Health checks
- Chat interaction with the agent
- WebSocket chat for real-time streaming
- Operation confirmation
- Server management
- Voice transcription
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any, Optional, List
from uuid import uuid4

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, status, Depends, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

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
from src.api.websocket import ConnectionManager, manager as get_manager
from src.graph.agent import run_agent_async
from src.graph.state import RiskLevel, IntentType

logger = logging.getLogger(__name__)


# In-memory storage for pending confirmations and audit logs
pending_confirmations: Dict[str, Dict[str, Any]] = {}
audit_logs: List[Dict[str, Any]] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events."""
    logger.info("OS Agent API starting up...")
    yield
    logger.info("OS Agent API shutting down...")


# Initialize FastAPI app
app = FastAPI(
    title="OS Agent API",
    description="Operating System Intelligent Agent for Linux server management",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check models
class HealthResponse(BaseModel):
    """Health check response model."""

    status: str = Field(..., description="Health status")
    version: str = Field(..., description="API version")
    timestamp: datetime = Field(default_factory=datetime.now, description="Check timestamp")


class ServerCreate(BaseModel):
    """Request model for creating a server connection."""

    hostname: str = Field(..., description="Server hostname or IP")
    port: int = Field(22, description="SSH port")
    username: str = Field(..., description="SSH username")
    password: Optional[str] = Field(None, description="SSH password (not recommended)")
    ssh_key_path: Optional[str] = Field(None, description="Path to SSH private key")
    name: Optional[str] = Field(None, description="Friendly name for the server")


class ServerResponse(BaseModel):
    """Response model for server information."""

    id: str = Field(..., description="Unique server identifier")
    name: str = Field(..., description="Friendly name")
    hostname: str = Field(..., description="Server hostname")
    port: int = Field(..., description="SSH port")
    username: str = Field(..., description="SSH username")
    created_at: datetime = Field(..., description="When the server was added")


# In-memory server storage
servers: Dict[str, ServerInfo] = {}


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check() -> HealthResponse:
    """Health check endpoint.

    Returns the current health status of the API.
    """
    return HealthResponse(status="healthy", version="0.1.0")


@app.post("/api/v1/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(request: ChatRequest) -> ChatResponse:
    """Process a chat message with the agent.

    This endpoint processes natural language requests and returns
    the agent's response along with execution details.

    Args:
        request: Chat request with message and optional session/server info

    Returns:
        Chat response with agent's answer and execution details
    """
    # Generate session ID if not provided
    session_id = request.session_id or str(uuid4())

    try:
        # Extract server info if provided
        server_hostname = None
        server_port = 22
        server_username = None
        server_password = None
        server_ssh_key_path = None

        if request.server_info:
            server_hostname = request.server_info.hostname
            server_port = request.server_info.port
            server_username = request.server_info.username
            server_password = request.server_info.password
            server_ssh_key_path = request.server_info.ssh_key_path

        # Run the agent
        result = await run_agent_async(
            message=request.message,
            session_id=session_id,
            server_hostname=server_hostname,
            server_port=server_port,
            server_username=server_username,
            server_password=server_password,
            server_ssh_key_path=server_ssh_key_path,
            auto_confirm=False,
        )

        # Handle confirmation requirement
        if result.get("confirmation_required") and not result.get("user_confirmed"):
            # Store pending confirmation
            pending_confirmations[session_id] = {
                "result": result,
                "expires_at": datetime.now().timestamp() + 300,  # 5 minutes
            }

        # Convert tool results to ToolExecution models
        tool_results = None
        if result.get("tool_results"):
            tool_results = [
                ToolExecution(
                    tool_name=tr.get("tool_name", "unknown"),
                    command=tr.get("command", ""),
                    success=tr.get("success", False),
                    exit_code=tr.get("exit_code", -1),
                    stdout=tr.get("stdout", ""),
                    stderr=tr.get("stderr", ""),
                    duration_ms=tr.get("duration_ms", 0),
                )
                for tr in result["tool_results"]
            ]

        # Create audit log entry
        audit_log_id = str(uuid4())
        audit_entry = {
            "id": audit_log_id,
            "session_id": session_id,
            "timestamp": datetime.now(),
            "user_message": request.message,
            "intent": result.get("intent", IntentType.UNKNOWN),
            "risk_level": RiskLevelEnum(result.get("risk_level", RiskLevel.UNKNOWN)),
            "execution_plan": result.get("execution_plan", []),
            "tool_executions": [t.model_dump() for t in tool_results] if tool_results else [],
            "confirmation_required": result.get("confirmation_required", False),
            "user_confirmed": result.get("user_confirmed", False),
            "error": result.get("error"),
        }
        audit_logs.append(audit_entry)

        # Map graph state RiskLevel to API RiskLevelEnum
        api_risk_level = RiskLevelEnum(result.get("risk_level", RiskLevel.UNKNOWN))

        return ChatResponse(
            response=result.get("final_response", ""),
            intent=result.get("intent"),
            intent_confidence=result.get("intent_confidence", 0.0),
            intent_reasoning=result.get("intent_reasoning", ""),
            risk_level=api_risk_level,
            confirmation_required=result.get("confirmation_required", False),
            needs_clarification=result.get("needs_clarification", False),
            clarifying_question=result.get("clarifying_question"),
            resolution_source=result.get("resolution_source", "intent_parser"),
            tool_results=tool_results,
            session_id=session_id,
            audit_log_id=audit_log_id,
        )

    except Exception as e:
        logger.error(f"Error processing chat request: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing request: {str(e)}",
        )


@app.post("/api/v1/confirm", response_model=ConfirmationResponse, tags=["Confirmation"])
async def confirm_operation(request: ConfirmationRequest) -> ConfirmationResponse:
    """Confirm or reject a pending operation.

    This endpoint is used to approve or reject operations that require
    user confirmation due to their risk level.

    Args:
        request: Confirmation request with session ID and decision

    Returns:
        Confirmation response with status and execution result
    """
    session_id = request.session_id

    # Check if there's a pending confirmation
    if session_id not in pending_confirmations:
        return ConfirmationResponse(
            success=False,
            message="No pending confirmation for this session",
            execution_started=False,
        )

    # Check if confirmation has expired
    confirmation_data = pending_confirmations[session_id]
    if datetime.now().timestamp() > confirmation_data["expires_at"]:
        del pending_confirmations[session_id]
        return ConfirmationResponse(
            success=False,
            message="Confirmation has expired",
            execution_started=False,
        )

    # Handle user's decision
    if request.confirmed:
        # User confirmed - proceed with execution
        # We'll re-run the agent with auto_confirm=True, which will restore
        # the previous state (including intent, parameters, etc.) and continue
        # Use a special marker message to indicate this is a confirmation continuation
        final_result = await run_agent_async(
            message="__CONFIRMATION_CONTINUE__",
            session_id=session_id,
            auto_confirm=True,
        )

        # Clean up pending confirmation
        if session_id in pending_confirmations:
            del pending_confirmations[session_id]

        # Extract result
        success = True
        tool_results = final_result.get("tool_results", [])
        if tool_results:
            success = all(tr.get("success", True) for tr in tool_results)

        return ConfirmationResponse(
            success=success,
            message=final_result.get("final_response", "Operation completed"),
            execution_started=True,
        )
    else:
        # User rejected
        del pending_confirmations[session_id]
        return ConfirmationResponse(
            success=True,
            message="Operation cancelled by user",
            execution_started=False,
        )


@app.get("/api/v1/servers", response_model=List[ServerResponse], tags=["Servers"])
async def list_servers() -> List[ServerResponse]:
    """List all configured servers.

    Returns a list of all servers that have been configured for
    remote SSH execution.
    """
    return [
        ServerResponse(
            id=server_id,
            name=server.name or server.hostname,
            hostname=server.hostname,
            port=server.port,
            username=server.username,
            created_at=datetime.now(),  # In production, store actual creation time
        )
        for server_id, server in servers.items()
    ]


@app.post("/api/v1/servers", response_model=ServerResponse, tags=["Servers"])
async def create_server(server: ServerCreate) -> ServerResponse:
    """Add a new server configuration.

    Creates a new server configuration for remote execution.

    Args:
        server: Server connection details

    Returns:
        Created server information
    """
    server_id = str(uuid4())

    # Create ServerInfo model
    server_info = ServerInfo(
        hostname=server.hostname,
        port=server.port,
        username=server.username,
        name=server.name,
        password=server.password,
        ssh_key_path=server.ssh_key_path,
    )

    # Store server
    servers[server_id] = server_info

    return ServerResponse(
        id=server_id,
        name=server.name or server.hostname,
        hostname=server.hostname,
        port=server.port,
        username=server.username,
        created_at=datetime.now(),
    )


@app.delete("/api/v1/servers/{server_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Servers"])
async def delete_server(server_id: str) -> None:
    """Delete a server configuration.

    Removes a server from the configured servers list.

    Args:
        server_id: Unique identifier of the server to delete
    """
    if server_id not in servers:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Server {server_id} not found",
        )

    del servers[server_id]


@app.post("/api/v1/voice/transcribe", response_model=VoiceTranscriptionResponse, tags=["Voice"])
async def transcribe_voice(
    audio_data: UploadFile = File(..., description="Audio file to transcribe"),
    language: str = Form("zh", description="Language code for transcription")
) -> VoiceTranscriptionResponse:
    """Transcribe audio input to text using Baidu Speech Recognition.

    This endpoint accepts audio file upload (multipart/form-data) and returns transcribed text.

    Args:
        audio_data: Uploaded audio file
        language: Language code (zh for Chinese, en for English, default: zh)

    Returns:
        Transcribed text with confidence score
    """
    from src.utils.config import settings
    from src.services.speech import get_speech_client

    # Check if voice is enabled
    if not settings.voice.enabled:
        return VoiceTranscriptionResponse(
            text="语音功能未启用。",
            confidence=0.0,
            language=language,
        )

    # Read audio data
    content = await audio_data.read()
    logger.info(f"Received voice transcription request, file: {audio_data.filename}, size: {len(content)} bytes")

    if len(content) < 1000:
        logger.warning(f"Audio file too small: {len(content)} bytes")
        return VoiceTranscriptionResponse(
            text="录音数据太小，请重新录音并说话至少 1-2 秒。",
            confidence=0.0,
            language=language,
        )

    # Detect format from filename
    audio_format = "webm"  # Default format from browser
    if audio_data.filename:
        if audio_data.filename.endswith(".mp3"):
            audio_format = "mp3"
        elif audio_data.filename.endswith(".wav"):
            audio_format = "wav"
        elif audio_data.filename.endswith(".webm"):
            audio_format = "webm"
        elif audio_data.filename.endswith(".ogg"):
            audio_format = "ogg"

    try:
        # Get Baidu speech client and transcribe
        client = get_speech_client()
        result = await client.transcribe(
            audio_data=content,
            format=audio_format,
            rate=16000,  # Common sample rate for web audio
            language=language,
        )

        if result["success"]:
            return VoiceTranscriptionResponse(
                text=result["text"],
                confidence=result["confidence"],
                language=language,
            )
        else:
            # Return the error as text
            return VoiceTranscriptionResponse(
                text=f"语音识别失败：{result.get('error', '未知错误')}",
                confidence=0.0,
                language=language,
            )

    except Exception as e:
        logger.error(f"Voice transcription error: {e}")
        return VoiceTranscriptionResponse(
            text=f"语音识别出错：{str(e)}",
            confidence=0.0,
            language=language,
        )


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time chat interaction.

    This endpoint provides a WebSocket connection for streaming
    chat interactions with the agent.

    The connection expects JSON messages in the format:
    {"message": "user message", "session_id": "optional session id"}

    And streams responses with intermediate execution steps.
    """
    await get_manager.connect(websocket)
    session_id: Optional[str] = None

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()

            user_message = data.get("message")
            if not user_message:
                await websocket.send_json({
                    "error": "No message provided",
                    "type": "error",
                })
                continue

            # Get or generate session ID
            session_id = data.get("session_id") or str(uuid4())

            try:
                # Send acknowledgment
                await websocket.send_json({
                    "type": "ack",
                    "session_id": session_id,
                    "message": "Processing your request...",
                })

                # Run agent and stream intermediate results
                # For now, we'll just send the final result
                result = await run_agent_async(
                    message=user_message,
                    session_id=session_id,
                    auto_confirm=False,
                )

                # Send final response
                await websocket.send_json({
                    "type": "response",
                    "session_id": session_id,
                    "response": result.get("final_response", ""),
                    "intent": result.get("intent"),
                    "intent_confidence": result.get("intent_confidence", 0.0),
                    "intent_reasoning": result.get("intent_reasoning", ""),
                    "risk_level": result.get("risk_level"),
                    "confirmation_required": result.get("confirmation_required", False),
                    "needs_clarification": result.get("needs_clarification", False),
                    "clarifying_question": result.get("clarifying_question"),
                    "resolution_source": result.get("resolution_source", "intent_parser"),
                    "tool_results": result.get("tool_results", []),
                    "error": result.get("error"),
                })

            except Exception as e:
                logger.error(f"Error processing WebSocket message: {e}", exc_info=True)
                await websocket.send_json({
                    "type": "error",
                    "session_id": session_id,
                    "error": str(e),
                })

    except WebSocketDisconnect:
        get_manager.disconnect(websocket)
        logger.info(f"WebSocket disconnected, session: {session_id}")
    except Exception as e:
        get_manager.disconnect(websocket)
        logger.error(f"WebSocket error: {e}", exc_info=True)


__all__ = ["app"]
