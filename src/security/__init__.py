"""Safety and security module for the OS Agent.

This module provides risk classification, policy enforcement, and safety
controls for command execution.

Enhanced with AI Hackathon 2026 Section 2.2 requirements:
- Data theft detection
- Code injection detection
- Enhanced audit logging
"""

from src.security.classifier import (
    RiskClassifier,
    RiskClassificationResult,
    classify_command_by_rules,
    classify_command_risk,
    get_classifier,
)

from src.security.policies import (
    Policy,
    PolicyEngine,
    check_policy,
    get_policy_engine,
    get_policies,
    is_protected_path,
    load_policies,
)

# Advanced security modules (2.2 requirements)
from src.security.data_theft_detector import (
    DataTheftDetector,
    DataTheftAssessment,
    TheftVector,
    get_detector as get_theft_detector,
    detect_data_theft,
)

from src.security.injection_detector import (
    InjectionDetector,
    InjectionAssessment,
    InjectionType,
    get_detector as get_injection_detector,
    detect_injection,
)


__all__ = [
    # Classifier exports
    "RiskClassifier",
    "RiskClassificationResult",
    "classify_command_by_rules",
    "classify_command_risk",
    "get_classifier",
    # Policy exports
    "Policy",
    "PolicyEngine",
    "check_policy",
    "get_policy_engine",
    "get_policies",
    "load_policies",
    "is_protected_path",
    # Data theft detection (2.2)
    "DataTheftDetector",
    "DataTheftAssessment",
    "TheftVector",
    "get_theft_detector",
    "detect_data_theft",
    # Injection detection (2.2)
    "InjectionDetector",
    "InjectionAssessment",
    "InjectionType",
    "get_injection_detector",
    "detect_injection",
]
