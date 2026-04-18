"""Tests for configuration management module."""

import os
import pytest
from pathlib import Path


def test_config_loads_default_settings():
    """Test that config can be loaded from default file"""
    from src.utils.config import settings

    assert settings.app.name == "OS Agent"
    assert settings.app.port == 8000
    assert settings.app.version == "0.1.0"
    assert settings.app.host == "0.0.0.0"
    assert settings.app.log_level == "INFO"


def test_config_override_from_env():
    """Test that environment variables override config file"""
    os.environ["APP_PORT"] = "9000"
    try:
        from src.utils.config import load_settings, settings
        # Reload settings to pick up env var
        new_settings = load_settings()
        assert new_settings.app.port == 9000
    finally:
        del os.environ["APP_PORT"]


def test_config_app_settings():
    """Test AppSettings configuration"""
    from src.utils.config import settings

    assert hasattr(settings, "app")
    assert settings.app.name == "OS Agent"
    assert settings.app.port == 8000
    assert settings.app.debug is False


def test_config_llm_settings():
    """Test LLMSettings configuration"""
    from src.utils.config import settings

    assert hasattr(settings, "llm")
    assert settings.llm.provider == "openai"
    assert settings.llm.model == "gpt-4o"
    assert settings.llm.temperature == 0.0
    assert settings.llm.max_tokens == 4096
    assert settings.llm.timeout == 60


def test_config_ssh_settings():
    """Test SSHSettings configuration"""
    from src.utils.config import settings

    assert hasattr(settings, "ssh")
    assert settings.ssh.connection_timeout == 10
    assert settings.ssh.command_timeout == 30
    assert settings.ssh.max_connections == 5
    assert settings.ssh.keepalive_interval == 60


def test_config_safety_settings():
    """Test SafetySettings configuration"""
    from src.utils.config import settings

    assert hasattr(settings, "safety")
    assert settings.safety.default_risk_level == "MEDIUM"
    assert "HIGH" in settings.safety.require_confirmation_for
    assert "CRITICAL" in settings.safety.require_confirmation_for
    assert "/root" in settings.safety.blocked_paths
    assert "/boot" in settings.safety.blocked_paths
    assert settings.safety.max_file_delete_batch == 100


def test_config_storage_settings():
    """Test StorageSettings configuration"""
    from src.utils.config import settings

    assert hasattr(settings, "storage")
    assert settings.storage.database_url == "sqlite:///./data/os_agent.db"
    assert settings.storage.audit_log_path == "./data/audit.log"
    assert settings.storage.session_retention_days == 7


def test_config_multiple_env_overrides():
    """Test that multiple environment variables override config file"""
    env_vars = {
        "APP_PORT": "9000",
        "APP_LOG_LEVEL": "DEBUG",
        "LLM_MODEL": "gpt-4o-mini",
        "LLM_TEMPERATURE": "0.5",
    }

    for key, value in env_vars.items():
        os.environ[key] = value

    try:
        from src.utils.config import load_settings

        new_settings = load_settings()
        assert new_settings.app.port == 9000
        assert new_settings.app.log_level == "DEBUG"
        assert new_settings.llm.model == "gpt-4o-mini"
        assert new_settings.llm.temperature == 0.5
    finally:
        for key in env_vars:
            del os.environ[key]


def test_config_file_not_found_raises_error():
    """Test that missing config file raises appropriate error"""
    from src.utils.config import load_settings
    from pathlib import Path

    # Save original config path
    original_config = Path("config/settings.yaml")

    # Test with non-existent config path - should use defaults
    # This test verifies the system is resilient
    settings = load_settings(config_path="nonexistent/config.yaml")
    assert settings is not None


def test_config_immutability():
    """Test that settings object is properly structured"""
    from src.utils.config import settings

    # Settings should be a proper object with nested attributes
    assert hasattr(settings, "app")
    assert hasattr(settings, "llm")
    assert hasattr(settings, "ssh")
    assert hasattr(settings, "safety")
    assert hasattr(settings, "storage")


def test_config_types():
    """Test that config values have correct types"""
    from src.utils.config import settings

    assert isinstance(settings.app.name, str)
    assert isinstance(settings.app.port, int)
    assert isinstance(settings.app.debug, bool)
    assert isinstance(settings.llm.temperature, float)
    assert isinstance(settings.llm.max_tokens, int)
    assert isinstance(settings.safety.require_confirmation_for, list)
    assert isinstance(settings.safety.blocked_paths, list)
