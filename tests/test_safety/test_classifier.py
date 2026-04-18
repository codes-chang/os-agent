"""Tests for risk classification system."""

import pytest

from src.security.classifier import RiskClassifier, classify_command_risk
from src.graph.state import RiskLevel


@pytest.mark.asyncio
async def test_safe_command_classification():
    """Test that read-only commands are classified as SAFE."""
    result = await classify_command_risk("df -h")
    assert result["risk_level"] == RiskLevel.SAFE
    assert result["confirmation_required"] is False


@pytest.mark.asyncio
async def test_critical_command_classification():
    """Test that dangerous commands are classified as CRITICAL."""
    result = await classify_command_risk("rm -rf /etc")
    assert result["risk_level"] == RiskLevel.CRITICAL
    assert result["confirmation_required"] is True


@pytest.mark.asyncio
async def test_medium_risk_user_deletion():
    """Test that user deletion is classified as MEDIUM."""
    result = await classify_command_risk("userdel testuser")
    assert result["risk_level"] == RiskLevel.MEDIUM
    assert result["confirmation_required"] is True


def test_protected_paths_check():
    """Test that protected paths are identified."""
    from src.security.policies import is_protected_path

    assert is_protected_path("/etc") is True
    assert is_protected_path("/home/user") is False
    assert is_protected_path("/boot") is True
