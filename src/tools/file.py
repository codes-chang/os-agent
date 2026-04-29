"""File search tool for finding files and directories."""

import shlex
from typing import Dict, Any, Optional

from pydantic import BaseModel, Field

from src.services.ssh import get_ssh_pool
from src.security.policies import is_protected_path
from src.utils.logging import get_logger
from src.utils.compat import StructuredTool
from src.graph.state import RiskLevel

logger = get_logger(__name__)


class FileSearchInput(BaseModel):
    """Input schema for file search tool."""

    name: str = Field(
        default="*",
        description="File name or pattern to search for (supports wildcards like *.txt)",
    )
    pattern: Optional[str] = Field(
        default=None,
        description="Alias for name - file pattern to search for",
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
    name: str = "*",
    pattern: Optional[str] = None,
    path: str = "/",
    max_depth: int = 10,
    file_type: Optional[str] = None,
    size_limit: Optional[str] = None,
) -> Dict[str, Any]:
    """Search for files or directories matching a pattern using the find command.

    Returns a list of matching files with their paths, sizes, and modification times.

    Args:
        name: File name or pattern to search for (supports wildcards)
        pattern: Alias for name - takes precedence if provided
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
    ssh_pool = await get_ssh_pool()

    # Use pattern if provided, otherwise use name
    search_pattern = pattern if pattern else name

    # Safety check: don't search protected paths
    if is_protected_path(path):
        return {
            "success": False,
            "error": f"Cannot search in protected path: {path}",
            "path": path,
        }

    # Build find command with detailed output
    # Suppress permission errors with 2>/dev/null since some directories require root access
    # Use -ls to show detailed file information (like ls -l)
    cmd_parts = [
        "find",
        shlex.quote(path),
        "-maxdepth",
        str(max_depth),
        "-name",
        shlex.quote(search_pattern),
        "-ls",
    ]

    if file_type:
        # Insert -type before -ls
        # Normalize file_type values: "file" -> "f", "directory" -> "d"
        file_type_map = {
            "file": "f",
            "f": "f",
            "directory": "d",
            "dir": "d",
            "d": "d",
        }
        normalized_type = file_type_map.get(file_type.lower(), file_type)
        ls_index = cmd_parts.index("-ls")
        cmd_parts.insert(ls_index, "-type")
        cmd_parts.insert(ls_index + 1, shlex.quote(normalized_type))

    if size_limit:
        # Insert -size before -ls
        ls_index = cmd_parts.index("-ls")
        cmd_parts.insert(ls_index, "-size")
        cmd_parts.insert(ls_index + 1, shlex.quote(size_limit))

    command = " ".join(cmd_parts) + " 2>/dev/null"

    logger.info(f"Executing file search: {command}")

    try:
        result = await ssh_pool.execute(command)

        # Parse find -ls output format
        # Format: inode permissions links owner group size month day time[:year] name
        files = []
        raw_output = result["stdout"].strip()

        if raw_output:
            for line in raw_output.split("\n"):
                if not line or line.startswith("find:"):
                    continue

                # Parse find -ls output
                # Example: 293114 -rw-r--r-- 1 root root 1234 Jan 15 10:30 /path/to/file
                #          293114 drwxr-xr-x 2 root adm 4096 Apr 18 14:20 /path/to/dir
                parts = line.split()
                if len(parts) >= 11:
                    file_path = " ".join(parts[10:])  # Handle paths with spaces
                    permissions = parts[1]
                    owner = f"{parts[3]}:{parts[4]}"  # owner:group
                    size = parts[5]
                    modified = " ".join(parts[6:10])

                    # Determine if it's a directory
                    is_dir = permissions.startswith('d')
                    size_display = f"{size}B" if not is_dir else f"{size} (dir)"

                    files.append({
                        "path": file_path,
                        "permissions": permissions,
                        "owner": owner,
                        "size": size_display,
                        "modified": modified,
                        "is_dir": is_dir,
                    })

        # Check if command completely failed (no files found and exit code indicates real error)
        if not result["success"] and not files:
            error_msg = result.get("stderr", "Unknown error")
            if "Permission denied" in error_msg or "permission denied" in error_msg:
                error_msg = f"Some directories require elevated permissions. Try searching in a different directory or ensure proper access rights."
            return {
                "success": False,
                "error": f"Command failed: {error_msg}",
                "command": command,
            }

        # Return results with detailed file information
        return {
            "success": True,
            "command": command,
            "files": files,
            "count": len(files),
            "search_path": path,
            "pattern": search_pattern,
            "duration_ms": result.get("duration_ms", 0),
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
            "pattern": search_pattern,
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
    coroutine=file_search,
    name="file_search",
    description=(
        "Search for files or directories by name or pattern. "
        "Supports wildcards, size limits, and type filters. "
        "Use this when the user asks to find files, search for specific file types, "
        "or locate files matching a pattern."
    ),
    args_schema=FileSearchInput,
)
