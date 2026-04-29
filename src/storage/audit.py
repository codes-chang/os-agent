"""Audit logging with SQLite storage.

This module provides the AuditLogger class for persistent storage
of all agent operations using SQLite and aiosqlite for async operations.
"""

import aiosqlite
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from src.graph.state import IntentType, RiskLevel

logger = logging.getLogger(__name__)


class AuditEntry(BaseModel):
    """Model for an audit log entry.

    Attributes:
        id: Unique identifier for the entry
        session_id: Session ID for this operation
        timestamp: When the operation occurred
        user_message: Original user request
        intent: Detected intent type
        risk_level: Assigned risk level
        risk_reasoning: Explanation of risk assessment
        execution_plan: Planned execution steps
        tool_executions: Executed tools/commands
        confirmation_required: Whether confirmation was needed
        user_confirmed: Whether user confirmed
        final_response: Agent's natural language response
        error: Any error that occurred
        metadata: Additional metadata as JSON

        # Advanced Security Fields (2.2 requirements)
        data_theft_assessment: Data theft detection results
        injection_assessment: Code injection detection results
        pre_execution_audit: Pre-execution validation results
        actual_resource_usage: Actual resource consumption
        rollback_executed: Whether rollback was performed
        anomaly_detected: Whether an anomaly was detected
        anomaly_details: Details of detected anomaly
        intent_aligned: Whether intent aligned with authorization
        authorization_scope: Authorization scope used for validation
    """

    id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str = Field(..., description="Session ID")
    timestamp: datetime = Field(default_factory=datetime.now)
    user_message: str = Field(..., description="User's original request")
    intent: IntentType = Field(..., description="Detected intent")
    risk_level: RiskLevel = Field(..., description="Risk assessment")
    risk_reasoning: str = Field("", description="Risk assessment reasoning")
    execution_plan: List[Dict[str, Any]] = Field(default_factory=list)
    tool_executions: List[Dict[str, Any]] = Field(default_factory=list)
    confirmation_required: bool = Field(False)
    user_confirmed: bool = Field(False)
    final_response: Optional[str] = Field(None)
    error: Optional[str] = Field(None)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    # Advanced Security Fields (2.2 requirements)
    data_theft_assessment: Optional[Dict[str, Any]] = Field(None, description="Data theft detection results")
    injection_assessment: Optional[Dict[str, Any]] = Field(None, description="Code injection detection results")
    pre_execution_audit: Optional[Dict[str, Any]] = Field(None, description="Pre-execution validation results")
    actual_resource_usage: Optional[Dict[str, Any]] = Field(None, description="Actual resource consumption")
    rollback_executed: bool = Field(False, description="Whether rollback was performed")
    anomaly_detected: bool = Field(False, description="Whether an anomaly was detected")
    anomaly_details: Optional[str] = Field(None, description="Details of detected anomaly")
    intent_aligned: bool = Field(True, description="Whether intent aligned with authorization")
    authorization_scope: Optional[str] = Field(None, description="Authorization scope used for validation")


class AuditLogger:
    """Logger for audit trail of agent operations.

    Provides persistent storage of all agent operations using SQLite.
    All operations are asynchronous for better performance.
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        """Initialize the audit logger.

        Args:
            db_path: Path to the SQLite database file. If None, uses
                    ~/.os-agent/audit.db
        """
        if db_path is None:
            # Default to ~/.os-agent/audit.db
            os_agent_dir = Path.home() / ".os-agent"
            os_agent_dir.mkdir(parents=True, exist_ok=True)
            db_path = str(os_agent_dir / "audit.db")

        self.db_path = db_path
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the database schema.

        Creates the audit_logs table if it doesn't exist.
        Adds new columns for advanced security tracking if they don't exist.
        """
        if self._initialized:
            return

        async with aiosqlite.connect(self.db_path) as db:
            # Create main table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    user_message TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    risk_reasoning TEXT,
                    execution_plan TEXT,
                    tool_executions TEXT,
                    confirmation_required INTEGER DEFAULT 0,
                    user_confirmed INTEGER DEFAULT 0,
                    final_response TEXT,
                    error TEXT,
                    metadata TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Add new columns for advanced security tracking (2.2 requirements)
            # Use ALTER TABLE to add columns if they don't exist
            new_columns = [
                ("data_theft_assessment", "TEXT"),
                ("injection_assessment", "TEXT"),
                ("pre_execution_audit", "TEXT"),
                ("actual_resource_usage", "TEXT"),
                ("rollback_executed", "INTEGER DEFAULT 0"),
                ("anomaly_detected", "INTEGER DEFAULT 0"),
                ("anomaly_details", "TEXT"),
                ("intent_aligned", "INTEGER DEFAULT 1"),
                ("authorization_scope", "TEXT"),
            ]

            # Get existing columns
            cursor = await db.execute("PRAGMA table_info(audit_logs)")
            existing_columns = {row[1] for row in await cursor.fetchall()}

            # Add missing columns
            for column_name, column_type in new_columns:
                if column_name not in existing_columns:
                    try:
                        await db.execute(f"ALTER TABLE audit_logs ADD COLUMN {column_name} {column_type}")
                        logger.debug(f"Added new column: {column_name}")
                    except Exception as e:
                        logger.warning(f"Failed to add column {column_name}: {e}")

            # Create indexes for common queries
            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_session_id
                ON audit_logs(session_id)
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_timestamp
                ON audit_logs(timestamp)
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_intent
                ON audit_logs(intent)
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_risk_level
                ON audit_logs(risk_level)
            """)

            # New indexes for security queries
            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_anomaly_detected
                ON audit_logs(anomaly_detected)
            """)

            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_intent_aligned
                ON audit_logs(intent_aligned)
            """)

            await db.commit()

        self._initialized = True
        logger.info(f"Audit logger initialized with database at {self.db_path}")

    async def log_operation(self, entry: AuditEntry) -> str:
        """Log an operation to the audit database.

        Args:
            entry: The audit entry to log

        Returns:
            The ID of the logged entry
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO audit_logs (
                    id, session_id, timestamp, user_message, intent,
                    risk_level, risk_reasoning, execution_plan, tool_executions,
                    confirmation_required, user_confirmed, final_response,
                    error, metadata,
                    data_theft_assessment, injection_assessment, pre_execution_audit,
                    actual_resource_usage, rollback_executed, anomaly_detected,
                    anomaly_details, intent_aligned, authorization_scope
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry.id,
                entry.session_id,
                entry.timestamp.isoformat(),
                entry.user_message,
                entry.intent.value if isinstance(entry.intent, IntentType) else entry.intent,
                entry.risk_level.value if isinstance(entry.risk_level, RiskLevel) else entry.risk_level,
                entry.risk_reasoning,
                json.dumps(entry.execution_plan),
                json.dumps(entry.tool_executions),
                1 if entry.confirmation_required else 0,
                1 if entry.user_confirmed else 0,
                entry.final_response,
                entry.error,
                json.dumps(entry.metadata),
                # New fields for 2.2 requirements
                json.dumps(entry.data_theft_assessment) if entry.data_theft_assessment else None,
                json.dumps(entry.injection_assessment) if entry.injection_assessment else None,
                json.dumps(entry.pre_execution_audit) if entry.pre_execution_audit else None,
                json.dumps(entry.actual_resource_usage) if entry.actual_resource_usage else None,
                1 if entry.rollback_executed else 0,
                1 if entry.anomaly_detected else 0,
                entry.anomaly_details,
                1 if entry.intent_aligned else 0,
                entry.authorization_scope,
            ))

            await db.commit()

        logger.debug(f"Logged operation {entry.id} for session {entry.session_id}")
        return entry.id

    async def get_by_id(self, entry_id: str) -> Optional[AuditEntry]:
        """Retrieve an audit entry by ID.

        Args:
            entry_id: The entry ID to retrieve

        Returns:
            The audit entry if found, None otherwise
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM audit_logs WHERE id = ?",
                (entry_id,)
            )
            row = await cursor.fetchone()

            if row is None:
                return None

            return self._row_to_entry(row)

    async def get_by_session(self, session_id: str, limit: int = 100) -> List[AuditEntry]:
        """Retrieve all audit entries for a session.

        Args:
            session_id: The session ID
            limit: Maximum number of entries to return

        Returns:
            List of audit entries for the session
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE session_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (session_id, limit))

            rows = await cursor.fetchall()

            return [self._row_to_entry(row) for row in rows]

    async def get_by_intent(self, intent: IntentType, limit: int = 100) -> List[AuditEntry]:
        """Retrieve audit entries by intent type.

        Args:
            intent: The intent type to filter by
            limit: Maximum number of entries to return

        Returns:
            List of matching audit entries
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE intent = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (intent.value, limit))

            rows = await cursor.fetchall()

            return [self._row_to_entry(row) for row in rows]

    async def get_by_risk_level(self, risk_level: RiskLevel, limit: int = 100) -> List[AuditEntry]:
        """Retrieve audit entries by risk level.

        Args:
            risk_level: The risk level to filter by
            limit: Maximum number of entries to return

        Returns:
            List of matching audit entries
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE risk_level = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (risk_level.value, limit))

            rows = await cursor.fetchall()

            return [self._row_to_entry(row) for row in rows]

    async def get_recent(self, limit: int = 100) -> List[AuditEntry]:
        """Retrieve recent audit entries.

        Args:
            limit: Maximum number of entries to return

        Returns:
            List of recent audit entries
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            rows = await cursor.fetchall()

            return [self._row_to_entry(row) for row in rows]

    async def search(self, query: str, limit: int = 100) -> List[AuditEntry]:
        """Search audit entries by text content.

        Args:
            query: Search query string
            limit: Maximum number of entries to return

        Returns:
            List of matching audit entries
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            search_pattern = f"%{query}%"
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE user_message LIKE ?
                   OR final_response LIKE ?
                   OR error LIKE ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (search_pattern, search_pattern, search_pattern, limit))

            rows = await cursor.fetchall()

            return [self._row_to_entry(row) for row in rows]

    async def get_stats(self) -> Dict[str, Any]:
        """Get statistics about audit entries.

        Returns:
            Dictionary with statistics
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            # Total count
            cursor = await db.execute("SELECT COUNT(*) FROM audit_logs")
            total_count = (await cursor.fetchone())[0]

            # Count by intent
            cursor = await db.execute("""
                SELECT intent, COUNT(*) as count
                FROM audit_logs
                GROUP BY intent
            """)
            intent_counts = {row[0]: row[1] for row in await cursor.fetchall()}

            # Count by risk level
            cursor = await db.execute("""
                SELECT risk_level, COUNT(*) as count
                FROM audit_logs
                GROUP BY risk_level
            """)
            risk_counts = {row[0]: row[1] for row in await cursor.fetchall()}

            # Count with errors
            cursor = await db.execute("""
                SELECT COUNT(*) FROM audit_logs
                WHERE error IS NOT NULL
            """)
            error_count = (await cursor.fetchone())[0]

            return {
                "total_entries": total_count,
                "by_intent": intent_counts,
                "by_risk_level": risk_counts,
                "error_count": error_count,
            }

    def _row_to_entry(self, row: aiosqlite.Row) -> AuditEntry:
        """Convert a database row to an AuditEntry.

        Args:
            row: The database row

        Returns:
            An AuditEntry instance
        """
        return AuditEntry(
            id=row["id"],
            session_id=row["session_id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            user_message=row["user_message"],
            intent=IntentType(row["intent"]),
            risk_level=RiskLevel(row["risk_level"]),
            risk_reasoning=row["risk_reasoning"] or "",
            execution_plan=json.loads(row["execution_plan"] or "[]"),
            tool_executions=json.loads(row["tool_executions"] or "[]"),
            confirmation_required=bool(row["confirmation_required"]),
            user_confirmed=bool(row["user_confirmed"]),
            final_response=row["final_response"],
            error=row["error"],
            metadata=json.loads(row["metadata"] or "{}"),
            # New fields for 2.2 requirements
            data_theft_assessment=json.loads(row["data_theft_assessment"]) if row.get("data_theft_assessment") else None,
            injection_assessment=json.loads(row["injection_assessment"]) if row.get("injection_assessment") else None,
            pre_execution_audit=json.loads(row["pre_execution_audit"]) if row.get("pre_execution_audit") else None,
            actual_resource_usage=json.loads(row["actual_resource_usage"]) if row.get("actual_resource_usage") else None,
            rollback_executed=bool(row.get("rollback_executed", 0)),
            anomaly_detected=bool(row.get("anomaly_detected", 0)),
            anomaly_details=row.get("anomaly_details"),
            intent_aligned=bool(row.get("intent_aligned", 1)),
            authorization_scope=row.get("authorization_scope"),
        )

    async def get_anomalies(self, limit: int = 100) -> List[AuditEntry]:
        """Retrieve entries with detected anomalies.

        Args:
            limit: Maximum number of entries to return

        Returns:
            List of entries with anomalies detected
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE anomaly_detected = 1
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            rows = await cursor.fetchall()
            return [self._row_to_entry(row) for row in rows]

    async def get_by_data_theft_risk(
        self,
        min_threat_level: str = "MEDIUM",
        limit: int = 100
    ) -> List[AuditEntry]:
        """Retrieve entries with data theft assessments above threshold.

        Args:
            min_threat_level: Minimum threat level (SAFE, LOW, MEDIUM, HIGH, CRITICAL)
            limit: Maximum number of entries to return

        Returns:
            List of entries with data theft risk
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE data_theft_assessment IS NOT NULL
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            rows = await cursor.fetchall()
            entries = [self._row_to_entry(row) for row in rows]

            # Filter by threat level
            threat_order = ["SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
            min_index = threat_order.index(min_threat_level)

            return [
                e for e in entries
                if e.data_theft_assessment
                and threat_order.index(e.data_theft_assessment.get("threat_level", "SAFE")) >= min_index
            ]

    async def get_by_injection_risk(
        self,
        min_threat_level: str = "MEDIUM",
        limit: int = 100
    ) -> List[AuditEntry]:
        """Retrieve entries with injection assessments above threshold.

        Args:
            min_threat_level: Minimum threat level
            limit: Maximum number of entries to return

        Returns:
            List of entries with injection risk
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE injection_assessment IS NOT NULL
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            rows = await cursor.fetchall()
            entries = [self._row_to_entry(row) for row in rows]

            # Filter by threat level
            threat_order = ["SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
            min_index = threat_order.index(min_threat_level)

            return [
                e for e in entries
                if e.injection_assessment
                and threat_order.index(e.injection_assessment.get("threat_level", "SAFE")) >= min_index
            ]

    async def get_misaligned_intents(self, limit: int = 100) -> List[AuditEntry]:
        """Retrieve entries where intent was not aligned with authorization.

        Args:
            limit: Maximum number of entries to return

        Returns:
            List of entries with misaligned intents
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM audit_logs
                WHERE intent_aligned = 0
                ORDER BY timestamp DESC
                LIMIT ?
            """, (limit,))

            rows = await cursor.fetchall()
            return [self._row_to_entry(row) for row in rows]

    async def log_anomaly(self, entry_id: str, anomaly: Dict[str, Any]) -> None:
        """Log an anomaly for an existing entry.

        Args:
            entry_id: The ID of the entry to update
            anomaly: Anomaly details to log
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE audit_logs
                SET anomaly_detected = 1,
                    anomaly_details = ?
                WHERE id = ?
            """, (json.dumps(anomaly), entry_id))

            await db.commit()

        logger.info(f"Logged anomaly for entry {entry_id}")

    async def get_security_stats(self) -> Dict[str, Any]:
        """Get security-related statistics.

        Returns:
            Dictionary with security statistics
        """
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            # Data theft stats
            cursor = await db.execute("""
                SELECT COUNT(*) FROM audit_logs
                WHERE data_theft_assessment IS NOT NULL
                AND json_extract(data_theft_assessment, '$.is_theft_attempt') = 1
            """)
            theft_attempts = (await cursor.fetchone())[0]

            # Injection stats
            cursor = await db.execute("""
                SELECT COUNT(*) FROM audit_logs
                WHERE injection_assessment IS NOT NULL
                AND json_extract(injection_assessment, '$.is_injection_attempt') = 1
            """)
            injection_attempts = (await cursor.fetchone())[0]

            # Anomaly stats
            cursor = await db.execute("""
                SELECT COUNT(*) FROM audit_logs
                WHERE anomaly_detected = 1
            """)
            anomalies = (await cursor.fetchone())[0]

            # Intent alignment stats
            cursor = await db.execute("""
                SELECT COUNT(*) FROM audit_logs
                WHERE intent_aligned = 0
            """)
            misaligned = (await cursor.fetchone())[0]

            return {
                "data_theft_attempts": theft_attempts,
                "injection_attempts": injection_attempts,
                "anomalies_detected": anomalies,
                "misaligned_intents": misaligned,
            }

    async def close(self) -> None:
        """Close the audit logger.

        Currently a no-op as connections are created per-operation.
        Kept for API compatibility.
        """
        pass


# Global audit logger instance
_global_audit_logger: Optional[AuditLogger] = None


def get_audit_logger(db_path: Optional[str] = None) -> AuditLogger:
    """Get the global audit logger instance.

    Args:
        db_path: Optional database path. Only used on first call.

    Returns:
        The global AuditLogger instance
    """
    global _global_audit_logger

    if _global_audit_logger is None:
        _global_audit_logger = AuditLogger(db_path=db_path)

    return _global_audit_logger


__all__ = ["AuditLogger", "AuditEntry", "get_audit_logger"]
