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
    ssh_pool = get_ssh_pool()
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

    # Build useradd command
    cmd_parts = ["sudo", "useradd"]

    if create_home:
        cmd_parts.append("-m")

    if shell:
        cmd_parts.extend(["-s", shell])

    cmd_parts.append(username)

    command = " ".join(cmd_parts)

    logger.info(f"Executing user creation: {command}")

    try:
        # Create user
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Failed to create user: {result['stderr']}",
                "command": command,
                "username": username,
            }

        outputs = [{"command": command, "output": result["stdout"], "success": True}]

        # Add to additional groups if specified
        if groups:
            for group in groups:
                cmd = f"sudo usermod -aG {group} {username}"
                group_result = await ssh_pool.execute(cmd)
                outputs.append({
                    "command": cmd,
                    "output": group_result["stdout"],
                    "success": group_result["success"],
                })

        # Add to sudo group if requested
        if sudo:
            cmd = f"sudo usermod -aG sudo {username}"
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
    ssh_pool = get_ssh_pool()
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

    # Build userdel command
    cmd_parts = ["sudo", "userdel"]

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


# Create the LangChain tools
user_create_tool = StructuredTool.from_function(
    func=user_create,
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
    name="user_delete",
    description=(
        "Delete a user from the system. "
        "This is a MEDIUM risk operation that requires confirmation. "
        "Use this when the user asks to remove a user account."
    ),
    args_schema=UserDeleteInput,
)
