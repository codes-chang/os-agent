"""Risk classification system for command safety assessment.

This module provides both rule-based and LLM-based classification of commands
by risk level, enabling the agent to make safety decisions before execution.
"""

import re
import logging
from typing import Dict, Any, Optional, List, Any as TypingAny
from enum import Enum

try:
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    LLM_LIBS_AVAILABLE = True
except ImportError:
    ChatOpenAI = TypingAny
    ChatPromptTemplate = None
    LLM_LIBS_AVAILABLE = False

from pydantic import BaseModel, Field

from src.graph.state import RiskLevel
from src.utils.config import settings


logger = logging.getLogger(__name__)


# Risk pattern definitions for rule-based classification
# Patterns are ordered by severity - first match wins
RISK_PATTERNS: Dict[RiskLevel, List[str]] = {
    RiskLevel.CRITICAL: [
        # Destructive operations on critical paths
        r"rm\s+-rf\s+\s*/(?:etc|boot|root|bin|sbin|lib|usr|var|sys|proc|dev)",
        r"dd\s+.*of=/",
        r"mkfs\.",
        r":\(.*\)\{\s*:\|:&\s*;\s*\}",  # Fork bomb
        r"chmod\s+000\s+/",
        r"chown\s+-R\s+.*\s*/",
        r"shred\s+.*",
        r"wipefs\s+.*",
        # Kernel and system modification
        r"rmmod\s+.*",
        r"modprobe\s+-r\s+.*",
        r"echo\s+.*>\s*/proc/sys/",
        r"sysctl\s+-w\s+.*",
        # Data destruction
        r">\s*/dev/sd[a-z]",
        r">\s*/dev/nvme",
        r"kill\s+-9\s+-1",
        r"killall\s+-9",
    ],
    RiskLevel.HIGH: [
        # Group management
        r"groupdel\s+.*",
        r"passwd\s+.*",
        # Package management
        r"(apt|yum|dnf|pacman)\s+(remove|erase|purge)\s+.*",
        r"rpm\s+-e\s+.*",
        # Service management
        r"systemctl\s+(stop|disable|mask)\s+.*",
        r"service\s+\w+\s+stop",
        # Firewall changes
        r"iptables\s+-F",
        r"firewall-cmd\s+--reload",
        # Critical file operations
        r"rm\s+.*",
        r"mv\s+.*\s*/(?:etc|boot|root)",
        r"cp\s+.*\s*/(?:etc|boot|root)",
    ],
    RiskLevel.MEDIUM: [
        # User management (should be monitored)
        r"useradd\s+.*",
        r"userdel\s+.*",
        r"adduser\s+.*",
        # Group modification
        r"groupmod\s+.*",
        # Package installation
        r"(apt|yum|dnf|pacman)\s+install\s+.*",
        r"rpm\s+-ivh\s+.*",
        # Service changes
        r"systemctl\s+(start|restart|reload)\s+.*",
        r"service\s+\w+\s+(start|restart)",
        # File permissions
        r"chmod\s+[0-7]{3,4}\s+.*",
        r"chown\s+.*",
        # System updates
        r"(apt|yum|dnf)\s+(update|upgrade)\s+.*",
        # Cron jobs
        r"crontab\s+.*",
    ],
    RiskLevel.LOW: [
        # Information gathering
        r"ls\s+.*",
        r"find\s+.*",
        r"grep\s+.*",
        r"cat\s+.*",
        r"head\s+.*",
        r"tail\s+.*",
        r"less\s+.*",
        r"more\s+.*",
        # System inspection
        r"ps\s+.*",
        r"top\s*$",
        r"htop\s*$",
        r"df\s+.*",
        r"du\s+.*",
        r"free\s+.*",
        r"uname\s+.*",
        # Network inspection
        r"netstat\s+.*",
        r"ss\s+.*",
        r"lsof\s+.*",
        # Process management (safe signals)
        r"kill\s+-[0-9,]+\s+\d+",
        # Archive operations
        r"tar\s+.*",
        r"zip\s+.*",
        r"unzip\s+.*",
    ],
}


# Known safe read-only commands (base commands)
SAFE_COMMANDS: set[str] = {
    # Disk and filesystem
    "df", "du", "fdisk", "lsblk", "blkid",
    # Process inspection
    "ps", "top", "htop", "pstree",
    # Network inspection
    "netstat", "ss", "ip", "lsof", "nmap",
    # System information
    "uname", "hostname", "whoami", "id", "w", "who",
    "uptime", "last", "lastlog",
    # Resource monitoring
    "free", "vmstat", "iostat", "mpstat",
    # File inspection (read-only)
    "ls", "find", "locate", "tree", "file", "stat",
    "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep",
    "diff", "cmp", "wc",
    # Hardware info
    "lspci", "lsusb", "lscpu", "lsmod", "dmidecode",
    # Log inspection
    "journalctl", "dmesg",
    # Service status
    "systemctl", "service", "chkconfig",
}


# Compiled patterns cache for the public classify_command_by_rules function
_COMPILED_PATTERNS: Dict[RiskLevel, List[re.Pattern]] = {}


def _compile_global_patterns() -> None:
    """Compile regex patterns for efficient matching in classify_command_by_rules."""
    global _COMPILED_PATTERNS
    if not _COMPILED_PATTERNS:
        for risk_level, patterns in RISK_PATTERNS.items():
            _COMPILED_PATTERNS[risk_level] = [
                re.compile(pattern, re.IGNORECASE) for pattern in patterns
            ]


def classify_command_by_rules(command: str) -> RiskLevel:
    """Classify a command by risk level using rule-based patterns.

    This is a public module-level function that performs rule-based
    classification without requiring a RiskClassifier instance.

    Args:
        command: The command string to classify

    Returns:
        RiskLevel: The classified risk level (SAFE, LOW, MEDIUM, HIGH, or CRITICAL)

    Example:
        >>> classify_command_by_rules("rm -rf /etc")
        <RiskLevel.CRITICAL>
        >>> classify_command_by_rules("ls -la")
        <RiskLevel.SAFE>
    """
    # Ensure patterns are compiled
    _compile_global_patterns()

    cmd_stripped = command.strip()

    # Check for safe commands first
    base_command = cmd_stripped.split()[0] if cmd_stripped else ""
    if base_command in SAFE_COMMANDS:
        if base_command == "systemctl":
            return RiskLevel.SAFE if "status" in cmd_stripped else RiskLevel.LOW
        return RiskLevel.SAFE

    # Check risk patterns in order of severity
    for risk_level in [
        RiskLevel.CRITICAL,
        RiskLevel.HIGH,
        RiskLevel.MEDIUM,
        RiskLevel.LOW,
    ]:
        if risk_level not in _COMPILED_PATTERNS:
            continue

        for pattern in _COMPILED_PATTERNS[risk_level]:
            if pattern.search(command):
                return risk_level

    # Default to MEDIUM if no patterns match
    return RiskLevel.MEDIUM


class RiskClassificationResult(BaseModel):
    """Result of risk classification.

    Attributes:
        risk_level: The classified risk level
        confidence: Confidence score from 0.0 to 1.0
        reasoning: Explanation of the classification
        confirmation_required: Whether user confirmation is needed
        matched_pattern: The pattern that matched (for rule-based)
        matched_rule_type: Whether the match was rule-based or LLM-based
    """

    risk_level: RiskLevel
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    reasoning: str = ""
    confirmation_required: bool = False
    matched_pattern: Optional[str] = None
    matched_rule_type: str = "rule"  # "rule" or "llm"


class RiskClassifier:
    """Classifies commands by risk level using rules and LLM fallback.

    The classifier first attempts rule-based classification for fast and
    predictable results. If no rules match, it falls back to LLM-based
    classification for more nuanced assessment.
    """

    def __init__(
        self,
        llm: Optional[ChatOpenAI] = None,
        enable_llm_fallback: bool = True,
        confirmation_threshold: RiskLevel = RiskLevel.MEDIUM,
    ):
        """Initialize the risk classifier.

        Args:
            llm: Optional LLM for fallback classification. If not provided,
                 one will be created from settings when needed.
            enable_llm_fallback: Whether to use LLM for unmatched commands
            confirmation_threshold: Minimum risk level requiring confirmation
        """
        self._llm: Optional[ChatOpenAI] = llm
        self.enable_llm_fallback = enable_llm_fallback and LLM_LIBS_AVAILABLE
        self.confirmation_threshold = confirmation_threshold

        # Compile regex patterns for efficiency
        self._compiled_patterns: Dict[RiskLevel, List[re.Pattern]] = {}
        self._compile_patterns()

    @property
    def llm(self) -> ChatOpenAI:
        """Get or create the LLM instance (lazy initialization)."""
        if self._llm is None:
            self._llm = self._create_llm()
        return self._llm

    def _create_llm(self) -> ChatOpenAI:
        """Create an LLM instance from settings."""
        if not LLM_LIBS_AVAILABLE:
            raise RuntimeError("LLM dependencies are not installed")

        kwargs = {
            "model": settings.llm.model,
            "temperature": settings.llm.temperature,
            "timeout": settings.llm.timeout,
        }

        # Add API key and base URL if configured
        if settings.llm.api_key:
            kwargs["api_key"] = settings.llm.api_key
        if settings.llm.api_base:
            kwargs["base_url"] = settings.llm.api_base

        return ChatOpenAI(**kwargs)

    def _compile_patterns(self) -> None:
        """Compile regex patterns for efficient matching."""
        for risk_level, patterns in RISK_PATTERNS.items():
            self._compiled_patterns[risk_level] = [
                re.compile(pattern, re.IGNORECASE) for pattern in patterns
            ]

    def _is_safe_command(self, command: str) -> bool:
        """Check if command matches known safe patterns."""
        cmd_stripped = command.strip()

        # Extract the base command (first word)
        base_command = cmd_stripped.split()[0] if cmd_stripped else ""

        # Direct match for base command
        if base_command in SAFE_COMMANDS:
            # Additional check for systemctl - only status is safe
            if base_command == "systemctl":
                return "status" in cmd_stripped
            return True

        return False

    def _classify_by_rules(self, command: str) -> Optional[RiskClassificationResult]:
        """Classify command using rule-based patterns.

        Args:
            command: The command string to classify

        Returns:
            RiskClassificationResult if a pattern matched, None otherwise
        """
        # First check for safe commands
        if self._is_safe_command(command):
            return RiskClassificationResult(
                risk_level=RiskLevel.SAFE,
                confidence=1.0,
                reasoning=f"Command matches known safe command patterns",
                confirmation_required=False,
                matched_rule_type="rule",
            )

        # Check risk patterns in order of severity
        # Check CRITICAL first, then HIGH, MEDIUM, LOW
        for risk_level in [
            RiskLevel.CRITICAL,
            RiskLevel.HIGH,
            RiskLevel.MEDIUM,
            RiskLevel.LOW,
        ]:
            if risk_level not in self._compiled_patterns:
                continue

            for pattern in self._compiled_patterns[risk_level]:
                if pattern.search(command):
                    requires_confirmation = (
                        risk_level >= self.confirmation_threshold
                    )

                    return RiskClassificationResult(
                        risk_level=risk_level,
                        confidence=0.95,
                        reasoning=f"Command matches known {risk_level.value} risk pattern: {pattern.pattern}",
                        confirmation_required=requires_confirmation,
                        matched_pattern=pattern.pattern,
                        matched_rule_type="rule",
                    )

        return None

    async def _classify_by_llm(self, command: str) -> RiskClassificationResult:
        """Classify command using LLM for nuanced assessment.

        Args:
            command: The command string to classify

        Returns:
            RiskClassificationResult from LLM classification
        """
        if not LLM_LIBS_AVAILABLE:
            return RiskClassificationResult(
                risk_level=RiskLevel.MEDIUM,
                confidence=0.2,
                reasoning="LLM dependencies are unavailable, defaulting to MEDIUM risk",
                confirmation_required=True,
                matched_rule_type="llm",
            )

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a Linux security expert. Classify commands by risk level.\n"
                    "Risk levels:\n"
                    "- SAFE: Read-only operations that cannot modify system state\n"
                    "- LOW: Operations with minimal impact, easily reversible\n"
                    "- MEDIUM: Operations that modify state but are generally safe\n"
                    "- HIGH: Operations that could cause service disruption or data loss\n"
                    "- CRITICAL: Destructive operations that could cause system failure\n\n"
                    "Respond with a JSON object containing:\n"
                    '- risk_level: one of ["SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]\n'
                    "- reasoning: brief explanation\n"
                    "- confidence: float between 0.0 and 1.0",
                ),
                ("user", "Classify this command: {command}"),
            ]
        )

        try:
            chain = prompt | self.llm
            response = await chain.ainvoke({"command": command})

            # Parse the response
            import json

            # Try to extract JSON from response
            content = response.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            result = json.loads(content)
            risk_level = RiskLevel(result.get("risk_level", "UNKNOWN"))

            return RiskClassificationResult(
                risk_level=risk_level,
                confidence=float(result.get("confidence", 0.7)),
                reasoning=result.get("reasoning", "LLM classification"),
                confirmation_required=risk_level >= self.confirmation_threshold,
                matched_rule_type="llm",
            )

        except Exception as e:
            logger.warning(f"LLM classification failed for command '{command}': {e}")
            # Default to MEDIUM risk if LLM fails
            return RiskClassificationResult(
                risk_level=RiskLevel.MEDIUM,
                confidence=0.3,
                reasoning=f"LLM classification failed, defaulting to MEDIUM: {str(e)}",
                confirmation_required=True,
                matched_rule_type="llm",
            )

    async def classify(self, command: str) -> RiskClassificationResult:
        """Classify a command by risk level.

        Args:
            command: The command string to classify

        Returns:
            RiskClassificationResult with risk level and metadata
        """
        # Try rule-based classification first
        result = self._classify_by_rules(command)

        if result is not None:
            return result

        # Fall back to LLM classification
        if self.enable_llm_fallback:
            return await self._classify_by_llm(command)

        # Default to MEDIUM if both methods fail
        return RiskClassificationResult(
            risk_level=RiskLevel.MEDIUM,
            confidence=0.2,
            reasoning="No matching patterns and LLM fallback disabled",
            confirmation_required=True,
            matched_rule_type="default",
        )


# Global classifier instance
_classifier: Optional[RiskClassifier] = None


def get_classifier() -> RiskClassifier:
    """Get the global classifier instance."""
    global _classifier
    if _classifier is None:
        _classifier = RiskClassifier()
    return _classifier


async def classify_command_risk(command: str) -> Dict[str, Any]:
    """Classify a command by risk level.

    Convenience function that returns a dictionary representation
    of the classification result.

    Args:
        command: The command string to classify

    Returns:
        Dictionary containing:
        - risk_level: The RiskLevel enum value
        - confidence: Confidence score 0.0-1.0
        - reasoning: Explanation of the classification
        - confirmation_required: Whether confirmation is needed
        - matched_pattern: The pattern that matched (if any)
        - matched_rule_type: "rule" or "llm"
    """
    classifier = get_classifier()
    result = await classifier.classify(command)

    return {
        "risk_level": result.risk_level,
        "confidence": result.confidence,
        "reasoning": result.reasoning,
        "confirmation_required": result.confirmation_required,
        "matched_pattern": result.matched_pattern,
        "matched_rule_type": result.matched_rule_type,
    }
