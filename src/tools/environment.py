"""Environment detection tool for system inspection."""

from typing import Dict, Any

from pydantic import BaseModel, Field

from src.services.ssh import get_ssh_pool
from src.utils.logging import get_logger
from src.utils.compat import StructuredTool

logger = get_logger(__name__)


class EnvironmentDetectInput(BaseModel):
    """Input schema for environment detection (no parameters required)."""

    pass


async def environment_detect() -> Dict[str, Any]:
    """Detect the operating system environment and available commands.

    Returns information about the OS distribution, version, kernel,
    available tools, and system resources.

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - environment: Dict with OS, kernel, hostname, uptime
            - resources: Dict with CPU and memory info
            - available_tools: List of available commands
            - raw_data: Raw command outputs
            - duration_ms: Total execution time in milliseconds
    """
    ssh_pool = await get_ssh_pool()

    commands = {
        "os_release": "cat /etc/os-release 2>/dev/null || cat /etc/issue",
        "kernel_release": "uname -r",
        "kernel_build": "uname -v",
        "architecture": "uname -m",
        "hostname": "hostname",
        "current_time": "date '+%Y-%m-%d %H:%M:%S %Z'",
        "uptime": "uptime -p 2>/dev/null || uptime",
        "cpu_info": "lscpu | head -20",
        "memory_info": "free -h",
        "available_commands": "which df du ps find locate netstat ss useradd userdel 2>/dev/null; command -v systemctl; command -v apt-get; command -v yum; command -v dnf",
    }

    results = {}
    total_duration = 0

    for name, command in commands.items():
        try:
            result = await ssh_pool.execute(command)
            results[name] = {
                "success": result["success"],
                "output": result["stdout"] if result["success"] else result["stderr"],
                "command": command,
            }
            total_duration += result["duration_ms"]
        except Exception as e:
            results[name] = {
                "success": False,
                "output": str(e),
                "command": command,
            }

    # Parse OS info
    os_info = {"name": "Unknown", "version": "Unknown"}
    if results["os_release"]["success"]:
        for line in results["os_release"]["output"].split("\n"):
            if line.startswith("PRETTY_NAME="):
                os_info["name"] = line.split("=", 1)[1].strip('"')
            elif line.startswith("VERSION_ID="):
                os_info["version"] = line.split("=", 1)[1].strip('"')

    return {
        "success": True,
        "environment": {
            "os": os_info,
            "kernel": results["kernel_release"]["output"].strip() if results["kernel_release"]["success"] else "Unknown",
            "kernel_build": results["kernel_build"]["output"].strip() if results["kernel_build"]["success"] else "",
            "architecture": results["architecture"]["output"].strip() if results["architecture"]["success"] else "",
            "hostname": results["hostname"]["output"].strip() if results["hostname"]["success"] else "Unknown",
            "current_time": results["current_time"]["output"].strip() if results["current_time"]["success"] else "",
            "uptime": results["uptime"]["output"].strip() if results["uptime"]["success"] else "Unknown",
        },
        "resources": {
            "cpu": results["cpu_info"]["output"] if results["cpu_info"]["success"] else "Unknown",
            "memory": results["memory_info"]["output"] if results["memory_info"]["success"] else "Unknown",
        },
        "available_tools": results["available_commands"]["output"] if results["available_commands"]["success"] else [],
        "raw_data": results,
        "duration_ms": total_duration,
    }


# Create the LangChain tool
environment_detect_tool = StructuredTool.from_function(
    func=environment_detect,
    coroutine=environment_detect,
    name="environment_detect",
    description=(
        "Detect the operating system environment and available commands. "
        "Returns OS distribution, kernel version, hostname, and system resources. "
        "Use this to understand the target system before performing operations."
    ),
    args_schema=EnvironmentDetectInput,
)
