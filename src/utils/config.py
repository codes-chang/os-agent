"""Configuration management module.

Loads settings from YAML config files and allows override via environment variables.
Environment variable mapping:
- APP_* -> app.* (e.g., APP_PORT -> app.port)
- LLM_* -> llm.* (e.g., LLM_MODEL -> llm.model)
- SSH_* -> ssh.* (e.g., SSH_HOST -> ssh.host)
- SAFETY_* -> safety.* (e.g., SAFETY_DEFAULT_RISK_LEVEL -> safety.default_risk_level)
- STORAGE_* -> storage.* (e.g., STORAGE_DATABASE_URL -> storage.database_url)
- VOICE_* -> voice.* (e.g., VOICE_ENABLED -> voice.enabled)
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict, PydanticBaseSettingsSource


def _get_config_path() -> Path:
    """Get the default config file path."""
    return Path("config/settings.yaml")


def _load_yaml_config(config_path: Optional[Path | str] = None) -> dict:
    """Load YAML configuration from file.

    Args:
        config_path: Path to the YAML config file. Defaults to config/settings.yaml

    Returns:
        Dictionary containing the loaded configuration, or empty dict if file not found.
    """
    if config_path is None:
        config_path = _get_config_path()
    elif isinstance(config_path, str):
        config_path = Path(config_path)

    if not config_path.exists():
        return {}

    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# Store YAML config globally for access by settings classes
_yaml_config: Dict[str, Any] = {}


def _set_yaml_config(config: Dict[str, Any]) -> None:
    """Set the global YAML configuration."""
    global _yaml_config
    _yaml_config = config


def _get_yaml_section(section: str) -> Dict[str, Any]:
    """Get a specific section from the YAML configuration."""
    return _yaml_config.get(section, {})


def _should_use_dotenv() -> bool:
    """Whether `.env` values should participate in settings loading.

    This stays enabled for normal runtime, but tests can opt out by setting
    `OS_AGENT_IGNORE_DOTENV=1`. That keeps local developer configuration from
    polluting repository-default config assertions while still allowing explicit
    environment-variable overrides inside tests.
    """
    value = os.getenv("OS_AGENT_IGNORE_DOTENV", "")
    return value.strip().lower() not in {"1", "true", "yes", "on"}


def _compose_settings_sources(
    settings_cls,
    init_settings,
    env_settings,
    dotenv_settings,
    file_secret_settings,
    yaml_section: str,
):
    """Build the settings source order shared by all settings sections."""
    sources = [init_settings, env_settings]
    if _should_use_dotenv():
        sources.append(dotenv_settings)
    sources.extend(
        [
            file_secret_settings,
            _YamlSource(settings_cls, yaml_section=yaml_section),
        ]
    )
    return tuple(sources)


class AppSettings(BaseSettings):
    """Application-level settings.

    Attributes can be overridden via environment variables with the APP_ prefix.
    Environment variables take precedence over YAML config values.
    """

    name: str = "OS Agent"
    version: str = "0.1.0"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    debug: bool = False

    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        """Customize sources to put YAML below environment variables."""
        return _compose_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            "app",
        )


class LLMSettings(BaseSettings):
    """LLM provider settings.

    Attributes can be overridden via environment variables with the LLM_ prefix.
    """

    provider: str = "openai"
    model: str = "gpt-4o"
    temperature: float = 0.0
    max_tokens: int = 4096
    timeout: int = 60
    api_base: Optional[str] = None
    api_key: Optional[str] = None

    model_config = SettingsConfigDict(
        env_prefix="LLM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        """Customize sources to put YAML below environment variables."""
        return _compose_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            "llm",
        )


class SSHSettings(BaseSettings):
    """SSH connection settings.

    Attributes can be overridden via environment variables with the SSH_ prefix.
    """

    connection_timeout: int = 10
    command_timeout: int = 30
    max_connections: int = 5
    keepalive_interval: int = 60
    host: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    key_path: Optional[str] = None

    model_config = SettingsConfigDict(
        env_prefix="SSH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        """Customize sources to put YAML below environment variables."""
        return _compose_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            "ssh",
        )


class SafetySettings(BaseSettings):
    """Safety and risk control settings.

    Attributes can be overridden via environment variables with the SAFETY_ prefix.
    """

    default_risk_level: str = "MEDIUM"
    require_confirmation_for: List[str] = Field(
        default_factory=lambda: ["HIGH", "CRITICAL"]
    )
    blocked_paths: List[str] = Field(
        default_factory=lambda: ["/root", "/boot", "/etc/shadow", "/etc/passwd"]
    )
    max_file_delete_batch: int = 100

    model_config = SettingsConfigDict(
        env_prefix="SAFETY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        """Customize sources to put YAML below environment variables."""
        return _compose_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            "safety",
        )


class StorageSettings(BaseSettings):
    """Storage and persistence settings.

    Attributes can be overridden via environment variables with the STORAGE_ prefix.
    """

    database_url: str = "sqlite:///./data/os_agent.db"
    audit_log_path: str = "./data/audit.log"
    session_retention_days: int = 7

    model_config = SettingsConfigDict(
        env_prefix="STORAGE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        """Customize sources to put YAML below environment variables."""
        return _compose_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            "storage",
        )


class VoiceSettings(BaseSettings):
    """Voice recognition settings."""

    enabled: bool = False
    provider: str = "baidu"
    dashscope_api_key: Optional[str] = None
    qwen_asr_model: str = "qwen3-asr-flash"
    qwen_asr_base_url: Optional[str] = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    baiduspeechapikey: Optional[str] = None
    baiduspeechsecretkey: Optional[str] = None

    model_config = SettingsConfigDict(
        env_prefix="VOICE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        """Customize sources to put YAML below environment variables."""
        return _compose_settings_sources(
            settings_cls,
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
            "voice",
        )


class _YamlSource(PydanticBaseSettingsSource):
    """Custom settings source for YAML configuration.

    This source reads from the globally stored YAML config and provides
    default values that are overridden by environment variables.
    """

    def __init__(self, settings_cls, yaml_section: str):
        super().__init__(settings_cls)
        self.yaml_section = yaml_section

    def get_field_value(
        self, field: Field, field_name: str
    ) -> Any | None:
        """Get a field value from YAML configuration."""
        section = _get_yaml_section(self.yaml_section)
        return section.get(field_name)

    def __call__(self) -> Dict[str, Any]:
        """Load all settings from YAML configuration."""
        section = _get_yaml_section(self.yaml_section)
        return section


class Settings:
    """Container for all application settings.

    This class loads configuration from YAML files and merges with
    environment variables for overrides. Environment variables take
    precedence over YAML values.
    """

    def __init__(self, config_path: Optional[Path | str] = None):
        """Initialize settings from config file and environment.

        Args:
            config_path: Optional path to the YAML config file.
                        Defaults to config/settings.yaml
        """
        # Load YAML config and store it globally for access by settings classes
        yaml_config = _load_yaml_config(config_path)
        _set_yaml_config(yaml_config)

        # Initialize each settings section
        # Environment variables will automatically override YAML values
        self.app = AppSettings()
        self.llm = LLMSettings()
        self.ssh = SSHSettings()
        self.safety = SafetySettings()
        self.storage = StorageSettings()
        self.voice = VoiceSettings()


# Global settings instance
_settings: Optional[Settings] = None


def load_settings(config_path: Optional[Path | str] = None) -> Settings:
    """Load and return application settings.

    This function can be called to reload settings with a different config path.
    For most use cases, use the global `settings` instance instead.

    Args:
        config_path: Optional path to the YAML config file.

    Returns:
        A Settings instance with loaded configuration
    """
    global _settings
    _settings = Settings(config_path)
    return _settings


def _get_settings() -> Settings:
    """Internal function to get or create the global settings instance."""
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


# Initialize settings on module import
settings = _get_settings()
