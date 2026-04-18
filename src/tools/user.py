"""User management tools for creating and deleting users."""

from typing import Dict, Any, Optional, List

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from src.services.ssh import get_ssh_pool
from src.security.policies import check_policy, PolicyEngine
from src.security.classifier import classify_command_risk
from src.graph.state import RiskLevel
from src.utils.logging import get_logger

logger = get_logger(__name__)


class UserCreateInput(BaseModel):
    """Input schema for user creation tool."""

    username: str = Field(
        ...,
        description="Username for the new user (must be a valid Linux username)",
    )
    create_home: bool = Field(
        default=True,
        description="Whether to create a home directory for the user",
    )
    shell: Optional[str] = Field(
        default="/bin/bash",
        description="Default shell for the user",
    )
    groups: Optional[List[str]] = Field(
        default=None,
        description="Additional groups to add the user to",
    )
    sudo: bool = Field(
        default=False,
        description="Whether to add the user to sudo group (requires confirmation)",
    )


class UserDeleteInput(BaseModel):
    """Input schema for user deletion tool."""

    username: str = Field(
        ...,
        description="Username to delete",
    )
    remove_home: bool = Field(
        default=True,
        description="Whether to remove the user's home directory",
    )


class UserListInput(BaseModel):
    """Input schema for user listing tool."""

    filter: Optional[str] = Field(
        default=None,
        description="Optional filter to match usernames (e.g., 'test' for test users)",
    )
    include_system: bool = Field(
        default=False,
        description="Whether to include system users (UID < 1000)",
    )


async def user_create(
    username: str,
    create_home: bool = True,
    shell: Optional[str] = "/bin/bash",
    groups: Optional[List[str]] = None,
    sudo: bool = False,
) -> Dict[str, Any]:
    """Create a new user on the system using useradd command.

    This operation requires sudo privileges and will be prompted for confirmation.

    Args:
        username: Username for the new user
        create_home: Whether to create a home directory
        shell: Default shell for the user
        groups: Additional groups to add the user to
        sudo: Whether to add the user to sudo group

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - username: The username that was created
            - commands: List of commands executed with results
            - message: Success message
            - error: Error message if operation failed
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = await get_ssh_pool()
    policy_engine = PolicyEngine()

    # Validate username
    valid, error = policy_engine.validate_username(username)
    if not valid:
        return {
            "success": False,
            "error": error,
            "username": username,
        }

    # Check if sudo is requested (HIGH risk operation)
    if sudo:
        allowed, error = check_policy("command", command=f"usermod -aG sudo {username}")
        if not allowed:
            return {
                "success": False,
                "error": f"Cannot add user to sudo group: {error}",
                "username": username,
            }

    # Build useradd command with passwordless sudo
    cmd_parts = ["sudo", "-n", "useradd"]  # -n flag for non-interactive, passwordless sudo

    if create_home:
        cmd_parts.append("-m")

    if shell:
        cmd_parts.extend(["-s", shell])

    cmd_parts.append(username)

    command = " ".join(cmd_parts)

    logger.info(f"Executing user creation: {command}")

    try:
        # Create user
        logger.info(f"SSH Host: {ssh_pool.host}, User: {ssh_pool.username}")
        logger.info(f"Executing command: {command}")

        result = await ssh_pool.execute(command)
        logger.info(f"Command result - success: {result['success']}, exit_code: {result['exit_code']}, stdout: {result['stdout'][:200] if result['stdout'] else ''}, stderr: {result['stderr'][:200] if result['stderr'] else ''}")

        if not result["success"]:
            error_msg = result.get("stderr", result.get("error", "Unknown error"))
            # Check for common errors
            if "Connection failed" in error_msg:
                error_msg = f"Cannot connect to SSH server at {ssh_pool.host}. Please check network connectivity and server status."
            elif "a password is required" in error_msg.lower():
                error_msg = "sudo requires a password. Please configure passwordless sudo or provide sudo credentials."

            logger.error(f"User creation command failed: {error_msg}")
            return {
                "success": False,
                "error": f"Failed to create user: {error_msg}",
                "command": command,
                "username": username,
            }

        outputs = [{"command": command, "output": result["stdout"], "success": True}]

        # Add to additional groups if specified
        if groups:
            for group in groups:
                cmd = f"sudo -n usermod -aG {group} {username}"
                group_result = await ssh_pool.execute(cmd)
                outputs.append({
                    "command": cmd,
                    "output": group_result["stdout"],
                    "success": group_result["success"],
                })

        # Add to sudo group if requested
        if sudo:
            cmd = f"sudo -n usermod -aG sudo {username}"
            sudo_result = await ssh_pool.execute(cmd)
            outputs.append({
                "command": cmd,
                "output": sudo_result["stdout"],
                "success": sudo_result["success"],
            })

        return {
            "success": True,
            "username": username,
            "commands": outputs,
            "message": f"User '{username}' created successfully" +
                       (f" with sudo access" if sudo else ""),
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"User creation failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "username": username,
        }


async def user_delete(
    username: str,
    remove_home: bool = True,
) -> Dict[str, Any]:
    """Delete a user from the system using userdel command.

    This is a MEDIUM risk operation and requires confirmation.

    Args:
        username: Username to delete
        remove_home: Whether to remove the user's home directory

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - username: The username that was deleted
            - command: The command that was executed
            - message: Success message
            - error: Error message if operation failed
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = await get_ssh_pool()
    policy_engine = PolicyEngine()

    # Validate username
    valid, error = policy_engine.validate_username(username)
    if not valid:
        return {
            "success": False,
            "error": error,
            "username": username,
        }

    # Check for protected usernames
    if username in ["root"]:
        return {
            "success": False,
            "error": f"Cannot delete protected user: {username}",
            "username": username,
        }

    # Build userdel command with passwordless sudo
    cmd_parts = ["sudo", "-n", "userdel"]

    if remove_home:
        cmd_parts.append("-r")

    cmd_parts.append(username)

    command = " ".join(cmd_parts)

    logger.info(f"Executing user deletion: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Failed to delete user: {result['stderr']}",
                "command": command,
                "username": username,
            }

        return {
            "success": True,
            "username": username,
            "command": command,
            "message": f"User '{username}' deleted successfully" +
                       (f" along with home directory" if remove_home else ""),
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"User deletion failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "username": username,
        }


async def user_list(
    filter: Optional[str] = None,
    include_system: bool = False,
) -> Dict[str, Any]:
    """List all user accounts on the system.

    This is a SAFE read-only operation that queries user information.

    Args:
        filter: Optional filter to match usernames
        include_system: Whether to include system users (UID < 1000)

    Returns:
        Dictionary containing:
            - success: Whether the operation succeeded
            - users: List of user information dictionaries
            - count: Total number of users returned
            - filter: The filter that was applied
            - duration_ms: Execution time in milliseconds
    """
    ssh_pool = await get_ssh_pool()

    try:
        # Get all users from /etc/passwd
        logger.info(f"SSH Host: {ssh_pool.host}, Listing users...")
        command = "cat /etc/passwd"
        result = await ssh_pool.execute(command)
        logger.info(f"User list command - success: {result['success']}, stdout length: {len(result.get('stdout', ''))}")

        if not result["success"]:
            return {
                "success": False,
                "error": f"Failed to read user database: {result['stderr']}",
                "command": command,
            }

        users = []
        stdout = result.get("stdout", "")

        for line in stdout.strip().split("\n"):
            if not line:
                continue

            # Parse /etc/passwd format: username:x:uid:gid:gecos:home:shell
            parts = line.split(":")
            if len(parts) < 7:
                continue

            username = parts[0]
            try:
                uid = int(parts[2])
            except ValueError:
                continue

            # Skip system users unless requested
            if not include_system and uid < 1000:
                continue

            # Apply filter if specified
            if filter and filter.lower() not in username.lower():
                continue

            users.append({
                "username": username,
                "uid": uid,
                "gid": int(parts[3]) if parts[3].isdigit() else parts[3],
                "gecos": parts[4],
                "home": parts[5],
                "shell": parts[6],
            })

        return {
            "success": True,
            "users": users,
            "count": len(users),
            "filter": filter or "",
            "include_system": include_system,
            "duration_ms": result.get("duration_ms", 0),
        }

    except Exception as e:
        logger.error(f"User listing failed: {e}")
        return {
            "success": False,
            "error": str(e),
        }


# Create the LangChain tools
user_create_tool = StructuredTool.from_function(
    func=user_create,
    coroutine=user_create,
    name="user_create",
    description=(
        "Create a new user on the system. "
        "Requires sudo privileges. "
        "Use this when the user asks to create a new user account."
    ),
    args_schema=UserCreateInput,
)

user_delete_tool = StructuredTool.from_function(
    func=user_delete,
    coroutine=user_delete,
    name="user_delete",
    description=(
        "Delete a user from the system. "
        "This is a MEDIUM risk operation that requires confirmation. "
        "Use this when the user asks to remove a user account."
    ),
    args_schema=UserDeleteInput,
)

user_list_tool = StructuredTool.from_function(
    func=user_list,
    coroutine=user_list,
    name="user_list",
    description=(
        "List all user accounts on the system. "
        "This is a SAFE read-only operation. "
        "Use this when the user asks what users exist, to list users, or to see user information."
    ),
    args_schema=UserListInput,
)
