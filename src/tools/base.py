"""Base classes and utilities for tool implementation."""

from typing import Dict, Any, Optional

from src.security.classifier import classify_command_risk
from src.security.policies import check_policy
from src.graph.state import RiskLevel
from src.utils.logging import get_logger

logger = get_logger(__name__)


class SafetyCheckedTool:
    """Base class for safety-checked tools.

    This class provides common functionality for tools that need to perform
    safety checks before executing commands.
    """

    def __init__(self, name: str, description: str, risk_level: RiskLevel = RiskLevel.UNKNOWN):
        """Initialize the safety-checked tool.

        Args:
            name: Tool name identifier
            description: Human-readable tool description
            risk_level: Default risk level for this tool's operations
        """
        self.name = name
        self.description = description
        self.default_risk_level = risk_level
        self._logger = get_logger(f"{__name__}.{name}")

    async def _safety_check(
        self,
        command: str,
        context: str = "",
    ) -> tuple[bool, Optional[str], RiskLevel]:
        """Perform safety check on command.

        Args:
            command: The command to check
            context: Additional context for the safety check

        Returns:
            Tuple of (allowed, reasoning, risk_level)
        """
        # Classify risk
        classification = await classify_command_risk(command, context)
        risk_level = classification["risk_level"]
        reasoning = classification.get("reasoning", "")

        self._logger.info(f"Risk classification: {risk_level.value} - {reasoning}")

        # Check policy restrictions
        allowed, policy_reason = check_policy("command", command=command)
        if not allowed:
            return False, policy_reason, RiskLevel.CRITICAL

        return True, reasoning, risk_level

    def _format_result(
        self,
        success: bool,
        data: Any,
        error: Optional[str] = None,
        risk_level: RiskLevel = RiskLevel.SAFE,
    ) -> str:
        """Format tool result for natural language response.

        Args:
            success: Whether the operation succeeded
            data: The result data
            error: Error message if operation failed
            risk_level: The risk level of the operation

        Returns:
            Formatted result string
        """
        if success:
            return f"Operation completed successfully: {data}"
        else:
            return f"Operation failed: {error or 'Unknown error'}"


class DiskUsageInfo:
    """Data class for disk usage information.

    Represents disk usage statistics for a single filesystem/mount point.
    """

    def __init__(
        self,
        filesystem: str,
        total_gb: float,
        used_gb: float,
        avail_gb: float,
        percent_used: int,
        mount_point: str,
    ):
        """Initialize disk usage information.

        Args:
            filesystem: Filesystem identifier (e.g., /dev/sda1)
            total_gb: Total size in GB
            used_gb: Used space in GB
            avail_gb: Available space in GB
            percent_used: Percentage of space used (0-100)
            mount_point: Mount point path (e.g., /, /home)
        """
        self.filesystem = filesystem
        self.total_gb = total_gb
        self.used_gb = used_gb
        self.avail_gb = avail_gb
        self.percent_used = percent_used
        self.mount_point = mount_point

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation.

        Returns:
            Dictionary with all disk usage information
        """
        return {
            "filesystem": self.filesystem,
            "total_gb": self.total_gb,
            "used_gb": self.used_gb,
            "avail_gb": self.avail_gb,
            "percent_used": self.percent_used,
            "mount_point": self.mount_point,
        }

    def __repr__(self) -> str:
        """Return string representation of disk usage info."""
        return (
            f"DiskUsageInfo({self.mount_point}: {self.used_gb}GB / "
            f"{self.total_gb}GB ({self.percent_used}%))"
        )


def parse_df_output(output: str) -> list[DiskUsageInfo]:
    """Parse df -h command output.

    Args:
        output: Raw output from df -h command

    Returns:
        List of DiskUsageInfo objects, one per filesystem

    Example:
        >>> output = '''Filesystem      Size  Used Avail Use% Mounted on
        ... /dev/sda1        50G   22G   26G  46% /'''
        >>> infos = parse_df_output(output)
        >>> len(infos)
        1
        >>> infos[0].mount_point
        '/'
    """
    lines = output.strip().split("\n")
    if len(lines) < 2:
        return []

    results = []
    for line in lines[1:]:  # Skip header
        parts = line.split()
        if len(parts) < 6:
            continue

        filesystem = parts[0]
        size_str = parts[1]
        used_str = parts[2]
        avail_str = parts[3]
        percent_str = parts[4]
        mount_point = parts[5]

        def parse_size(size_str: str) -> float:
            """Parse size string like '50G' or '500M' to float GB."""
            if size_str == "-":
                return 0.0
            size_str = size_str.upper()
            if size_str.endswith("T"):
                return float(size_str[:-1]) * 1024
            elif size_str.endswith("G"):
                return float(size_str[:-1])
            elif size_str.endswith("M"):
                return float(size_str[:-1]) / 1024
            elif size_str.endswith("K"):
                return float(size_str[:-1]) / 1024 / 1024
            else:
                return 0.0

        total_gb = parse_size(size_str)
        used_gb = parse_size(used_str)
        avail_gb = parse_size(avail_str)
        percent_used = int(percent_str.rstrip("%"))

        results.append(
            DiskUsageInfo(
                filesystem=filesystem,
                total_gb=total_gb,
                used_gb=used_gb,
                avail_gb=avail_gb,
                percent_used=percent_used,
                mount_point=mount_point,
            )
        )

    return results
