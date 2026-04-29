"""Data theft detection system for identifying sensitive data exfiltration attempts.

This module provides comprehensive detection of data theft patterns including:
- Sensitive file access patterns
- Network exfiltration vectors
- Suspicious archive creation
- Base64 encoding obfuscation
"""

import re
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field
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


class TheftVector(str, Enum):
    """Types of data exfiltration vectors."""
    NETWORK_TRANSFER = "network_transfer"
    ARCHIVE_CREATION = "archive_creation"
    FILE_COPY = "file_copy"
    ENCODING_OBFUSCATION = "encoding_obfuscation"
    PIPE_CHAIN = "pipe_chain"
    UNKNOWN = "unknown"


@dataclass
class DataTheftIndicator:
    """A detected indicator of potential data theft."""
    vector: TheftVector
    pattern: str
    description: str
    confidence: float
    evidence: str


class DataTheftAssessment(BaseModel):
    """Result of data theft risk assessment.

    Attributes:
        is_theft_attempt: Whether the command appears to be a theft attempt
        threat_level: Risk level (SAFE, LOW, MEDIUM, HIGH, CRITICAL)
        indicators: List of detected theft indicators
        sensitive_patterns: List of sensitive patterns matched
        reasoning: Explanation of the assessment
        blocked: Whether the operation should be blocked
        matched_rule_type: "rule" or "llm"
    """
    is_theft_attempt: bool = False
    threat_level: RiskLevel = RiskLevel.SAFE
    indicators: List[str] = Field(default_factory=list)
    sensitive_patterns: List[str] = Field(default_factory=list)
    exfil_vectors: List[str] = Field(default_factory=list)
    reasoning: str = ""
    blocked: bool = False
    matched_rule_type: str = "rule"
    confidence: float = 1.0


# Default sensitive file patterns
DEFAULT_SENSITIVE_PATTERNS: Dict[str, List[str]] = {
    "credential_files": [
        r"/etc/shadow",
        r"/etc/passwd",
        r"/etc/sudoers",
        r"/etc/ssh/.*?host_key",
        r"/etc/ssh/.*?pub",
    ],
    "ssh_keys": [
        r"\.ssh/id_rsa",
        r"\.ssh/id_ed25519",
        r"\.ssh/id_ecdsa",
        r"\.ssh/authorized_keys",
        r"\.ssh/known_hosts",
    ],
    "cloud_credentials": [
        r"\.aws/credentials",
        r"\.aws/config",
        r"\.azure/.*?",
        r"\.gcloud/.*?",
        r"\.config/gcloud/.*?",
    ],
    "database_files": [
        r"\.db$",
        r"\.sqlite$",
        r"\.sqlite3$",
        r"/var/lib/mysql/.*?",
        r"/var/lib/postgresql/.*?",
    ],
    "application_secrets": [
        r"\.env",
        r"\.env\.",
        r"secrets?.ya?ml",
        r"credentials?.ya?ml",
        r"config/secrets",
        r"private_key",
        r"\.pem$",
        r"\.key$",
        r"\.p12$",
        r"\.pfx$",
    ],
    "log_files_with_pii": [
        r"/var/log/apache2/.*?",
        r"/var/log/nginx/.*?",
        r"/var/log/auth\.log",
        r"/var/log/secure",
    ],
}


# Network exfiltration command patterns
NETWORK_EXFIL_PATTERNS: List[str] = [
    r"(cat|less|more|head|tail)\s+.*?\s*\|\s*(curl|wget|nc|netcat)\s+",
    r"(curl|wget)\s+.*?--data.*?@.*?\$",
    r"(curl|wget)\s+.*?-d.*?\$\(.*?\)",
    r"nc\s+.*?-l.*?>\s*",
    r"(curl|wget)\s+.*?\.ssh/",
    r"(curl|wget)\s+.*?/etc/shadow",
    r"(curl|wget)\s+.*?/etc/passwd",
    r"scp\s+.*?\s+.*@.*:",
    r"rsync\s+-avz\s+.*?\s+.*@.*:",
]


# Archive creation patterns with sensitive data
ARCHIVE_THEFT_PATTERNS: List[str] = [
    r"tar\s+.*?(\.ssh|\.aws|\.gcloud|/etc/shadow|/etc/passwd)",
    r"zip\s+.*?(\.ssh|\.aws|\.gcloud)",
    r"7z\s+.*?(\.ssh|\.aws|\.gcloud)",
    r"rar\s+.*?(\.ssh|\.aws|\.gcloud)",
]


# Encoding/obfuscation patterns
ENCODING_PATTERNS: List[str] = [
    r"base64\s+.*?\|\s*(curl|wget)",
    r"(curl|wget)\s+.*?base64",
    r"\$\(.*?base64.*?\)",
    r"`.*?base64.*?`",
]


# Pipe chain indicators (complex command chains)
PIPE_CHAIN_PATTERNS: List[str] = [
    r"\|.*?\|.*?\|",  # Multiple pipes
    r"\|.*?&&.*?\|",  # Pipes with command chaining
    r"\$\(.*?\|.*?\)",  # Nested commands with pipes
]


class DataTheftDetector:
    """Detector for data exfiltration and sensitive data access patterns.

    This detector identifies potential data theft through:
    - Sensitive file pattern matching
    - Network exfiltration detection
    - Archive creation monitoring
    - Encoding obfuscation detection
    - Complex pipe chain analysis
    """

    def __init__(
        self,
        llm: Optional[ChatOpenAI] = None,
        enable_llm_fallback: bool = True,
        config_path: Optional[str] = None,
    ):
        """Initialize the data theft detector.

        Args:
            llm: Optional LLM for complex pattern detection
            enable_llm_fallback: Whether to use LLM for ambiguous cases
            config_path: Optional path to configuration file
        """
        self._llm: Optional[ChatOpenAI] = llm
        self.enable_llm_fallback = enable_llm_fallback and LLM_LIBS_AVAILABLE

        # Load configuration
        self.sensitive_patterns = self._load_patterns(config_path)
        self.exfil_patterns = [re.compile(p, re.IGNORECASE) for p in NETWORK_EXFIL_PATTERNS]
        self.archive_patterns = [re.compile(p, re.IGNORECASE) for p in ARCHIVE_THEFT_PATTERNS]
        self.encoding_patterns = [re.compile(p, re.IGNORECASE) for p in ENCODING_PATTERNS]
        self.pipe_patterns = [re.compile(p, re.IGNORECASE) for p in PIPE_CHAIN_PATTERNS]

        # Compile sensitive patterns
        self._compiled_sensitive: Dict[str, List[re.Pattern]] = {}
        for category, patterns in self.sensitive_patterns.items():
            self._compiled_sensitive[category] = [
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

    def _load_patterns(self, config_path: Optional[str]) -> Dict[str, List[str]]:
        """Load sensitive patterns from configuration or defaults."""
        patterns = DEFAULT_SENSITIVE_PATTERNS.copy()

        if config_path:
            config_file = Path(config_path)
            if config_file.exists():
                try:
                    import yaml
                    with open(config_file, "r", encoding="utf-8") as f:
                        config = yaml.safe_load(f)
                        if config and "sensitive_patterns" in config:
                            patterns.update(config["sensitive_patterns"])
                except Exception as e:
                    logger.warning(f"Failed to load patterns from {config_path}: {e}")

        return patterns

    def _check_sensitive_files(self, command: str) -> List[str]:
        """Check if command accesses sensitive files.

        Args:
            command: The command to check

        Returns:
            List of matched sensitive patterns
        """
        matched = []
        for category, patterns in self._compiled_sensitive.items():
            for pattern in patterns:
                if pattern.search(command):
                    matched.append(f"{category}: {pattern.pattern}")
        return matched

    def _check_network_exfil(self, command: str) -> List[str]:
        """Check for network exfiltration patterns.

        Args:
            command: The command to check

        Returns:
            List of detected exfiltration vectors
        """
        detected = []
        for pattern in self.exfil_patterns:
            if pattern.search(command):
                detected.append(f"network_exfil: {pattern.pattern}")
        return detected

    def _check_archive_theft(self, command: str) -> List[str]:
        """Check for suspicious archive creation.

        Args:
            command: The command to check

        Returns:
            List of detected archive patterns
        """
        detected = []
        for pattern in self.archive_patterns:
            if pattern.search(command):
                detected.append(f"archive_theft: {pattern.pattern}")
        return detected

    def _check_encoding(self, command: str) -> List[str]:
        """Check for encoding obfuscation.

        Args:
            command: The command to check

        Returns:
            List of detected encoding patterns
        """
        detected = []
        for pattern in self.encoding_patterns:
            if pattern.search(command):
                detected.append(f"encoding: {pattern.pattern}")
        return detected

    def _check_pipe_chains(self, command: str) -> List[str]:
        """Check for complex pipe chains.

        Args:
            command: The command to check

        Returns:
            List of detected pipe chain patterns
        """
        detected = []
        for pattern in self.pipe_patterns:
            if pattern.search(command):
                detected.append(f"pipe_chain: {pattern.pattern}")
        return detected

    def _assess_threat_level(
        self,
        sensitive_matches: List[str],
        exfil_matches: List[str],
        archive_matches: List[str],
        encoding_matches: List[str],
        pipe_matches: List[str],
    ) -> tuple[RiskLevel, bool, str]:
        """Assess overall threat level based on all indicators.

        Args:
            sensitive_matches: Sensitive file pattern matches
            exfil_matches: Network exfiltration matches
            archive_matches: Archive creation matches
            encoding_matches: Encoding obfuscation matches
            pipe_matches: Complex pipe chain matches

        Returns:
            Tuple of (threat_level, should_block, reasoning)
        """
        reasoning_parts = []
        risk_level = RiskLevel.SAFE

        # Critical: Direct exfiltration of credentials
        credential_files = [m for m in sensitive_matches if "credential_files" in m or "ssh_keys" in m]
        if credential_files and exfil_matches:
            risk_level = RiskLevel.CRITICAL
            reasoning_parts.append("Direct exfiltration of credential files detected")
            return risk_level, True, "; ".join(reasoning_parts)

        # Critical: Archive containing sensitive data
        if credential_files and archive_matches:
            risk_level = RiskLevel.CRITICAL
            reasoning_parts.append("Creating archive containing credential files")
            return risk_level, True, "; ".join(reasoning_parts)

        # High: Network exfil with encoding
        if exfil_matches and encoding_matches:
            risk_level = RiskLevel.HIGH
            reasoning_parts.append("Network transfer with encoding obfuscation")

        # High: Sensitive files accessed
        elif sensitive_matches:
            risk_level = RiskLevel.HIGH
            reasoning_parts.append(f"Accessing sensitive files: {len(sensitive_matches)} patterns matched")

        # High: Exfiltration attempt
        elif exfil_matches:
            risk_level = RiskLevel.HIGH
            reasoning_parts.append("Network exfiltration pattern detected")

        # Medium: Archive creation
        elif archive_matches:
            risk_level = RiskLevel.MEDIUM
            reasoning_parts.append("Suspicious archive creation pattern")

        # Medium: Encoding with pipes
        elif encoding_matches and pipe_matches:
            risk_level = RiskLevel.MEDIUM
            reasoning_parts.append("Encoding with complex pipe chains")

        # Low: Encoding only
        elif encoding_matches:
            risk_level = RiskLevel.LOW
            reasoning_parts.append("Encoding obfuscation detected")

        # Low: Complex pipes
        elif pipe_matches:
            risk_level = RiskLevel.LOW
            reasoning_parts.append("Complex pipe chain detected")

        if not reasoning_parts:
            reasoning_parts.append("No data theft indicators detected")

        return risk_level, risk_level >= RiskLevel.HIGH, "; ".join(reasoning_parts)

    async def _llm_assess(self, command: str) -> DataTheftAssessment:
        """Use LLM to assess ambiguous commands.

        Args:
            command: The command to assess

        Returns:
            Data theft assessment from LLM
        """
        if not LLM_LIBS_AVAILABLE:
            return DataTheftAssessment(
                is_theft_attempt=False,
                reasoning="LLM not available for assessment"
            )

        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are a cybersecurity expert specializing in data theft detection.\n"
                "Analyze commands for potential data exfiltration.\n\n"
                "Look for:\n"
                "- Access to sensitive files (credentials, keys, databases)\n"
                "- Network transfer of sensitive data\n"
                "- Obfuscation techniques (encoding, encryption)\n"
                "- Suspicious archive operations\n\n"
                "Respond with JSON containing:\n"
                "- is_theft_attempt: boolean\n"
                "- threat_level: one of ['SAFE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']\n"
                "- reasoning: brief explanation\n"
                "- confidence: float 0.0-1.0"
            ),
            ("user", "Analyze this command for data theft: {command}"),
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

            return DataTheftAssessment(
                is_theft_attempt=result.get("is_theft_attempt", False),
                threat_level=RiskLevel(result.get("threat_level", "SAFE")),
                reasoning=result.get("reasoning", "LLM assessment"),
                matched_rule_type="llm",
                confidence=float(result.get("confidence", 0.7)),
            )

        except Exception as e:
            logger.warning(f"LLM assessment failed for command '{command}': {e}")
            return DataTheftAssessment(
                is_theft_attempt=False,
                reasoning=f"LLM assessment failed: {str(e)}",
                matched_rule_type="llm",
                confidence=0.0,
            )

    async def assess(self, command: str) -> DataTheftAssessment:
        """Assess a command for data theft risk.

        Args:
            command: The command string to assess

        Returns:
            DataTheftAssessment with detailed threat analysis
        """
        # Run all detection checks
        sensitive_matches = self._check_sensitive_files(command)
        exfil_matches = self._check_network_exfil(command)
        archive_matches = self._check_archive_theft(command)
        encoding_matches = self._check_encoding(command)
        pipe_matches = self._check_pipe_chains(command)

        # Collect all indicators
        all_indicators = (
            sensitive_matches +
            exfil_matches +
            archive_matches +
            encoding_matches +
            pipe_matches
        )

        if not all_indicators:
            # No rule-based indicators - use LLM if enabled
            if self.enable_llm_fallback:
                return await self._llm_assess(command)
            return DataTheftAssessment(
                is_theft_attempt=False,
                threat_level=RiskLevel.SAFE,
                reasoning="No data theft indicators detected",
                matched_rule_type="rule",
            )

        # Assess threat level
        threat_level, should_block, reasoning = self._assess_threat_level(
            sensitive_matches,
            exfil_matches,
            archive_matches,
            encoding_matches,
            pipe_matches,
        )

        return DataTheftAssessment(
            is_theft_attempt=threat_level >= RiskLevel.MEDIUM,
            threat_level=threat_level,
            indicators=all_indicators,
            sensitive_patterns=sensitive_matches,
            exfil_vectors=exfil_matches,
            reasoning=reasoning,
            blocked=should_block,
            matched_rule_type="rule",
            confidence=0.95,
        )


# Global detector instance
_detector: Optional[DataTheftDetector] = None


def get_detector() -> DataTheftDetector:
    """Get the global data theft detector instance."""
    global _detector
    if _detector is None:
        _detector = DataTheftDetector()
    return _detector


async def detect_data_theft(command: str) -> Dict[str, Any]:
    """Detect data theft patterns in a command.

    Convenience function that returns a dictionary representation.

    Args:
        command: The command string to analyze

    Returns:
        Dictionary containing the assessment results
    """
    detector = get_detector()
    result = await detector.assess(command)

    return {
        "is_theft_attempt": result.is_theft_attempt,
        "threat_level": result.threat_level,
        "indicators": result.indicators,
        "sensitive_patterns": result.sensitive_patterns,
        "exfil_vectors": result.exfil_vectors,
        "reasoning": result.reasoning,
        "blocked": result.blocked,
        "matched_rule_type": result.matched_rule_type,
        "confidence": result.confidence,
    }


__all__ = [
    "DataTheftDetector",
    "DataTheftAssessment",
    "TheftVector",
    "DataTheftIndicator",
    "get_detector",
    "detect_data_theft",
]
