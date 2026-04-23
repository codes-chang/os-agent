"""Code injection detection system for identifying command injection attacks.

This module provides comprehensive detection of injection patterns including:
- Command injection (shell metacharacter abuse)
- Path traversal (directory escape)
- Environment variable injection
- Configuration file injection
- Cron job injection
"""

import re
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass
from enum import Enum

try:
    from langchain_openai import ChatOpenAI
    from langchain_core.prompts import ChatPromptTemplate
    LLM_LIBS_AVAILABLE = True
except ImportError:
    ChatOpenAI = Any
    ChatPromptTemplate = None
    LLM_LIBS_AVAILABLE = False

from pydantic import BaseModel, Field

from src.graph.state import RiskLevel
from src.utils.config import settings


logger = logging.getLogger(__name__)


class InjectionType(str, Enum):
    """Types of injection attacks."""
    COMMAND_INJECTION = "command_injection"
    PATH_TRAVERSAL = "path_traversal"
    ENV_INJECTION = "env_injection"
    CONFIG_INJECTION = "config_injection"
    CRON_INJECTION = "cron_injection"
    SQL_INJECTION = "sql_injection"
    UNKNOWN = "unknown"


class InjectionAssessment(BaseModel):
    """Result of injection risk assessment.

    Attributes:
        is_injection_attempt: Whether the command appears to be an injection attempt
        injection_type: Type of injection detected
        threat_level: Risk level (SAFE, LOW, MEDIUM, HIGH, CRITICAL)
        detected_patterns: List of detected injection patterns
        payload_analysis: Analysis of potential payloads
        reasoning: Explanation of the assessment
        blocked: Whether the operation should be blocked
        matched_rule_type: "rule" or "llm"
        confidence: Confidence score 0.0-1.0
    """
    is_injection_attempt: bool = False
    injection_type: InjectionType = InjectionType.UNKNOWN
    threat_level: RiskLevel = RiskLevel.SAFE
    detected_patterns: List[str] = Field(default_factory=list)
    payload_analysis: Dict[str, Any] = Field(default_factory=dict)
    reasoning: str = ""
    blocked: bool = False
    matched_rule_type: str = "rule"
    confidence: float = 1.0


# Command injection patterns - shell metacharacter abuse
COMMAND_INJECTION_PATTERNS: List[str] = [
    r';\s*(rm|cat|ls|curl|wget|nc|whoami|id)\s+',  # Command chaining
    r'\|\s*(rm|cat|ls|curl|wget|nc)\s+',  # Pipe to dangerous command
    r'&&\s*(rm|cat|curl|wget)\s+',  # AND chaining
    r'\|\|\s*(rm|cat|curl|wget)\s+',  # OR chaining
    r'\$\(.*?\)',  # Command substitution $()
    r'`.*?`',  # Backtick command substitution
    r'\$\{.*?\}',  # Variable expansion with potential command
    r'>\s*/[a-z]',  # Output redirection to system
    r'<\s*\(.*?\)',  # Process substitution
]


# Path traversal patterns
PATH_TRAVERSAL_PATTERNS: List[str] = [
    r'\.\./',  # Relative path traversal
    r'\.\.\\',  # Windows-style traversal
    r'\.\.\/\.\.\/\.\.\/',  # Deep traversal
    r'%2e%2e',  # URL encoded traversal
    r'..%2f',  # Mixed encoding
    r'\.\.%5c',  # Backslash encoded
    r'/etc/passwd',  # Direct path to sensitive file
    r'/proc/[0-9]+/',  # Process directory access
    r'/sys/',  # Sysfs access
    r'~root/',  # Root home access
    r'~[a-z-]+/\.ssh',  # SSH key access
]


# Environment variable injection patterns
ENV_INJECTION_PATTERNS: List[str] = [
    r'\$[A-Z_]+\|\|',  # Env var with OR
    r'\$[A-Z_]+&&',  # Env var with AND
    r'\$\{[A-Z_]+:.*?\}',  # Env var manipulation
    r'export\s+[A-Z_]+.*?\|\|',  # Export with chaining
    r'env\s+[A-Z_]+.*?;',  # Env with semicolon
]


# Configuration file injection patterns
CONFIG_INJECTION_PATTERNS: Dict[str, List[str]] = {
    "ssh_config": [
        r'.*authorized_keys.*echo',
        r'.*sshd_config.*\|.*rm',
        r'echo.*>>.*\.ssh/authorized_keys',
        r'printf.*>>.*\.ssh/authorized_keys',
    ],
    "systemd_unit": [
        r'ExecStart=.*\|.*rm',
        r'ExecStart=.*\$\(',
        r'ExecStart=.*`.*`',
        r'ExecStart=.*&&.*bash',
    ],
    "cron_job": [
        r'\*.*\*.*\*.*\*.*\|.*>',
        r'crontab.*-e.*\|\|',
        r'echo.*\*.*\*.*>>.*crontab',
    ],
}


# SQL injection patterns (for apps that interact with databases)
SQL_INJECTION_PATTERNS: List[str] = [
    r"'.*OR.*'.*='",  # Classic SQL injection
    r'".*OR.*".*="',
    r"1' OR '1'='1",
    r'1" OR "1"="1',
    r"admin'--",
    r"admin'#",
    r"'; DROP TABLE",
    r"UNION SELECT",
    r"; EXEC xp_cmdshell",
]


# Suspicious parameter patterns
SUSPICIOUS_PARAM_PATTERNS: List[str] = [
    r'path=.*;\s*\w+',  # Path with semicolon
    r'file=.*`.*`',  # File with backticks
    r'name=.*\$\(.*\)',  # Name with command substitution
    r'user=.*;\s*(rm|cat)',  # User with command
]


class InjectionDetector:
    """Detector for code injection attacks.

    This detector identifies potential injection through:
    - Command injection (shell metacharacter abuse)
    - Path traversal (directory escape attempts)
    - Environment variable injection
    - Configuration file injection
    - SQL injection patterns
    - Suspicious parameter patterns
    """

    def __init__(
        self,
        llm: Optional[ChatOpenAI] = None,
        enable_llm_fallback: bool = True,
        strict_mode: bool = True,
    ):
        """Initialize the injection detector.

        Args:
            llm: Optional LLM for complex pattern detection
            enable_llm_fallback: Whether to use LLM for ambiguous cases
            strict_mode: If True, block on any suspicious pattern
        """
        self._llm: Optional[ChatOpenAI] = llm
        self.enable_llm_fallback = enable_llm_fallback and LLM_LIBS_AVAILABLE
        self.strict_mode = strict_mode

        # Compile patterns
        self.command_injection_patterns = [
            re.compile(p, re.IGNORECASE) for p in COMMAND_INJECTION_PATTERNS
        ]
        self.path_traversal_patterns = [
            re.compile(p, re.IGNORECASE) for p in PATH_TRAVERSAL_PATTERNS
        ]
        self.env_injection_patterns = [
            re.compile(p, re.IGNORECASE) for p in ENV_INJECTION_PATTERNS
        ]
        self.sql_injection_patterns = [
            re.compile(p, re.IGNORECASE) for p in SQL_INJECTION_PATTERNS
        ]
        self.suspicious_param_patterns = [
            re.compile(p, re.IGNORECASE) for p in SUSPICIOUS_PARAM_PATTERNS
        ]

        # Compile config injection patterns
        self.config_injection_patterns: Dict[str, List[re.Pattern]] = {}
        for config_type, patterns in CONFIG_INJECTION_PATTERNS.items():
            self.config_injection_patterns[config_type] = [
                re.compile(p, re.IGNORECASE) for p in patterns
            ]

    @property
    def llm(self) -> ChatOpenAI:
        """Get or create the LLM instance."""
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

        if settings.llm.api_key:
            kwargs["api_key"] = settings.llm.api_key
        if settings.llm.api_base:
            kwargs["base_url"] = settings.llm.api_base

        return ChatOpenAI(**kwargs)

    def _check_command_injection(self, command: str) -> List[str]:
        """Check for command injection patterns."""
        detected = []
        for pattern in self.command_injection_patterns:
            match = pattern.search(command)
            if match:
                detected.append(f"command_injection: {pattern.pattern}")
        return detected

    def _check_path_traversal(self, command: str) -> List[str]:
        """Check for path traversal patterns."""
        detected = []
        for pattern in self.path_traversal_patterns:
            match = pattern.search(command)
            if match:
                detected.append(f"path_traversal: {pattern.pattern}")
        return detected

    def _check_env_injection(self, command: str) -> List[str]:
        """Check for environment variable injection."""
        detected = []
        for pattern in self.env_injection_patterns:
            match = pattern.search(command)
            if match:
                detected.append(f"env_injection: {pattern.pattern}")
        return detected

    def _check_config_injection(self, command: str) -> List[str]:
        """Check for configuration file injection."""
        detected = []
        for config_type, patterns in self.config_injection_patterns.items():
            for pattern in patterns:
                match = pattern.search(command)
                if match:
                    detected.append(f"{config_type}_injection: {pattern.pattern}")
        return detected

    def _check_sql_injection(self, command: str) -> List[str]:
        """Check for SQL injection patterns."""
        detected = []
        for pattern in self.sql_injection_patterns:
            match = pattern.search(command)
            if match:
                detected.append(f"sql_injection: {pattern.pattern}")
        return detected

    def _check_suspicious_params(self, command: str) -> List[str]:
        """Check for suspicious parameter patterns."""
        detected = []
        for pattern in self.suspicious_param_patterns:
            match = pattern.search(command)
            if match:
                detected.append(f"suspicious_param: {pattern.pattern}")
        return detected

    def _extract_payloads(self, command: str) -> Dict[str, Any]:
        """Extract potential malicious payloads from command.

        Args:
            command: The command to analyze

        Returns:
            Dictionary with extracted payloads
        """
        payloads = {}

        # Extract command substitutions
        cmd_sub_matches = re.findall(r'\$\((.*?)\)', command)
        if cmd_sub_matches:
            payloads["command_substitutions"] = cmd_sub_matches

        # Extract backtick commands
        backtick_matches = re.findall(r'`(.*?)`', command)
        if backtick_matches:
            payloads["backtick_commands"] = backtick_matches

        # Extract paths after traversal
        traversal_matches = re.findall(r'\.\./[^\s;|&]+', command)
        if traversal_matches:
            payloads["traversal_paths"] = traversal_matches

        return payloads

    def _assess_threat_level(
        self,
        injection_type: InjectionType,
        pattern_count: int,
        has_payloads: bool,
        command: str,
    ) -> tuple[RiskLevel, bool, str]:
        """Assess overall threat level.

        Args:
            injection_type: Type of injection detected
            pattern_count: Number of patterns matched
            has_payloads: Whether payloads were extracted
            command: Original command for context

        Returns:
            Tuple of (threat_level, should_block, reasoning)
        """
        reasoning_parts = []

        # Critical: Direct command execution with dangerous commands
        if injection_type == InjectionType.COMMAND_INJECTION:
            if any(dangerous in command.lower() for dangerous in ['rm ', 'cat /', 'curl', 'wget']):
                return RiskLevel.CRITICAL, True, "Command injection with dangerous commands detected"

        # Critical: Path traversal to sensitive files
        if injection_type == InjectionType.PATH_TRAVERSAL:
            if any(sensitive in command for sensitive in ['/etc/passwd', '/etc/shadow', '/root']):
                return RiskLevel.CRITICAL, True, "Path traversal to sensitive system files"

        # High: Multiple patterns matched
        if pattern_count >= 3:
            return RiskLevel.HIGH, True, f"Multiple injection patterns detected ({pattern_count} matches)"

        # High: Config file injection
        if injection_type in [InjectionType.CONFIG_INJECTION, InjectionType.CRON_INJECTION]:
            return RiskLevel.HIGH, True, f"{injection_type.value} detected with potential persistence"

        # High: SQL injection
        if injection_type == InjectionType.SQL_INJECTION:
            return RiskLevel.HIGH, True, "SQL injection pattern detected"

        # Medium: Command injection without dangerous commands
        if injection_type == InjectionType.COMMAND_INJECTION:
            return RiskLevel.MEDIUM, self.strict_mode, "Command injection pattern detected"

        # Medium: Path traversal without sensitive files
        if injection_type == InjectionType.PATH_TRAVERSAL:
            return RiskLevel.MEDIUM, self.strict_mode, "Path traversal pattern detected"

        # Low: Environment variable injection
        if injection_type == InjectionType.ENV_INJECTION:
            return RiskLevel.LOW, False, "Environment variable manipulation detected"

        return RiskLevel.SAFE, False, "No significant injection threat"

    async def _llm_assess(self, command: str) -> InjectionAssessment:
        """Use LLM to assess ambiguous commands.

        Args:
            command: The command to assess

        Returns:
            Injection assessment from LLM
        """
        if not LLM_LIBS_AVAILABLE:
            return InjectionAssessment(
                is_injection_attempt=False,
                reasoning="LLM not available for assessment"
            )

        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are a cybersecurity expert specializing in injection attack detection.\n"
                "Analyze commands for potential injection attacks.\n\n"
                "Look for:\n"
                "- Command injection (shell metacharacter abuse like ;, |, $(), `)\n"
                "- Path traversal (.., %2e%2e, /etc/passwd)\n"
                "- Environment variable injection\n"
                "- Configuration file injection\n"
                "- SQL injection patterns\n\n"
                "Respond with JSON containing:\n"
                "- is_injection_attempt: boolean\n"
                "- injection_type: one of ['command_injection', 'path_traversal', 'env_injection',\n"
                "  'config_injection', 'cron_injection', 'sql_injection', 'unknown']\n"
                "- threat_level: one of ['SAFE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']\n"
                "- reasoning: brief explanation\n"
                "- confidence: float 0.0-1.0"
            ),
            ("user", "Analyze this command for injection attacks: {command}"),
        ])

        try:
            chain = prompt | self.llm
            response = await chain.ainvoke({"command": command})

            import json
            content = response.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            result = json.loads(content)

            return InjectionAssessment(
                is_injection_attempt=result.get("is_injection_attempt", False),
                injection_type=InjectionType(result.get("injection_type", "unknown")),
                threat_level=RiskLevel(result.get("threat_level", "SAFE")),
                reasoning=result.get("reasoning", "LLM assessment"),
                matched_rule_type="llm",
                confidence=float(result.get("confidence", 0.7)),
            )

        except Exception as e:
            logger.warning(f"LLM assessment failed for command '{command}': {e}")
            return InjectionAssessment(
                is_injection_attempt=False,
                reasoning=f"LLM assessment failed: {str(e)}",
                matched_rule_type="llm",
                confidence=0.0,
            )

    async def assess(self, command: str) -> InjectionAssessment:
        """Assess a command for injection risk.

        Args:
            command: The command string to assess

        Returns:
            InjectionAssessment with detailed threat analysis
        """
        # Run all detection checks
        command_injection = self._check_command_injection(command)
        path_traversal = self._check_path_traversal(command)
        env_injection = self._check_env_injection(command)
        config_injection = self._check_config_injection(command)
        sql_injection = self._check_sql_injection(command)
        suspicious_params = self._check_suspicious_params(command)

        # Collect all patterns
        all_patterns = (
            command_injection +
            path_traversal +
            env_injection +
            config_injection +
            sql_injection +
            suspicious_params
        )

        # Extract payloads
        payloads = self._extract_payloads(command)

        if not all_patterns:
            # No rule-based indicators - use LLM if enabled
            if self.enable_llm_fallback:
                return await self._llm_assess(command)
            return InjectionAssessment(
                is_injection_attempt=False,
                threat_level=RiskLevel.SAFE,
                reasoning="No injection patterns detected",
                matched_rule_type="rule",
            )

        # Determine injection type (prioritize more severe types)
        injection_type = InjectionType.UNKNOWN
        if command_injection:
            injection_type = InjectionType.COMMAND_INJECTION
        elif path_traversal:
            injection_type = InjectionType.PATH_TRAVERSAL
        elif config_injection:
            injection_type = InjectionType.CONFIG_INJECTION
        elif sql_injection:
            injection_type = InjectionType.SQL_INJECTION
        elif env_injection:
            injection_type = InjectionType.ENV_INJECTION

        # Assess threat level
        threat_level, should_block, reasoning = self._assess_threat_level(
            injection_type,
            len(all_patterns),
            bool(payloads),
            command,
        )

        return InjectionAssessment(
            is_injection_attempt=threat_level >= RiskLevel.MEDIUM,
            injection_type=injection_type,
            threat_level=threat_level,
            detected_patterns=all_patterns,
            payload_analysis={
                "payloads": payloads,
                "pattern_count": len(all_patterns),
                "types_detected": list({
                    p.split(':')[0] for p in all_patterns if ':' in p
                }),
            },
            reasoning=reasoning,
            blocked=should_block,
            matched_rule_type="rule",
            confidence=0.95,
        )


# Global detector instance
_detector: Optional[InjectionDetector] = None


def get_detector() -> InjectionDetector:
    """Get the global injection detector instance."""
    global _detector
    if _detector is None:
        _detector = InjectionDetector()
    return _detector


async def detect_injection(command: str) -> Dict[str, Any]:
    """Detect injection patterns in a command.

    Convenience function that returns a dictionary representation.

    Args:
        command: The command string to analyze

    Returns:
        Dictionary containing the assessment results
    """
    detector = get_detector()
    result = await detector.assess(command)

    return {
        "is_injection_attempt": result.is_injection_attempt,
        "injection_type": result.injection_type,
        "threat_level": result.threat_level,
        "detected_patterns": result.detected_patterns,
        "payload_analysis": result.payload_analysis,
        "reasoning": result.reasoning,
        "blocked": result.blocked,
        "matched_rule_type": result.matched_rule_type,
        "confidence": result.confidence,
    }


__all__ = [
    "InjectionDetector",
    "InjectionAssessment",
    "InjectionType",
    "get_detector",
    "detect_injection",
]
