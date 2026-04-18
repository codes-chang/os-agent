"""Services module for OS Agent.

This module provides core service classes for SSH operations and
other infrastructure services.
"""

from .ssh import (
    SSHClient,
    SSHClientPool,
    SSHResult,
    SSHError,
    SSHConnectionError,
    SSHExecutionError,
    get_ssh_pool,
    close_ssh_pool,
)

__all__ = [
    "SSHClient",
    "SSHClientPool",
    "SSHResult",
    "SSHError",
    "SSHConnectionError",
    "SSHExecutionError",
    "get_ssh_pool",
    "close_ssh_pool",
]
