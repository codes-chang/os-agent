"""Process and port monitoring tools for system inspection."""

from typing import Dict, Any, Optional, List

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from src.services.ssh import get_ssh_pool
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ProcessMonitorInput(BaseModel):
    """Input schema for process monitoring tool."""

    filter: Optional[str] = Field(
        default=None,
        description="Filter processes by name or pattern (e.g., 'nginx', 'python')",
    )
    full_format: bool = Field(
        default=True,
        description="Show full command line instead of just process name",
    )


class PortMonitorInput(BaseModel):
    """Input schema for port monitoring tool."""

    protocol: Optional[str] = Field(
        default=None,
        description="Filter by protocol: 'tcp' or 'udp'",
    )
    state: Optional[str] = Field(
        default=None,
        description="Filter by state: 'LISTEN', 'ESTABLISHED', etc.",
    )
    port: Optional[int] = Field(
        default=None,
        description="Filter by specific port number",
    )


async def process_monitor(
    filter: Optional[str] = None,
    full_format: bool = True,
) -> Dict[str, Any]:
    """Monitor running processes using the ps command.

    Returns process information including PID, user, CPU usage, memory usage, and command.

    Args:
        filter: Filter processes by name or pattern
        full_format: Show full command line instead of just process name

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - command: The command that was executed
            - processes: List of process info dictionaries
            - count: Number of processes found
            - filter: The filter that was applied
            - error: Error message if operation failed
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = get_ssh_pool()

    # Build ps command
    cmd_parts = ["ps", "aux"]

    command = " ".join(cmd_parts)

    logger.info(f"Executing process monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse output
        lines = result["stdout"].strip().split("\n")
        if len(lines) < 2:
            return {
                "success": True,
                "command": command,
                "processes": [],
                "count": 0,
            }

        processes = []
        for line in lines[1:]:  # Skip header
            parts = line.split(None, 10)  # Split on whitespace, max 11 parts
            if len(parts) < 11:
                continue

            process_info = {
                "user": parts[0],
                "pid": int(parts[1]),
                "cpu_percent": float(parts[2]),
                "mem_percent": float(parts[3]),
                "vsz": int(parts[4]),
                "rss": int(parts[5]),
                "tty": parts[6],
                "stat": parts[7],
                "start": parts[8],
                "time": parts[9],
                "command": parts[10] if len(parts) > 10 else "",
            }

            # Apply filter if specified
            if filter and filter.lower() not in process_info["command"].lower():
                continue

            processes.append(process_info)

        return {
            "success": True,
            "command": command,
            "processes": processes,
            "count": len(processes),
            "filter": filter,
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"Process monitor failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


async def port_monitor(
    protocol: Optional[str] = None,
    state: Optional[str] = None,
    port: Optional[int] = None,
) -> Dict[str, Any]:
    """Monitor network ports and connections using ss or netstat command.

    Returns information about listening ports and active connections.

    Args:
        protocol: Filter by protocol: 'tcp' or 'udp'
        state: Filter by state: 'LISTEN', 'ESTABLISHED', etc.
        port: Filter by specific port number

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - command: The command that was executed
            - ports: List of port info dictionaries
            - count: Number of ports found
            - error: Error message if operation failed
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = get_ssh_pool()

    # Try ss first, fall back to netstat
    try:
        # Check if ss is available
        check_result = await ssh_pool.execute("which ss")
        use_ss = check_result["success"]
    except Exception:
        use_ss = False

    if use_ss:
        cmd_parts = ["ss", "-tlnp" if not protocol or protocol == "tcp" else "-ulnp"]
        command = " ".join(cmd_parts)
    else:
        cmd_parts = ["netstat", "-tlnp" if not protocol or protocol == "tcp" else "-ulnp"]
        command = " ".join(cmd_parts)

    logger.info(f"Executing port monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse output (simplified - full parsing would be more complex)
        lines = result["stdout"].strip().split("\n")
        ports = []

        for line in lines:
            # Simple parsing - look for LISTEN lines
            if "LISTEN" not in line:
                continue

            # Extract port info (simplified)
            parts = line.split()
            if len(parts) >= 5:
                addr = parts[3] if len(parts) > 3 else ""
                pid_info = parts[-1] if parts else ""

                # Parse address for port
                if ":" in addr:
                    _, port_str = addr.rsplit(":", 1)
                    try:
                        port_num = int(port_str)
                    except (ValueError, IndexError):
                        port_num = None
                else:
                    port_num = None

                # Apply filters
                if port and port_num != port:
                    continue

                ports.append({
                    "address": addr,
                    "port": port_num,
                    "state": "LISTEN",
                    "process": pid_info,
                })

        return {
            "success": True,
            "command": command,
            "ports": ports,
            "count": len(ports),
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"Port monitor failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


# Create the LangChain tools
process_monitor_tool = StructuredTool.from_function(
    func=process_monitor,
    name="process_monitor",
    description=(
        "Monitor running processes. Returns PID, user, CPU usage, memory usage, and command. "
        "Use this when the user asks about running processes, CPU usage, or wants to check "
        "if a specific process is running."
    ),
    args_schema=ProcessMonitorInput,
)

port_monitor_tool = StructuredTool.from_function(
    func=port_monitor,
    name="port_monitor",
    description=(
        "Monitor network ports and connections. Returns listening ports and active connections. "
        "Use this when the user asks about open ports, listening services, or network connections."
    ),
    args_schema=PortMonitorInput,
)
