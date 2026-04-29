"""Process and port monitoring tools for system inspection."""

from typing import Dict, Any, Optional, List

from pydantic import BaseModel, Field

from src.services.ssh import get_ssh_pool
from src.utils.logging import get_logger
from src.utils.compat import StructuredTool

logger = get_logger(__name__)


def _is_observer_command(command: str) -> bool:
    """Return True for commands used only to collect process snapshots."""
    normalized = " ".join((command or "").lower().split())
    observer_markers = ("ps aux", "ps -ef")

    for marker in observer_markers:
        if (
            normalized == marker
            or normalized.startswith(f"{marker} ")
            or normalized.endswith(f" {marker}")
            or f" {marker} " in normalized
        ):
            return True
    return False


class ProcessMonitorInput(BaseModel):
    """Input schema for process monitoring tool."""

    process_name: Optional[str] = Field(
        default=None,
        description="Specific process name to look for (e.g., 'nginx', 'python')",
    )
    filter: Optional[str] = Field(
        default=None,
        description="Filter processes by name or pattern (e.g., 'nginx', 'python')",
    )
    filter_by: Optional[str] = Field(
        default=None,
        description="Optional ranking mode: 'cpu' or 'memory'",
    )
    limit: int = Field(
        default=8,
        description="Maximum number of process rows to return",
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
    process_name: Optional[str] = None,
    filter: Optional[str] = None,
    filter_by: Optional[str] = None,
    limit: int = 8,
    full_format: bool = True,
) -> Dict[str, Any]:
    """Monitor running processes using the ps command.

    Returns process information including PID, user, CPU usage, memory usage, and command.

    Args:
        process_name: Specific process name to filter by
        filter: Backward-compatible alias for process_name
        filter_by: Optional ranking mode: cpu or memory
        limit: Maximum number of returned rows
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
    ssh_pool = await get_ssh_pool()
    name_filter = process_name or filter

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
                "rss_mib": round(int(parts[5]) / 1024, 1),
                "tty": parts[6],
                "stat": parts[7],
                "start": parts[8],
                "time": parts[9],
                "command": parts[10] if len(parts) > 10 else "",
            }

            if _is_observer_command(process_info["command"]):
                continue

            # Apply filter if specified
            if name_filter and name_filter.lower() not in process_info["command"].lower():
                continue

            processes.append(process_info)

        total_count = len(processes)
        sort_mode = (filter_by or "").lower()
        if sort_mode == "cpu":
            processes.sort(key=lambda p: p.get("cpu_percent", 0), reverse=True)
        elif sort_mode in {"memory", "mem"}:
            processes.sort(
                key=lambda p: (p.get("mem_percent", 0), p.get("rss", 0)),
                reverse=True,
            )

        if limit > 0:
            processes = processes[:limit]

        return {
            "success": True,
            "command": command,
            "processes": processes,
            "count": total_count,
            "returned_count": len(processes),
            "process_name": name_filter,
            "filter_by": sort_mode or None,
            "filter": name_filter,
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
    """Monitor network ports and connections using ss command.

    Uses /proc filesystem to match port to process without requiring root.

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
    ssh_pool = await get_ssh_pool()

    # Common services by port for fallback identification
    common_services = {
        21: "ftp",
        22: "ssh",
        80: "http",
        443: "https",
        3306: "mysql",
        5432: "postgresql",
        6379: "redis",
        27017: "mongodb",
        9200: "elasticsearch",
        5672: "rabbitmq",
        8080: "http-proxy",
        8000: "http-alt",
        3000: "nodejs",
        1521: "oracle",
        1522: "oracle",
    }

    proto_flag = 't' if not protocol or protocol == 'tcp' else 'u'
    command = f"ss -{proto_flag}ln"

    logger.info(f"Executing port monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse ss output to get listening ports
        lines = result["stdout"].strip().split("\n")
        port_entries = []

        for line in lines:
            if "LISTEN" not in line or line.startswith("Netid") or line.startswith("State"):
                continue

            parts = line.split()
            if len(parts) < 4:
                continue

            local_addr = parts[3]
            port_num = None

            if ":" in local_addr:
                try:
                    addr_parts = local_addr.rsplit(":", 1)
                    port_str = addr_parts[1].rstrip("*").strip("[]")
                    if port_str and port_str.isdigit():
                        port_num = int(port_str)
                except (ValueError, IndexError):
                    pass

            # Apply filters
            if port is not None and port_num != port:
                continue

            if port_num is not None:
                port_entries.append({
                    "address": local_addr,
                    "port": port_num,
                    "state": "LISTEN",
                })

        # Build a script to match ports to processes using /proc/net/tcp
        # This works without root by reading /proc filesystem
        ports_with_info = []
        for entry in port_entries:
            port_num = entry["port"]
            process_info = "unknown"

            # Try to find process using /proc/net/tcp (hex port format)
            hex_port = f"{port_num:04X}"

            # Script to find which process is using this port
            script = f'''
for pid in $(ls -1 /proc 2>/dev/null | grep -E '^[0-9]+$'); do
    if [ -f "/proc/$pid/net/tcp" ]; then
        if grep -q ":{hex_port} " /proc/$pid/net/tcp 2>/dev/null; then
            cat /proc/$pid/comm 2>/dev/null && exit 0
        fi
    fi
    if [ -f "/proc/$pid/net/tcp6" ]; then
        if grep -q ":{hex_port} " /proc/$pid/net/tcp6 2>/dev/null; then
            cat /proc/$pid/comm 2>/dev/null && exit 0
        fi
    fi
done
echo ""
'''

            script_result = await ssh_pool.execute(script)
            if script_result["success"] and script_result["stdout"].strip():
                process_info = script_result["stdout"].strip()
            elif port_num in common_services:
                process_info = f"{common_services[port_num]} (standard)"

            ports_with_info.append({
                "address": entry["address"],
                "port": port_num,
                "state": "LISTEN",
                "process": process_info,
            })

        return {
            "success": True,
            "command": command,
            "ports": ports_with_info,
            "count": len(ports_with_info),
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
    coroutine=process_monitor,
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
    coroutine=port_monitor,
    name="port_monitor",
    description=(
        "Monitor network ports and connections. Returns listening ports and active connections. "
        "Use this when the user asks about open ports, listening services, or network connections."
    ),
    args_schema=PortMonitorInput,
)
