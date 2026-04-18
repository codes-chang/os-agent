"""Safety and security module for the OS Agent.

This module provides risk classification, policy enforcement, and safety
controls for command execution.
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
]
