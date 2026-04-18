"""Policy engine for command execution safety.

This module provides policy validation and enforcement for command execution,
including protected paths, batch operation limits, and user validation.
"""

import re
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field

from src.utils.config import settings


logger = logging.getLogger(__name__)


# Default protected system paths
DEFAULT_PROTECTED_PATHS: Set[str] = {
    "/root",
    "/boot",
    "/etc",
    "/etc/shadow",
    "/etc/passwd",
    "/etc/sudoers",
    "/etc/ssh/sshd_config",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/usr/bin",
    "/usr/sbin",
    "/usr/lib",
    "/sys",
    "/proc",
    "/dev",
}

# Default dangerous command patterns
DEFAULT_DANGEROUS_PATTERNS: List[str] = [
    r"rm\s+-rf\s+/",
    r"dd\s+.*of=/dev/zero",
    r"dd\s+.*of=/dev/null",
    r":\(.*\)\{\s*:\|:&\s*;\s*\}",  # Fork bomb
    r"chmod\s+000\s+/",
    r"kill\s+-9\s+-1",
    r"killall\s+-9",
]

# Default batch operation limits
DEFAULT_BATCH_LIMITS: Dict[str, int] = {
    "file_delete": 100,
    "user_delete": 10,
    "process_kill": 50,
}


@dataclass
class Policy:
    """A policy rule for command execution.

    Attributes:
        name: Unique policy identifier
        description: Human-readable policy description
        enabled: Whether the policy is active
        risk_level: Minimum risk level this policy applies to
        rules: List of rule definitions
        action: Action to take when policy is violated ("block", "warn", "allow")
    """

    name: str
    description: str
    enabled: bool = True
    risk_level: str = "MEDIUM"
    rules: List[Dict[str, Any]] = field(default_factory=list)
    action: str = "warn"


# Default policies
DEFAULT_POLICIES: Dict[str, Policy] = {
    "protected_paths": Policy(
        name="protected_paths",
        description="Block operations on protected system paths",
        enabled=True,
        risk_level="HIGH",
        action="block",
        rules=[],
    ),
    "batch_limits": Policy(
        name="batch_limits",
        description="Enforce batch operation size limits",
        enabled=True,
        risk_level="MEDIUM",
        action="warn",
        rules=[],
    ),
    "username_validation": Policy(
        name="username_validation",
        description="Validate usernames before user operations",
        enabled=True,
        risk_level="MEDIUM",
        action="warn",
        rules=[],
    ),
    "sudo_requirement": Policy(
        name="sudo_requirement",
        description="Identify commands requiring sudo privileges",
        enabled=True,
        risk_level="HIGH",
        action="warn",
        rules=[],
    ),
}


# Policy cache
_policies_cache: Optional[Dict[str, Policy]] = None
_protected_paths_cache: Optional[Set[str]] = None


def load_policies(config_path: Optional[str] = None) -> Dict[str, Policy]:
    """Load policies from configuration file.

    Args:
        config_path: Optional path to policies YAML file

    Returns:
        Dictionary mapping policy names to Policy objects
    """
    global _policies_cache

    if _policies_cache is not None:
        return _policies_cache

    # Start with default policies
    policies = DEFAULT_POLICIES.copy()

    # Load from config if available
    if config_path:
        try:
            import yaml

            config_file = Path(config_path)
            if config_file.exists():
                with open(config_file, "r", encoding="utf-8") as f:
                    policy_config = yaml.safe_load(f)

                if policy_config and "policies" in policy_config:
                    for name, policy_data in policy_config["policies"].items():
                        policies[name] = Policy(**policy_data)

        except Exception as e:
            logger.warning(f"Failed to load policies from {config_path}: {e}")

    _policies_cache = policies
    return policies


def get_policies() -> Dict[str, Policy]:
    """Get the current policies, loading from cache or defaults."""
    return load_policies()


def get_protected_paths() -> Set[str]:
    """Get the set of protected system paths."""
    global _protected_paths_cache

    if _protected_paths_cache is not None:
        return _protected_paths_cache

    # Start with defaults
    paths = DEFAULT_PROTECTED_PATHS.copy()

    # Add from settings
    if hasattr(settings.safety, "blocked_paths"):
        paths.update(settings.safety.blocked_paths)

    _protected_paths_cache = paths
    return paths


def is_protected_path(path: str) -> bool:
    """Check if a path is protected.

    Args:
        path: The path to check

    Returns:
        True if the path is protected, False otherwise
    """
    protected = get_protected_paths()

    # Keep the original path for Unix-style matching
    original_path = path.strip().rstrip("/")

    # Direct match with original path
    if original_path in protected:
        return True

    # Check if path starts with a protected path
    for protected_path in protected:
        protected_normalized = protected_path.rstrip("/")
        # Check if the path is the protected path or within it
        if original_path == protected_normalized:
            return True
        if original_path.startswith(protected_normalized + "/"):
            return True

    return False


class PolicyEngine:
    """Engine for validating commands against safety policies.

    The policy engine checks:
    - Protected path violations
    - Batch operation limits
    - Username validity
    - Sudo requirement detection
    """

    def __init__(self, policies: Optional[Dict[str, Policy]] = None):
        """Initialize the policy engine.

        Args:
            policies: Optional custom policies. If not provided, defaults are used.
        """
        self.policies = policies or get_policies()
        self.protected_paths = get_protected_paths()
        self.batch_limits = DEFAULT_BATCH_LIMITS.copy()

        # Update batch limits from settings
        if hasattr(settings.safety, "max_file_delete_batch"):
            self.batch_limits["file_delete"] = settings.safety.max_file_delete_batch

        # Compile dangerous patterns
        self._dangerous_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in DEFAULT_DANGEROUS_PATTERNS
        ]

    def check_command_allowed(
        self, command: str, risk_level: str = "MEDIUM"
    ) -> tuple[bool, Optional[str]]:
        """Check if a command is allowed by policy.

        Args:
            command: The command to check
            risk_level: The risk level of the command

        Returns:
            Tuple of (allowed, reason) where allowed is True if permitted
            and reason is a string explaining why if not allowed
        """
        # Check against dangerous patterns
        for pattern in self._dangerous_patterns:
            if pattern.search(command):
                return (
                    False,
                    f"Command matches dangerous pattern: {pattern.pattern}",
                )

        # Check protected paths policy
        if self.policies["protected_paths"].enabled:
            for path in self.protected_paths:
                if path in command:
                    if self.policies["protected_paths"].action == "block":
                        return False, f"Operation on protected path: {path}"

        return True, None

    def check_delete_batch_size(
        self, operation_type: str, count: int
    ) -> tuple[bool, Optional[str]]:
        """Check if a batch operation exceeds limits.

        Args:
            operation_type: Type of operation ("file_delete", "user_delete", etc.)
            count: Number of items in the batch

        Returns:
            Tuple of (allowed, reason) where allowed is True if within limits
        """
        limit = self.batch_limits.get(operation_type)

        if limit is None:
            return True, None

        if count > limit:
            return (
                False,
                f"Batch size {count} exceeds limit of {limit} for {operation_type}",
            )

        return True, None

    def should_require_sudo(self, command: str) -> bool:
        """Check if a command requires sudo privileges.

        Args:
            command: The command to check

        Returns:
            True if sudo is typically required for this command
        """
        # Commands that typically require sudo
        sudo_patterns = [
            r"user(add|del|mod)",
            r"group(add|del|mod)",
            r"systemctl\s+(start|stop|restart|enable|disable|mask)",
            r"service\s+\w+\s+(start|stop|restart)",
            r"(apt|yum|dnf)\s+.*",
            r"iptables\s+.*",
            r"firewall-cmd\s+.*",
            r"mount\s+.*",
            r"umount\s+.*",
            r"chmod\s+.*\s*/(etc|boot|root|usr|var)",
            r"chown\s+.*\s*/(etc|boot|root|usr|var)",
            r"rm\s+.*\s*/(etc|boot|root)",
            r"\[.*\].*\|\|\s*rm",  # Check before delete patterns
        ]

        for pattern in sudo_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                return True

        return False

    def validate_username(self, username: str) -> tuple[bool, Optional[str]]:
        """Validate a username for user operations.

        Args:
            username: The username to validate

        Returns:
            Tuple of (valid, reason) where valid is True if username is acceptable
        """
        # Check for system users
        system_users = {
            "root",
            "daemon",
            "bin",
            "sys",
            "sync",
            "games",
            "man",
            "lp",
            "mail",
            "news",
            "uucp",
            "proxy",
            "www-data",
            "backup",
            "list",
            "irc",
            "gnats",
            "nobody",
            "systemd-network",
            "systemd-resolve",
            "messagebus",
            "sshd",
        }

        if username in system_users:
            return False, f"Cannot modify system user: {username}"

        # Check username format
        if not re.match(r"^[a-z_][a-z0-9_-]*$", username):
            return False, f"Invalid username format: {username}"

        # Check length
        if len(username) > 32:
            return False, f"Username too long (max 32 characters): {username}"

        return True, None

    def check_file_operation(
        self, operation: str, path: str, risk_level: str = "MEDIUM"
    ) -> tuple[bool, Optional[str]]:
        """Check if a file operation is allowed.

        Args:
            operation: Type of operation ("read", "write", "delete", "execute")
            path: The file path to operate on
            risk_level: The risk level of the operation

        Returns:
            Tuple of (allowed, reason)
        """
        # Check protected paths for write/delete operations
        if operation in ("write", "delete"):
            if is_protected_path(path):
                return (
                    False,
                    f"{operation.capitalize()} operation on protected path: {path}",
                )

        # Check for dangerous combinations
        if operation == "delete" and risk_level in ("HIGH", "CRITICAL"):
            # Additional scrutiny for high-risk deletions
            if is_protected_path(path):
                return (
                    False,
                    f"High-risk delete on protected path: {path}",
                )

        return True, None


# Global policy engine instance
_policy_engine: Optional[PolicyEngine] = None


def get_policy_engine() -> PolicyEngine:
    """Get the global policy engine instance."""
    global _policy_engine
    if _policy_engine is None:
        _policy_engine = PolicyEngine()
    return _policy_engine


def check_policy(
    command: str, risk_level: str = "MEDIUM"
) -> tuple[bool, Optional[str]]:
    """Check if a command complies with safety policies.

    Convenience function for quick policy checking.

    Args:
        command: The command to check
        risk_level: The risk level of the command

    Returns:
        Tuple of (allowed, reason) where allowed is True if permitted
    """
    engine = get_policy_engine()
    return engine.check_command_allowed(command, risk_level)
