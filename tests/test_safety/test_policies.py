"""Tests for command execution policy enforcement."""

import importlib.util
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[2] / "src" / "security" / "policies.py"
MODULE_SPEC = importlib.util.spec_from_file_location("test_security_policies_module", MODULE_PATH)
policies_module = importlib.util.module_from_spec(MODULE_SPEC)
assert MODULE_SPEC.loader is not None
MODULE_SPEC.loader.exec_module(policies_module)

PolicyEngine = policies_module.PolicyEngine
check_policy = policies_module.check_policy
is_protected_path = policies_module.is_protected_path
load_policies = policies_module.load_policies


@pytest.fixture(autouse=True)
def reset_policy_caches():
    """Reset module-level policy caches so tests stay isolated."""
    policies_module._policies_cache = None
    policies_module._protected_paths_cache = None
    policies_module._policy_engine = None
    yield
    policies_module._policies_cache = None
    policies_module._protected_paths_cache = None
    policies_module._policy_engine = None


def test_load_policies_reads_custom_policy_file(tmp_path):
    """YAML policy definitions should be merged with the defaults."""
    policy_file = tmp_path / "policies.yaml"
    policy_file.write_text(
        """
policies:
  custom_rule:
    name: custom_rule
    description: Custom test rule
    enabled: true
    risk_level: LOW
    action: allow
    rules:
      - type: match
        value: echo
""".strip(),
        encoding="utf-8",
    )

    policies = load_policies(str(policy_file))

    assert "protected_paths" in policies
    assert "custom_rule" in policies
    assert policies["custom_rule"].description == "Custom test rule"
    assert policies["custom_rule"].risk_level == "LOW"
    assert policies["custom_rule"].rules[0]["value"] == "echo"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/etc", True),
        ("/etc/", True),
        ("/etc/nginx/nginx.conf", True),
        ("/home/demo", False),
        ("/etc2", False),
    ],
)
def test_is_protected_path_matches_direct_and_nested_paths(path, expected):
    """Protected path checks should honor path boundaries."""
    assert is_protected_path(path) is expected


def test_check_command_allowed_blocks_dangerous_command_patterns():
    """Known destructive shell patterns should be blocked immediately."""
    engine = PolicyEngine()

    allowed, reason = engine.check_command_allowed("rm -rf /")

    assert allowed is False
    assert "dangerous pattern" in reason


def test_check_command_allowed_blocks_protected_paths():
    """Commands referencing protected paths should be rejected."""
    engine = PolicyEngine()

    allowed, reason = engine.check_command_allowed("cat /etc/passwd")

    assert allowed is False
    assert "Operation on protected path:" in reason
    assert reason.endswith(("/etc", "/etc/passwd"))


def test_check_delete_batch_size_enforces_limits():
    """Batch operations above the configured limit should be denied."""
    engine = PolicyEngine()

    allowed, reason = engine.check_delete_batch_size("file_delete", 101)

    assert allowed is False
    assert "exceeds limit" in reason


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("systemctl restart nginx", True),
        ("useradd deploy", True),
        ("ls -la /tmp", False),
    ],
)
def test_should_require_sudo_detects_privileged_commands(command, expected):
    """Policy engine should identify command families that normally need sudo."""
    engine = PolicyEngine()

    assert engine.should_require_sudo(command) is expected


@pytest.mark.parametrize(
    ("username", "expected_valid", "expected_message"),
    [
        ("deploy_user", True, None),
        ("root", False, "Cannot modify system user: root"),
        ("BadUser", False, "Invalid username format: BadUser"),
        ("a" * 33, False, f"Username too long (max 32 characters): {'a' * 33}"),
    ],
)
def test_validate_username_handles_valid_and_invalid_inputs(
    username, expected_valid, expected_message
):
    """Username validation should reject protected, malformed, and overlong names."""
    engine = PolicyEngine()

    valid, reason = engine.validate_username(username)

    assert valid is expected_valid
    assert reason == expected_message


def test_check_file_operation_blocks_delete_on_protected_path():
    """Delete operations on protected paths should be denied."""
    engine = PolicyEngine()

    allowed, reason = engine.check_file_operation("delete", "/etc/hosts", risk_level="HIGH")

    assert allowed is False
    assert "protected path" in reason


def test_check_policy_uses_global_engine_for_quick_validation():
    """The convenience helper should delegate to the shared policy engine."""
    allowed, reason = check_policy("echo hello", risk_level="SAFE")

    assert allowed is True
    assert reason is None
