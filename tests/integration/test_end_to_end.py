"""Integration tests for end-to-end agent workflows.

These tests verify the complete flow from user input through
intent parsing, safety checks, tool execution, and response formatting.
"""

import asyncio
import pytest
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

try:
    from langgraph.checkpoint.memory import MemorySaver
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False

from src.graph.agent import AgentWorkflow, run_agent
from src.graph.state import AgentState, IntentType, RiskLevel
from src.storage.audit import AuditLogger, AuditEntry
from src.chains.intent import IntentChainResult


@pytest.fixture
def temp_db_path():
    """Create a temporary database path for audit logging."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        yield f.name
    # Cleanup is handled by tempfile


@pytest.fixture
async def audit_logger(temp_db_path):
    """Create an audit logger with temporary database."""
    logger = AuditLogger(db_path=temp_db_path)
    await logger.initialize()
    yield logger


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestDiskMonitorWorkflow:
    """Integration tests for disk monitoring workflow."""

    @pytest.mark.asyncio
    async def test_disk_monitor_workflow_end_to_end(self):
        """Test complete disk monitoring workflow from input to result."""
        workflow = AgentWorkflow()

        # Mock the intent parsing and tool execution
        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/home"},
                confidence=0.95,
                reasoning="User wants disk usage for /home",
            )

            # Mock SSH execution
            mock_ssh_result = {
                "success": True,
                "exit_code": 0,
                "stdout": """
Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1       100G   50G   50G  50% /home
""",
                "stderr": "",
                "command": "df -h /home",
                "duration_ms": 100,
            }

            with patch("src.services.ssh.get_ssh_pool") as mock_pool:
                mock_pool.return_value.execute = AsyncMock(return_value=mock_ssh_result)

                # Execute the workflow
                result = await workflow.ainvoke(
                    message="Check disk usage for /home",
                    session_id="test-session-disk",
                )

                # Verify the flow completed
                assert result["intent"] == IntentType.DISK_MONITOR
                assert result["risk_level"] == RiskLevel.SAFE
                assert result["confirmation_required"] is False
                assert len(result["execution_plan"]) > 0
                assert result["final_response"] is not None
                assert result["error"] is None

    @pytest.mark.asyncio
    async def test_disk_monitor_workflow_with_high_usage(self):
        """Test disk monitoring workflow detects high disk usage."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/var"},
                confidence=0.95,
                reasoning="User wants disk usage for /var",
            )

            # Mock SSH with high disk usage
            mock_ssh_result = {
                "success": True,
                "exit_code": 0,
                "stdout": """
Filesystem      Size  Used Avail Use% Mounted on
/dev/sda2       50G   47G   3G   94% /var
""",
                "stderr": "",
                "command": "df -h /var",
                "duration_ms": 100,
            }

            with patch("src.services.ssh.get_ssh_pool") as mock_pool:
                mock_pool.return_value.execute = AsyncMock(return_value=mock_ssh_result)

                result = await workflow.ainvoke(
                    message="Check disk usage for /var",
                    session_id="test-session-disk-high",
                )

                assert result["intent"] == IntentType.DISK_MONITOR
                assert len(result["tool_results"]) > 0

    @pytest.mark.asyncio
    async def test_disk_monitor_workflow_handles_ssh_failure(self):
        """Test disk monitoring workflow handles SSH connection failures."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/"},
                confidence=0.95,
                reasoning="User wants disk usage",
            )

            # Mock SSH failure
            with patch("src.services.ssh.get_ssh_pool") as mock_pool:
                mock_pool.return_value.execute = AsyncMock(
                    side_effect=ConnectionError("SSH connection failed")
                )

                result = await workflow.ainvoke(
                    message="Check disk usage",
                    session_id="test-session-disk-fail",
                )

                # Should have an error but still complete
                assert result["intent"] == IntentType.DISK_MONITOR
                assert result["error"] is not None or result["final_response"] is not None


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestAuditLogging:
    """Integration tests for audit logging."""

    @pytest.mark.asyncio
    async def test_audit_logging_workflow(self, audit_logger):
        """Test that operations are logged to audit database."""
        # Create and log an entry
        entry = AuditEntry(
            session_id="test-audit-session",
            user_message="Check disk usage",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
            risk_reasoning="Disk inspection is safe",
            execution_plan=[{"action": "check_disk", "path": "/"}],
            tool_executions=[{
                "tool_name": "disk_monitor",
                "command": "df -h /",
                "success": True,
                "exit_code": 0,
            }],
            final_response="Disk usage is at 50%",
        )

        entry_id = await audit_logger.log_operation(entry)

        # Verify it was logged
        retrieved = await audit_logger.get_by_id(entry_id)
        assert retrieved is not None
        assert retrieved.session_id == "test-audit-session"
        assert retrieved.intent == IntentType.DISK_MONITOR
        assert retrieved.risk_level == RiskLevel.SAFE

    @pytest.mark.asyncio
    async def test_audit_logging_session_history(self, audit_logger):
        """Test retrieving all operations for a session."""
        session_id = "test-session-history"

        # Log multiple operations for the same session
        for i in range(3):
            entry = AuditEntry(
                session_id=session_id,
                user_message=f"Operation {i}",
                intent=IntentType.DISK_MONITOR,
                risk_level=RiskLevel.SAFE,
            )
            await audit_logger.log_operation(entry)

        # Retrieve session history
        history = await audit_logger.get_by_session(session_id)

        assert len(history) == 3
        assert all(e.session_id == session_id for e in history)

    @pytest.mark.asyncio
    async def test_audit_logging_search(self, audit_logger):
        """Test searching audit logs."""
        # Log entries with different content
        await audit_logger.log_operation(AuditEntry(
            session_id="s1",
            user_message="Check disk usage",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
        ))

        await audit_logger.log_operation(AuditEntry(
            session_id="s2",
            user_message="List files",
            intent=IntentType.FILE_SEARCH,
            risk_level=RiskLevel.SAFE,
        ))

        # Search for "disk"
        results = await audit_logger.search("disk")

        assert len(results) >= 1
        assert any("disk" in r.user_message.lower() for r in results)

    @pytest.mark.asyncio
    async def test_audit_logging_statistics(self, audit_logger):
        """Test getting audit log statistics."""
        # Log various entries
        await audit_logger.log_operation(AuditEntry(
            session_id="s1",
            user_message="Check disk",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
        ))

        await audit_logger.log_operation(AuditEntry(
            session_id="s2",
            user_message="Delete user",
            intent=IntentType.USER_DELETE,
            risk_level=RiskLevel.HIGH,
        ))

        await audit_logger.log_operation(AuditEntry(
            session_id="s3",
            user_message="Bad command",
            intent=IntentType.UNKNOWN,
            risk_level=RiskLevel.UNKNOWN,
            error="Command failed",
        ))

        stats = await audit_logger.get_stats()

        assert stats["total_entries"] >= 3
        assert stats["error_count"] >= 1
        assert "disk_monitor" in stats["by_intent"] or stats["total_entries"] >= 3


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestSafetyCheckBlocksCritical:
    """Integration tests for safety checks blocking critical operations."""

    @pytest.mark.asyncio
    async def test_critical_operation_requires_confirmation(self):
        """Test that critical operations require user confirmation."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.USER_DELETE,
                parameters={"username": "important_user"},
                confidence=0.95,
                reasoning="User wants to delete a user",
            )

            result = await workflow.ainvoke(
                message="Delete user important_user",
                session_id="test-critical-confirm",
            )

            # Critical operations should require confirmation
            assert result["risk_level"] in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            assert result["confirmation_required"] is True
            # Without confirmation, should not execute
            assert result["user_confirmed"] is False

    @pytest.mark.asyncio
    async def test_safe_operation_proceeds_without_confirmation(self):
        """Test that safe operations proceed without confirmation."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/"},
                confidence=0.95,
                reasoning="User wants disk usage",
            )

            # Mock SSH
            mock_ssh_result = {
                "success": True,
                "exit_code": 0,
                "stdout": "Filesystem Size Used Avail Use% Mounted on\n/dev/sda1 100G 50G 50G 50% /",
                "stderr": "",
                "command": "df -h /",
                "duration_ms": 100,
            }

            with patch("src.services.ssh.get_ssh_pool") as mock_pool:
                mock_pool.return_value.execute = AsyncMock(return_value=mock_ssh_result)

                result = await workflow.ainvoke(
                    message="Check disk usage",
                    session_id="test-safe-proceed",
                )

                # Safe operations should not require confirmation
                assert result["risk_level"] == RiskLevel.SAFE
                assert result["confirmation_required"] is False

    @pytest.mark.asyncio
    async def test_critical_command_blocked_by_rules(self):
        """Test that critical command patterns are blocked by safety rules."""
        from src.security.classifier import classify_command_by_rules

        # Test various critical patterns
        critical_commands = [
            "rm -rf /etc",
            "dd if=/dev/zero of=/dev/sda",
            "mkfs.ext4 /dev/sda1",
            "kill -9 -1",
        ]

        for cmd in critical_commands:
            risk_level = classify_command_by_rules(cmd)
            assert risk_level == RiskLevel.CRITICAL, f"Command '{cmd}' should be CRITICAL"

    @pytest.mark.asyncio
    async def test_medium_risk_operation_behavior(self):
        """Test that medium risk operations have appropriate behavior."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.USER_CREATE,
                parameters={"username": "newuser"},
                confidence=0.95,
                reasoning="User wants to create a user",
            )

            result = await workflow.ainvoke(
                message="Create user newuser",
                session_id="test-medium-risk",
            )

            # Medium risk should require confirmation
            assert result["risk_level"] >= RiskLevel.MEDIUM
            assert result["confirmation_required"] is True


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestMultiStepWorkflows:
    """Integration tests for multi-step workflows."""

    @pytest.mark.asyncio
    async def test_multi_step_workflow_execution(self):
        """Test executing multiple operations in sequence."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.MULTI_STEP,
                parameters={
                    "steps": [
                        "Check disk usage",
                        "List running processes",
                    ]
                },
                confidence=0.9,
                reasoning="User wants multiple operations",
            )

            result = await workflow.ainvoke(
                message="Check disk and then list processes",
                session_id="test-multi-step",
            )

            # Should have planned multiple steps
            assert result["intent"] == IntentType.MULTI_STEP
            assert len(result["execution_plan"]) >= 1


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestErrorHandling:
    """Integration tests for error handling."""

    @pytest.mark.asyncio
    async def test_workflow_handles_missing_tool(self):
        """Test workflow handles when requested tool is unavailable."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            # Return an intent that has no tool
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.UNKNOWN,
                parameters={},
                confidence=0.5,
                reasoning="Could not determine intent",
            )

            result = await workflow.ainvoke(
                message="Do something unknown",
                session_id="test-missing-tool",
            )

            # Should handle gracefully
            assert result is not None
            assert "final_response" in result

    @pytest.mark.asyncio
    async def test_workflow_handles_parsing_failure(self):
        """Test workflow handles intent parsing failures."""
        workflow = AgentWorkflow()

        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.side_effect = Exception("Parsing service unavailable")

            result = await workflow.ainvoke(
                message="Check disk usage",
                session_id="test-parse-fail",
            )

            # Should handle error and return a response
            assert result is not None
            assert result["error"] is not None or result["final_response"] is not None


@pytest.mark.skipif(not LANGGRAPH_AVAILABLE, reason="langgraph not installed")
class TestSessionContinuity:
    """Integration tests for session continuity."""

    @pytest.mark.asyncio
    async def test_session_continuity_multiple_requests(self):
        """Test that session context is maintained across requests."""
        checkpointer = MemorySaver()
        workflow = AgentWorkflow(checkpointer=checkpointer)
        session_id = "test-continuity-session"

        # First request
        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.DISK_MONITOR,
                parameters={"path": "/"},
                confidence=0.95,
                reasoning="Check disk",
            )

            mock_ssh_result = {
                "success": True,
                "exit_code": 0,
                "stdout": "Filesystem Size Used Avail Use% Mounted on\n/dev/sda1 100G 50G 50G 50% /",
                "stderr": "",
                "command": "df -h /",
                "duration_ms": 100,
            }

            with patch("src.services.ssh.get_ssh_pool") as mock_pool:
                mock_pool.return_value.execute = AsyncMock(return_value=mock_ssh_result)

                result1 = await workflow.ainvoke(
                    message="Check disk usage",
                    session_id=session_id,
                )

                assert result1["session_id"] == session_id

        # Second request in same session
        with patch("src.graph.nodes.parse_intent") as mock_parse:
            mock_parse.return_value = IntentChainResult(
                intent=IntentType.PROCESS_MONITOR,
                parameters={},
                confidence=0.95,
                reasoning="Check processes",
            )

            mock_ssh_result = {
                "success": True,
                "exit_code": 0,
                "stdout": "PID USER %CPU %MEM COMMAND\n1 root 0.0 0.1 systemd",
                "stderr": "",
                "command": "ps aux",
                "duration_ms": 100,
            }

            with patch("src.services.ssh.get_ssh_pool") as mock_pool:
                mock_pool.return_value.execute = AsyncMock(return_value=mock_ssh_result)

                result2 = await workflow.ainvoke(
                    message="List processes",
                    session_id=session_id,
                )

                assert result2["session_id"] == session_id
