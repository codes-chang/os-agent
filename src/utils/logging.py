"""Logging configuration utilities.

Provides setup_logging() and get_logger() functions for application-wide logging.
"""

import logging
import sys
from pathlib import Path


def setup_logging(log_level: str = "INFO", log_dir: Path = None) -> None:
    """Configure application logging.

    Args:
        log_level: The logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory for log files. Defaults to "logs/" in current directory.

    The logging configuration includes:
    - File handler writing to logs/agent.log
    - Stream handler writing to stdout
    - Standardized format with timestamp, logger name, level, and message
    """
    if log_dir is None:
        log_dir = Path("logs")

    # Create log directory if it doesn't exist
    log_dir.mkdir(exist_ok=True)

    # Convert string log level to logging constant
    level = getattr(logging, log_level.upper(), logging.INFO)

    # Configure the root logger
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "agent.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance.

    Args:
        name: The name for the logger (typically __name__ of the calling module)

    Returns:
        A configured logger instance

    Example:
        >>> from src.utils.logging import get_logger
        >>> logger = get_logger(__name__)
        >>> logger.info("Starting operation")
    """
    return logging.getLogger(name)
