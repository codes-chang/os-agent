"""Tests for audit logging with SQLite storage."""

import pytest
import tempfile
from pathlib import Path

from src.storage.audit import AuditLogger, AuditEntry, get_audit_logger
from src.graph.state import IntentType, RiskLevel


@pytest.fixture
def temp_db_path():
    """Create a temporary database path."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        yield f.name
    # Cleanup is handled by tempfile


@pytest.fixture
async def audit_logger(temp_db_path):
    """Create an audit logger with temporary database."""
    logger = AuditLogger(db_path=temp_db_path)
    await logger.initialize()
    yield logger
    # Cleanup happens via temp_db_path fixture


@pytest.fixture
def sample_entry():
    """Create a sample audit entry."""
    return AuditEntry(
        session_id="test-session-123",
        user_message="Check disk usage for /home",
        intent=IntentType.DISK_MONITOR,
        risk_level=RiskLevel.SAFE,
        risk_reasoning="Disk inspection is safe",
        execution_plan=[{"action": "check_disk", "path": "/home"}],
        tool_executions=[{
            "tool_name": "disk",
            "command": "df -h /home",
            "success": True,
            "exit_code": 0,
            "stdout": "/dev/sda1 100G 50G 50G 50% /home",
            "stderr": "",
            "duration_ms": 100,
        }],
        confirmation_required=False,
        user_confirmed=False,
        final_response="Disk usage for /home is at 50%",
    )


class TestAuditEntry:
    """Tests for AuditEntry model."""

    def test_create_audit_entry(self):
        """Test creating an audit entry."""
        entry = AuditEntry(
            session_id="test",
            user_message="Test message",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
        )

        assert entry.session_id == "test"
        assert entry.user_message == "Test message"
        assert entry.intent == IntentType.DISK_MONITOR
        assert entry.risk_level == RiskLevel.SAFE
        assert entry.id is not None  # Should have auto-generated ID

    def test_audit_entry_with_all_fields(self, sample_entry):
        """Test creating an audit entry with all fields."""
        assert sample_entry.session_id == "test-session-123"
        assert sample_entry.intent == IntentType.DISK_MONITOR
        assert len(sample_entry.tool_executions) == 1
        assert sample_entry.final_response is not None


class TestAuditLogger:
    """Tests for AuditLogger class."""

    @pytest.mark.asyncio
    async def test_initialize(self, temp_db_path):
        """Test database initialization."""
        logger = AuditLogger(db_path=temp_db_path)
        assert not logger._initialized

        await logger.initialize()

        assert logger._initialized
        assert Path(temp_db_path).exists()

    @pytest.mark.asyncio
    async def test_log_operation(self, audit_logger, sample_entry):
        """Test logging an operation."""
        entry_id = await audit_logger.log_operation(sample_entry)

        assert entry_id == sample_entry.id

        # Verify it was stored
        retrieved = await audit_logger.get_by_id(entry_id)
        assert retrieved is not None
        assert retrieved.session_id == sample_entry.session_id
        assert retrieved.user_message == sample_entry.user_message

    @pytest.mark.asyncio
    async def test_get_by_id_not_found(self, audit_logger):
        """Test getting a non-existent entry."""
        result = await audit_logger.get_by_id("nonexistent-id")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_by_session(self, audit_logger, sample_entry):
        """Test retrieving entries by session ID."""
        # Log two entries for the same session
        entry1 = sample_entry
        entry2 = AuditEntry(
            session_id="test-session-123",
            user_message="Another message",
            intent=IntentType.FILE_SEARCH,
            risk_level=RiskLevel.LOW,
        )

        await audit_logger.log_operation(entry1)
        await audit_logger.log_operation(entry2)

        # Retrieve by session
        entries = await audit_logger.get_by_session("test-session-123")

        assert len(entries) == 2
        assert all(e.session_id == "test-session-123" for e in entries)

    @pytest.mark.asyncio
    async def test_get_by_intent(self, audit_logger):
        """Test retrieving entries by intent."""
        entry1 = AuditEntry(
            session_id="s1",
            user_message="Check disk",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
        )
        entry2 = AuditEntry(
            session_id="s2",
            user_message="Delete user",
            intent=IntentType.USER_DELETE,
            risk_level=RiskLevel.HIGH,
        )

        await audit_logger.log_operation(entry1)
        await audit_logger.log_operation(entry2)

        # Get by disk monitor intent
        entries = await audit_logger.get_by_intent(IntentType.DISK_MONITOR)

        assert len(entries) == 1
        assert entries[0].intent == IntentType.DISK_MONITOR

    @pytest.mark.asyncio
    async def test_get_by_risk_level(self, audit_logger):
        """Test retrieving entries by risk level."""
        entry1 = AuditEntry(
            session_id="s1",
            user_message="Safe operation",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
        )
        entry2 = AuditEntry(
            session_id="s2",
            user_message="Risky operation",
            intent=IntentType.USER_DELETE,
            risk_level=RiskLevel.HIGH,
        )

        await audit_logger.log_operation(entry1)
        await audit_logger.log_operation(entry2)

        # Get by high risk level
        entries = await audit_logger.get_by_risk_level(RiskLevel.HIGH)

        assert len(entries) == 1
        assert entries[0].risk_level == RiskLevel.HIGH

    @pytest.mark.asyncio
    async def test_get_recent(self, audit_logger):
        """Test retrieving recent entries."""
        for i in range(5):
            entry = AuditEntry(
                session_id=f"session-{i}",
                user_message=f"Message {i}",
                intent=IntentType.DISK_MONITOR,
                risk_level=RiskLevel.SAFE,
            )
            await audit_logger.log_operation(entry)

        # Get recent entries
        entries = await audit_logger.get_recent(limit=3)

        assert len(entries) == 3

    @pytest.mark.asyncio
    async def test_search(self, audit_logger):
        """Test searching audit entries."""
        entry1 = AuditEntry(
            session_id="s1",
            user_message="Check disk usage for /home",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
            final_response="Disk is 50% full",
        )
        entry2 = AuditEntry(
            session_id="s2",
            user_message="List files in /var",
            intent=IntentType.FILE_SEARCH,
            risk_level=RiskLevel.SAFE,
            final_response="Found 10 files",
        )

        await audit_logger.log_operation(entry1)
        await audit_logger.log_operation(entry2)

        # Search for "disk"
        results = await audit_logger.search("disk")

        assert len(results) == 1
        assert "disk" in results[0].user_message.lower()

    @pytest.mark.asyncio
    async def test_get_stats(self, audit_logger):
        """Test getting statistics."""
        # Add some entries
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

        assert stats["total_entries"] == 3
        assert stats["by_intent"]["disk_monitor"] == 1
        assert stats["by_intent"]["user_delete"] == 1
        assert stats["by_risk_level"]["SAFE"] == 1
        assert stats["by_risk_level"]["HIGH"] == 1
        assert stats["error_count"] == 1

    @pytest.mark.asyncio
    async def test_entry_with_error(self, audit_logger):
        """Test logging an entry with an error."""
        entry = AuditEntry(
            session_id="error-session",
            user_message="Invalid command",
            intent=IntentType.UNKNOWN,
            risk_level=RiskLevel.UNKNOWN,
            error="Failed to parse command",
        )

        await audit_logger.log_operation(entry)

        retrieved = await audit_logger.get_by_id(entry.id)
        assert retrieved.error == "Failed to parse command"

    @pytest.mark.asyncio
    async def test_entry_with_confirmation(self, audit_logger):
        """Test logging an entry that required confirmation."""
        entry = AuditEntry(
            session_id="confirm-session",
            user_message="Delete user testuser",
            intent=IntentType.USER_DELETE,
            risk_level=RiskLevel.HIGH,
            confirmation_required=True,
            user_confirmed=True,
            execution_plan=[{"action": "delete_user", "username": "testuser"}],
        )

        await audit_logger.log_operation(entry)

        retrieved = await audit_logger.get_by_id(entry.id)
        assert retrieved.confirmation_required is True
        assert retrieved.user_confirmed is True
        assert len(retrieved.execution_plan) == 1


class TestGlobalAuditLogger:
    """Tests for global audit logger instance."""

    def test_get_audit_logger_returns_same_instance(self, temp_db_path):
        """Test that get_audit_logger returns the same instance."""
        logger1 = get_audit_logger(db_path=temp_db_path)
        logger2 = get_audit_logger()

        assert logger1 is logger2

    @pytest.mark.asyncio
    async def test_global_logger_can_log(self, temp_db_path):
        """Test that global logger can log entries."""
        logger = get_audit_logger(db_path=temp_db_path)
        await logger.initialize()

        entry = AuditEntry(
            session_id="global-test",
            user_message="Test message",
            intent=IntentType.DISK_MONITOR,
            risk_level=RiskLevel.SAFE,
        )

        entry_id = await logger.log_operation(entry)
        assert entry_id is not None

        retrieved = await logger.get_by_id(entry_id)
        assert retrieved.session_id == "global-test"
