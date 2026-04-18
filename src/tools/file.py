"""File search tool for finding files and directories."""

from typing import Dict, Any, Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from src.services.ssh import get_ssh_pool
from src.security.policies import is_protected_path
from src.utils.logging import get_logger
from src.graph.state import RiskLevel

logger = get_logger(__name__)


class FileSearchInput(BaseModel):
    """Input schema for file search tool."""

    name: str = Field(
        ...,
        description="File name or pattern to search for (supports wildcards like *.txt)",
    )
    path: str = Field(
        default="/",
        description="Directory path to search in",
    )
    max_depth: int = Field(
        default=10,
        description="Maximum directory depth to search",
    )
    file_type: Optional[str] = Field(
        default=None,
        description="Filter by file type: 'f' for regular file, 'd' for directory",
    )
    size_limit: Optional[str] = Field(
        default=None,
        description="Size limit (e.g., '+100M' for larger than 100MB, '-1G' for smaller than 1GB)",
    )


async def file_search(
    name: str,
    path: str = "/",
    max_depth: int = 10,
    file_type: Optional[str] = None,
    size_limit: Optional[str] = None,
) -> Dict[str, Any]:
    """Search for files or directories matching a pattern using the find command.

    Returns a list of matching files with their paths, sizes, and modification times.

    Args:
        name: File name or pattern to search for (supports wildcards)
        path: Directory path to search in (default: /)
        max_depth: Maximum directory depth to search (default: 10)
        file_type: Filter by file type: 'f' for file, 'd' for directory
        size_limit: Size limit (e.g., '+100M', '-1G')

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - command: The command that was executed
            - files: List of matching file paths
            - count: Number of files found
            - search_path: The path that was searched
            - pattern: The search pattern used
            - error: Error message if operation failed
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = get_ssh_pool()

    # Safety check: don't search protected paths
    if is_protected_path(path):
        return {
            "success": False,
            "error": f"Cannot search in protected path: {path}",
            "path": path,
        }

    # Build find command
    cmd_parts = ["find", path, "-maxdepth", str(max_depth), "-name", name]

    if file_type:
        cmd_parts.extend(["-type", file_type])

    if size_limit:
        cmd_parts.extend(["-size", size_limit])

    command = " ".join(cmd_parts)

    logger.info(f"Executing file search: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse output
        files = result["stdout"].strip().split("\n") if result["stdout"].strip() else []
        files = [f for f in files if f]  # Remove empty strings

        return {
            "success": True,
            "command": command,
            "files": files,
            "count": len(files),
            "search_path": path,
            "pattern": name,
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"File search failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


# Create the LangChain tool
file_search_tool = StructuredTool.from_function(
    func=file_search,
    name="file_search",
    description=(
        "Search for files or directories by name or pattern. "
        "Supports wildcards, size limits, and type filters. "
        "Use this when the user asks to find files, search for specific file types, "
        "or locate files matching a pattern."
    ),
    args_schema=FileSearchInput,
)
