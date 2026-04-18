"""Disk monitoring tool for checking filesystem usage."""

from typing import Dict, Any

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from src.services.ssh import get_ssh_pool
from src.tools.base import SafetyCheckedTool, DiskUsageInfo, parse_df_output
from src.utils.logging import get_logger
from src.graph.state import RiskLevel

logger = get_logger(__name__)


class DiskMonitorInput(BaseModel):
    """Input schema for disk monitoring tool."""

    path: str = Field(
        default="/",
        description="Path or mount point to check disk usage for",
    )
    human_readable: bool = Field(
        default=True,
        description="Whether to show output in human-readable format (GB, MB)",
    )
    show_inodes: bool = Field(
        default=False,
        description="Whether to show inode usage instead of block usage",
    )


def _format_summary(disk_infos: list[DiskUsageInfo]) -> str:
    """Format a summary of disk usage.

    Args:
        disk_infos: List of DiskUsageInfo objects

    Returns:
        Formatted summary string
    """
    if not disk_infos:
        return "No disk information available"

    parts = []
    for info in disk_infos:
        status = "healthy"
        if info.percent_used > 90:
            status = "critical"
        elif info.percent_used > 75:
            status = "warning"

        parts.append(
            f"{info.mount_point}: {info.used_gb:.1f}GB used of "
            f"{info.total_gb:.1f}GB ({info.percent_used}%) - {status}"
        )

    return "; ".join(parts)


async def disk_monitor(
    path: str = "/",
    human_readable: bool = True,
    show_inodes: bool = False,
) -> Dict[str, Any]:
    """Check disk usage for a given path using the df command.

    Returns information about filesystem usage including total size,
    used space, available space, and percentage used.

    Args:
        path: Path or mount point to check (default: /)
        human_readable: Show sizes in human-readable format (default: True)
        show_inodes: Show inode usage instead of block usage (default: False)

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - command: The command that was executed
            - disk_usage: List of disk usage info dictionaries
            - summary: Human-readable summary
            - raw_output: Raw command output
            - error: Error message if operation failed
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = await get_ssh_pool()

    # Build command
    cmd_parts = ["df"]
    if human_readable:
        cmd_parts.append("-h")
    if show_inodes:
        cmd_parts.append("-i")
    cmd_parts.append(path)

    command = " ".join(cmd_parts)

    logger.info(f"Executing disk monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        disk_infos = parse_df_output(result["stdout"])

        if not disk_infos:
            return {
                "success": False,
                "error": "Could not parse disk usage output",
                "raw_output": result["stdout"],
            }

        return {
            "success": True,
            "command": command,
            "disk_usage": [info.to_dict() for info in disk_infos],
            "summary": _format_summary(disk_infos),
            "raw_output": result["stdout"],
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"Disk monitor failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


# Create the LangChain tool
disk_monitor_tool = StructuredTool.from_function(
    func=disk_monitor,
    coroutine=disk_monitor,
    name="disk_monitor",
    description=(
        "Check disk usage for a given path or mount point. "
        "Returns total size, used space, available space, and percentage used. "
        "Use this when the user asks about disk space, storage, or drive capacity."
    ),
    args_schema=DiskMonitorInput,
)
