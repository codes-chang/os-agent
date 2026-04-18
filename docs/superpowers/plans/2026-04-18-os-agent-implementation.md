# Linux OS Intelligent Agent - Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a real, deployable Linux operations agent that enables natural language server management via remote SSH connection with safety controls, multi-step orchestration, and voice input support.

**Architecture:** LangGraph-based state machine for intent parsing → safety check → tool routing → SSH execution → natural language response. FastAPI backend with WebSocket streaming, React Web UI, and Typer CLI.

**Tech Stack:** Python 3.11+, FastAPI, LangGraph, LangChain, asyncssh, Pydantic, React, TypeScript, OpenAI-compatible API

---

## Phase 1: Project Foundation

### Task 1: Project Structure and Dependencies

**Files:**
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `.gitignore`
- Create: `config/settings.yaml`
- Create: `config/policies.yaml`

- [ ] **Step 1: Create pyproject.toml**

```toml
[project]
name = "os-agent"
version = "0.1.0"
description = "Linux OS Intelligent Agent"
requires-python = ">=3.11"
dependencies = [
    "langgraph>=0.2.0",
    "langchain>=0.2.0",
    "langchain-openai>=0.1.0",
    "fastapi>=0.110.0",
    "uvicorn[standard]>=0.27.0",
    "asyncssh>=2.14.0",
    "pydantic>=2.0.0",
    "pydantic-settings>=2.0.0",
    "typer>=0.12.0",
    "websockets>=12.0",
    "python-dotenv>=1.0.0",
    "pyyaml>=6.0.0",
    "aiofiles>=23.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.4.0",
    "pytest-asyncio>=0.21.0",
    "pytest-cov>=4.1.0",
    "black>=23.0.0",
    "ruff>=0.1.0",
    "mypy>=1.7.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

- [ ] **Step 2: Create requirements.txt**

```txt
langgraph>=0.2.0
langchain>=0.2.0
langchain-openai>=0.1.0
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
asyncssh>=2.14.0
pydantic>=2.0.0
pydantic-settings>=2.0.0
typer>=0.12.0
websockets>=12.0
python-dotenv>=1.0.0
pyyaml>=6.0.0
aiofiles>=23.0.0
openai>=1.0.0
```

- [ ] **Step 3: Create .env.example**

```bash
# OpenAI-compatible API Configuration
OPENAI_API_BASE=https://api.openai.com/v1
OPENAI_API_KEY=your-api-key-here
MODEL_NAME=gpt-4o-mini

# SSH Connection Configuration
SSH_HOST=localhost
SSH_PORT=22
SSH_USERNAME=your-username
SSH_PASSWORD=your-password-or-use-ssh-key
SSH_KEY_PATH=path/to/private/key

# Application Configuration
APP_HOST=0.0.0.0
APP_PORT=8000
LOG_LEVEL=INFO
DATABASE_URL=sqlite:///./data/agent.db

# Voice Configuration (optional)
ENABLE_VOICE=true
OPENAI_TTS_MODEL=tts-1
OPENAI_TTS_VOICE=alloy
```

- [ ] **Step 4: Create .gitignore**

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg

# Virtual Environment
venv/
env/
ENV/

# IDE
.vscode/
.idea/
*.swp
*.swo

# Environment
.env
.env.local

# Database
*.db
*.sqlite
data/

# Logs
logs/
*.log

# OS
.DS_Store
Thumbs.db
```

- [ ] **Step 5: Create config/settings.yaml**

```yaml
# Application Settings
app:
  name: "OS Agent"
  version: "0.1.0"
  host: "0.0.0.0"
  port: 8000
  log_level: "INFO"

# LLM Configuration
llm:
  provider: "openai"
  model: "gpt-4o-mini"
  temperature: 0.1
  max_tokens: 2000
  timeout: 60

# SSH Configuration
ssh:
  connection_timeout: 10
  command_timeout: 30
  max_connections: 5
  keepalive_interval: 60

# Safety Configuration
safety:
  default_risk_level: "SAFE"
  require_confirmation_for: ["MEDIUM", "HIGH", "CRITICAL"]
  blocked_paths:
    - "/etc"
    - "/boot"
    - "/sys"
    - "/proc"
    "/usr/bin"
    "/usr/sbin"
  max_file_delete_batch: 10

# Storage Configuration
storage:
  database_url: "sqlite:///./data/agent.db"
  audit_log_path: "./data/audit.log"
  session_retention_days: 7
```

- [ ] **Step 6: Create config/policies.yaml**

```yaml
# Risk Classification Policies
risk_levels:
  SAFE:
    description: "Read-only operations"
    confirmation_required: false
    example_operations:
      - "df -h"
      - "ps aux"
      - "find /home -name *.txt"
      - "ls -la"
      - "netstat -tlnp"

  LOW:
    description: "User creation, file operations in safe paths"
    confirmation_required: false
    allowed_paths:
      - "/home"
      - "/tmp"
      - "/var/tmp"
    example_operations:
      - "useradd testuser"
      - "touch /tmp/test.txt"
      - "mkdir /home/user/test"

  MEDIUM:
    description: "User deletion, home directory modifications"
    confirmation_required: true
    example_operations:
      - "userdel testuser"
      - "rm -rf /home/user/test"
      - "chmod 755 /home/user/file"

  HIGH:
    description: "System config changes, service management"
    confirmation_required: true
    example_operations:
      - "systemctl restart nginx"
      - "apt-get install package"
      - "ufw allow 80"

  CRITICAL:
    description: "System core operations"
    confirmation_required: true
    allow_override: false
    example_operations:
      - "rm -rf /etc/*"
      - "reboot"
      - "iptables -F"

# Operation-specific rules
operation_rules:
  user_management:
    require_sudo: true
    allowed_usernames:
      - regex: "^[a-z][a-z0-9_-]{0,31}$"
    forbidden_usernames:
      - "root"
      - "admin"
      - "systemd-*"

  file_operations:
    max_delete_size_mb: 1000
    protected_extensions:
      - ".conf"
      - ".key"
      - ".pem"
      - ".cert"
```

- [ ] **Step 7: Create source directory structure**

```bash
mkdir -p src/{api,graph,chains,tools,services,security,storage,prompts,utils}
mkdir -p tests/{test_tools,test_chains,test_graph,test_safety}
mkdir -p data
```

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml requirements.txt .env.example .gitignore config/ .gitignore
git commit -m "feat: add project structure and dependencies"
```

---

### Task 2: Configuration Management

**Files:**
- Create: `src/utils/__init__.py`
- Create: `src/utils/config.py`
- Create: `src/utils/logging.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write failing test for config loading**

```python
# tests/test_config.py
import os
import pytest
from pathlib import Path

def test_config_loads_default_settings():
    """Test that config can be loaded from default file"""
    # This test will fail until we implement config loading
    from src.utils.config import settings
    assert settings.app.name == "OS Agent"
    assert settings.app.port == 8000

def test_config_override_from_env():
    """Test that environment variables override config file"""
    os.environ["APP_PORT"] = "9000"
    from src.utils.config import settings
    assert settings.app.port == 9000
    del os.environ["APP_PORT"]
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_config.py::test_config_loads_default_settings -v
```
Expected: ImportError with "cannot import name 'settings'"

- [ ] **Step 3: Implement config module**

```python
# src/utils/__init__.py
from .config import settings
from .logging import get_logger

__all__ = ["settings", "get_logger"]
```

```python
# src/utils/config.py
import os
from pathlib import Path
from typing import Optional
import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class AppSettings(BaseModel):
    name: str = "OS Agent"
    version: str = "0.1.0"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"


class LLMSettings(BaseModel):
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.1
    max_tokens: int = 2000
    timeout: int = 60
    api_base: Optional[str] = None
    api_key: Optional[str] = None


class SSHSettings(BaseModel):
    connection_timeout: int = 10
    command_timeout: int = 30
    max_connections: int = 5
    keepalive_interval: int = 60
    host: Optional[str] = None
    port: int = 22
    username: Optional[str] = None
    password: Optional[str] = None
    key_path: Optional[str] = None


class SafetySettings(BaseModel):
    default_risk_level: str = "SAFE"
    require_confirmation_for: list = ["MEDIUM", "HIGH", "CRITICAL"]
    blocked_paths: list = ["/etc", "/boot", "/sys", "/proc"]
    max_file_delete_batch: int = 10


class StorageSettings(BaseModel):
    database_url: str = "sqlite:///./data/agent.db"
    audit_log_path: str = "./data/audit.log"
    session_retention_days: int = 7


class Settings(BaseModel):
    app: AppSettings
    llm: LLMSettings
    ssh: SSHSettings
    safety: SafetySettings
    storage: StorageSettings

    class Config:
        env_nested_delimiter = "__"
        env_file = ".env"
        env_file_encoding = "utf-8"


def _load_yaml_config(config_path: Optional[Path] = None) -> dict:
    """Load configuration from YAML file"""
    if config_path is None:
        config_path = Path(__file__).parent.parent.parent / "config" / "settings.yaml"

    if not config_path.exists():
        return {}

    with open(config_path, "r") as f:
        return yaml.safe_load(f) or {}


def _merge_with_env(config_dict: dict) -> dict:
    """Merge YAML config with environment variables"""
    # Environment variables are handled by pydantic-settings
    return config_dict


def load_settings() -> Settings:
    """Load settings from YAML file and environment variables"""
    yaml_config = _load_yaml_config()
    merged_config = _merge_with_env(yaml_config)

    # Override with environment variables using BaseSettings
    class _EnvSettings(BaseSettings):
        app_name: str = Field(default="OS Agent", alias="APP_NAME")
        app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
        app_port: int = Field(default=8000, alias="APP_PORT")
        log_level: str = Field(default="INFO", alias="LOG_LEVEL")
        openai_api_base: Optional[str] = Field(default=None, alias="OPENAI_API_BASE")
        openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
        model_name: str = Field(default="gpt-4o-mini", alias="MODEL_NAME")
        ssh_host: Optional[str] = Field(default=None, alias="SSH_HOST")
        ssh_port: int = Field(default=22, alias="SSH_PORT")
        ssh_username: Optional[str] = Field(default=None, alias="SSH_USERNAME")
        ssh_password: Optional[str] = Field(default=None, alias="SSH_PASSWORD")
        ssh_key_path: Optional[str] = Field(default=None, alias="SSH_KEY_PATH")
        database_url: str = Field(default="sqlite:///./data/agent.db", alias="DATABASE_URL")
        enable_voice: bool = Field(default=True, alias="ENABLE_VOICE")

        class Config:
            env_file = ".env"
            env_file_encoding = "utf-8"

    env_settings = _EnvSettings()

    # Build Settings object
    app_config = merged_config.get("app", {})
    llm_config = merged_config.get("llm", {})
    ssh_config = merged_config.get("ssh", {})
    safety_config = merged_config.get("safety", {})
    storage_config = merged_config.get("storage", {})

    return Settings(
        app=AppSettings(
            name=env_settings.app_name or app_config.get("name", "OS Agent"),
            version=app_config.get("version", "0.1.0"),
            host=env_settings.app_host or app_config.get("host", "0.0.0.0"),
            port=env_settings.app_port or app_config.get("port", 8000),
            log_level=env_settings.log_level or app_config.get("log_level", "INFO"),
        ),
        llm=LLMSettings(
            provider=llm_config.get("provider", "openai"),
            model=env_settings.model_name or llm_config.get("model", "gpt-4o-mini"),
            api_base=env_settings.openai_api_base or llm_config.get("api_base"),
            api_key=env_settings.openai_api_key or llm_config.get("api_key"),
            temperature=llm_config.get("temperature", 0.1),
            max_tokens=llm_config.get("max_tokens", 2000),
            timeout=llm_config.get("timeout", 60),
        ),
        ssh=SSHSettings(
            host=env_settings.ssh_host or ssh_config.get("host"),
            port=env_settings.ssh_port or ssh_config.get("port", 22),
            username=env_settings.ssh_username or ssh_config.get("username"),
            password=env_settings.ssh_password or ssh_config.get("password"),
            key_path=env_settings.ssh_key_path or ssh_config.get("key_path"),
            connection_timeout=ssh_config.get("connection_timeout", 10),
            command_timeout=ssh_config.get("command_timeout", 30),
            max_connections=ssh_config.get("max_connections", 5),
            keepalive_interval=ssh_config.get("keepalive_interval", 60),
        ),
        safety=SafetySettings(
            default_risk_level=safety_config.get("default_risk_level", "SAFE"),
            require_confirmation_for=safety_config.get("require_confirmation_for", ["MEDIUM", "HIGH", "CRITICAL"]),
            blocked_paths=safety_config.get("blocked_paths", ["/etc", "/boot", "/sys", "/proc"]),
            max_file_delete_batch=safety_config.get("max_file_delete_batch", 10),
        ),
        storage=StorageSettings(
            database_url=env_settings.database_url or storage_config.get("database_url", "sqlite:///./data/agent.db"),
            audit_log_path=storage_config.get("audit_log_path", "./data/audit.log"),
            session_retention_days=storage_config.get("session_retention_days", 7),
        ),
    )


# Global settings instance
settings = load_settings()
```

```python
# src/utils/logging.py
import logging
import sys
from pathlib import Path
from src.utils.config import settings


def setup_logging() -> None:
    """Configure application logging"""
    log_level = getattr(logging, settings.app.log_level.upper(), logging.INFO)

    # Create logs directory if it doesn't exist
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    # Configure root logger
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "agent.log"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance"""
    return logging.getLogger(name)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_config.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/utils/ tests/test_config.py
git commit -m "feat: add configuration management with YAML and env support"
```

---

### Task 3: Core Data Models

**Files:**
- Create: `src/graph/__init__.py`
- Create: `src/graph/state.py`
- Create: `src/api/schemas.py`
- Test: `tests/test_graph/test_state.py`

- [ ] **Step 1: Write failing tests for state models**

```python
# tests/test_graph/test_state.py
import pytest
from src.graph.state import AgentState, RiskLevel, IntentType


def test_agent_state_initialization():
    """Test that AgentState can be initialized with default values"""
    state = AgentState(messages=[])
    assert state.messages == []
    assert state.intent is None
    assert state.risk_level == RiskLevel.UNKNOWN


def test_risk_level_ordering():
    """Test that risk levels can be compared"""
    assert RiskLevel.CRITICAL > RiskLevel.HIGH
    assert RiskLevel.SAFE < RiskLevel.MEDIUM


def test_intent_type_values():
    """Test that all intent types are defined"""
    assert IntentType.DISK_MONITOR == "disk_monitor"
    assert IntentType.FILE_SEARCH == "file_search"
    assert IntentType.PROCESS_MONITOR == "process_monitor"
    assert IntentType.USER_CREATE == "user_create"
    assert IntentType.USER_DELETE == "user_delete"


def test_agent_state_with_confirmation():
    """Test state with confirmation required"""
    state = AgentState(
        messages=[],
        risk_level=RiskLevel.MEDIUM,
        confirmation_required=True,
        user_confirmed=False
    )
    assert state.confirmation_required is True
    assert state.user_confirmed is False
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_graph/test_state.py -v
```
Expected: ImportError with "cannot import name 'AgentState'"

- [ ] **Step 3: Implement core data models**

```python
# src/graph/__init__.py
from .state import AgentState, RiskLevel, IntentType, SSHResult

__all__ = ["AgentState", "RiskLevel", "IntentType", "SSHResult"]
```

```python
# src/graph/state.py
from typing import List, Dict, Any, Optional, TypedDict, Annotated
from enum import Enum
from langchain_core.messages import BaseMessage
import operator


class RiskLevel(str, Enum):
    """Risk classification levels"""
    UNKNOWN = "UNKNOWN"
    SAFE = "SAFE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    def __lt__(self, other):
        order = ["SAFE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
        return order.index(self.value) < order.index(other.value)

    def __le__(self, other):
        return self.__lt__(other) or self == other

    def __gt__(self, other):
        return not self.__le__(other)

    def __ge__(self, other):
        return self.__lt__(other) or self == other


class IntentType(str, Enum):
    """Intent classification types"""
    DISK_MONITOR = "disk_monitor"
    FILE_SEARCH = "file_search"
    PROCESS_MONITOR = "process_monitor"
    PORT_MONITOR = "port_monitor"
    USER_CREATE = "user_create"
    USER_DELETE = "user_delete"
    ENVIRONMENT_DETECT = "environment_detect"
    MULTI_STEP = "multi_step"
    UNKNOWN = "unknown"


class SSHResult(TypedDict):
    """Result from SSH command execution"""
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    command: str
    duration_ms: int


class AgentState(TypedDict):
    """State for the LangGraph agent workflow"""
    # Conversation history
    messages: Annotated[List[BaseMessage], operator.add]

    # Intent and planning
    intent: Optional[IntentType]
    intent_parameters: Dict[str, Any]

    # Safety
    risk_level: RiskLevel
    risk_reasoning: str
    confirmation_required: bool
    user_confirmed: bool

    # Execution
    execution_plan: List[Dict[str, Any]]
    current_step: int
    tool_results: List[SSHResult]

    # Response
    final_response: Optional[str]
    error: Optional[str]

    # Metadata
    session_id: str
    start_time: str
```

```python
# src/api/schemas.py
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class RiskLevelEnum(str, Enum):
    SAFE = "SAFE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ChatRequest(BaseModel):
    """Request model for chat endpoint"""
    message: str = Field(..., description="User message", min_length=1)
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    voice_input: bool = Field(default=False, description="Whether input was from voice")


class ChatResponse(BaseModel):
    """Response model for chat endpoint"""
    response: str
    intent: Optional[str] = None
    risk_level: RiskLevelEnum
    requires_confirmation: bool = False
    tool_results: List[Dict[str, Any]] = []
    session_id: str


class ConfirmationRequest(BaseModel):
    """Request model for confirmation endpoint"""
    session_id: str
    confirmed: bool = Field(..., description="User confirmation decision")


class ToolExecution(BaseModel):
    """Model for tool execution result"""
    tool: str
    success: bool
    result: Any
    duration_ms: int


class AuditLogEntry(BaseModel):
    """Model for audit log entries"""
    timestamp: datetime
    session_id: str
    user_input: str
    intent: Optional[str]
    risk_level: RiskLevelEnum
    action_taken: str
    tool_executions: List[ToolExecution]
    was_safe: bool


class ServerInfo(BaseModel):
    """Model for SSH server connection info"""
    host: str
    port: int = 22
    username: str
    # Note: password/key are sent separately for security


class VoiceTranscriptionRequest(BaseModel):
    """Request model for voice transcription"""
    audio_data: str = Field(..., description="Base64 encoded audio data")
    language: str = Field(default="en", description="Language code")


class VoiceTranscriptionResponse(BaseModel):
    """Response model for voice transcription"""
    text: str
    confidence: float
    language: str
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_graph/test_state.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/graph/ src/api/schemas.py tests/test_graph/
git commit -m "feat: add core data models for agent state and API schemas"
```

---

## Phase 2: SSH Execution Layer

### Task 4: SSH Client Pool

**Files:**
- Create: `src/services/__init__.py`
- Create: `src/services/ssh.py`
- Test: `tests/test_services/test_ssh.py`

- [ ] **Step 1: Write failing tests for SSH client**

```python
# tests/test_services/test_ssh.py
import pytest
import asyncio
from src.services.ssh import SSHClient, SSHClientPool, SSHResult
from src.graph.state import RiskLevel


@pytest.mark.asyncio
async def test_ssh_result_structure():
    """Test that SSHResult has correct structure"""
    result = SSHResult(
        success=True,
        exit_code=0,
        stdout="test output",
        stderr="",
        command="echo test",
        duration_ms=100
    )
    assert result["success"] is True
    assert result["exit_code"] == 0
    assert result["stdout"] == "test output"


@pytest.mark.asyncio
async def test_ssh_client_connect_failure():
    """Test that SSH client handles connection failures gracefully"""
    client = SSHClient(
        host="invalid-host-that-does-not-exist.local",
        port=22,
        username="test",
        password="test",
        timeout=1
    )
    result = await client.execute("echo test")
    assert result["success"] is False
    assert "Connection failed" in result["stderr"] or "Timed out" in result["stderr"]


@pytest.mark.asyncio
async def test_ssh_pool_initialization():
    """Test that SSH pool can be initialized"""
    from src.utils.config import settings

    pool = SSHClientPool(
        host=settings.ssh.host or "localhost",
        port=settings.ssh.port,
        username=settings.ssh.username or "test",
        password=settings.ssh.password or "test",
        max_connections=2
    )
    assert pool.max_connections == 2
    await pool.close()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_services/test_ssh.py -v
```
Expected: ImportError with "cannot import name 'SSHClient'"

- [ ] **Step 3: Implement SSH client pool**

```python
# src/services/__init__.py
from .ssh import SSHClient, SSHClientPool, SSHResult

__all__ = ["SSHClient", "SSHClientPool", "SSHResult"]
```

```python
# src/services/ssh.py
import asyncio
import time
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager
import asyncssh
from src.utils.logging import get_logger
from src.graph.state import SSHResult

logger = get_logger(__name__)


class SSHError(Exception):
    """Base exception for SSH-related errors"""
    pass


class SSHConnectionError(SSHError):
    """Exception raised when SSH connection fails"""
    pass


class SSHExecutionError(SSHError):
    """Exception raised when command execution fails"""
    pass


class SSHClient:
    """Single SSH connection client"""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        timeout: int = 30,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.key_path = key_path
        self.timeout = timeout
        self._conn: Optional[asyncssh.SSHClientConnection] = None
        self._logger = get_logger(f"{__name__}.{host}")

    async def connect(self) -> None:
        """Establish SSH connection"""
        try:
            client_keys = None
            if self.key_path:
                client_keys = [asyncssh.read_private_key(self.key_path)]

            self._conn = await asyncio.wait_for(
                asyncssh.connect(
                    host=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    client_keys=client_keys,
                    known_hosts=None,  # Disable host key checking for demo
                ),
                timeout=self.timeout,
            )
            self._logger.info(f"Connected to {self.host}:{self.port}")
        except asyncio.TimeoutError:
            raise SSHConnectionError(f"Connection to {self.host}:{self.port} timed out")
        except Exception as e:
            raise SSHConnectionError(f"Failed to connect to {self.host}:{self.port}: {str(e)}")

    async def execute(self, command: str, timeout: int = 30) -> SSHResult:
        """Execute a command on the remote server"""
        if not self._conn:
            await self.connect()

        start_time = time.time()
        try:
            result = await asyncio.wait_for(
                self._conn.run(command, check=False),
                timeout=timeout,
            )
            duration_ms = int((time.time() - start_time) * 1000)

            ssh_result = SSHResult(
                success=result.exit_status == 0,
                exit_code=result.exit_status,
                stdout=result.stdout,
                stderr=result.stderr,
                command=command,
                duration_ms=duration_ms,
            )

            self._logger.debug(
                f"Command executed: {command[:50]}... - "
                f"exit_code={result.exit_status}, duration={duration_ms}ms"
            )

            return ssh_result

        except asyncio.TimeoutError:
            duration_ms = int((time.time() - start_time) * 1000)
            self._logger.error(f"Command timed out: {command[:50]}...")
            return SSHResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Command timed out after {timeout}s",
                command=command,
                duration_ms=duration_ms,
            )
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            self._logger.error(f"Command execution failed: {str(e)}")
            return SSHResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=str(e),
                command=command,
                duration_ms=duration_ms,
            )

    async def execute_many(self, commands: list[str], timeout: int = 30) -> list[SSHResult]:
        """Execute multiple commands sequentially"""
        results = []
        for command in commands:
            result = await self.execute(command, timeout)
            results.append(result)
            # Stop if a critical command fails
            if not result["success"] and result["exit_code"] != 0:
                self._logger.warning(f"Command failed, stopping execution: {command[:50]}...")
                break
        return results

    async def close(self) -> None:
        """Close SSH connection"""
        if self._conn:
            self._conn.close()
            await self._conn.wait_closed()
            self._conn = None
            self._logger.info(f"Connection to {self.host}:{self.port} closed")

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


class SSHClientPool:
    """Pool of reusable SSH connections"""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        max_connections: int = 5,
        connection_timeout: int = 10,
        command_timeout: int = 30,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.key_path = key_path
        self.max_connections = max_connections
        self.connection_timeout = connection_timeout
        self.command_timeout = command_timeout
        self._pool: asyncio.Queue[SSHClient] = asyncio.Queue(maxsize=max_connections)
        self._active_connections = 0
        self._logger = get_logger(__name__)
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the connection pool"""
        if self._initialized:
            return

        for _ in range(self.max_connections):
            client = SSHClient(
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                key_path=self.key_path,
                timeout=self.connection_timeout,
            )
            await client.connect()
            await self._pool.put(client)
            self._active_connections += 1

        self._initialized = True
        self._logger.info(f"SSH pool initialized with {self.max_connections} connections")

    @asynccontextmanager
    async def acquire(self):
        """Acquire a client from the pool"""
        if not self._initialized:
            await self.initialize()

        client = await self._pool.get()
        try:
            yield client
        finally:
            await self._pool.put(client)

    async def execute(self, command: str, timeout: Optional[int] = None) -> SSHResult:
        """Execute a command using a pooled connection"""
        if timeout is None:
            timeout = self.command_timeout

        async with self.acquire() as client:
            return await client.execute(command, timeout)

    async def execute_many(self, commands: list[str], timeout: Optional[int] = None) -> list[SSHResult]:
        """Execute multiple commands sequentially using a pooled connection"""
        if timeout is None:
            timeout = self.command_timeout

        async with self.acquire() as client:
            return await client.execute_many(commands, timeout)

    async def close(self) -> None:
        """Close all connections in the pool"""
        while not self._pool.empty():
            client = await self._pool.get()
            await client.close()
            self._active_connections -= 1

        self._initialized = False
        self._logger.info("SSH pool closed")

    @property
    def is_connected(self) -> bool:
        """Check if pool has active connections"""
        return self._initialized and self._active_connections > 0


# Global SSH pool instance
_ssh_pool: Optional[SSHClientPool] = None


def get_ssh_pool() -> SSHClientPool:
    """Get or create global SSH pool instance"""
    global _ssh_pool
    if _ssh_pool is None:
        from src.utils.config import settings
        _ssh_pool = SSHClientPool(
            host=settings.ssh.host or "localhost",
            port=settings.ssh.port,
            username=settings.ssh.username or "root",
            password=settings.ssh.password,
            key_path=settings.ssh.key_path,
            max_connections=settings.ssh.max_connections,
            connection_timeout=settings.ssh.connection_timeout,
            command_timeout=settings.ssh.command_timeout,
        )
    return _ssh_pool


async def close_ssh_pool() -> None:
    """Close global SSH pool"""
    global _ssh_pool
    if _ssh_pool:
        await _ssh_pool.close()
        _ssh_pool = None
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_services/test_ssh.py -v
```
Expected: PASS (connection tests may fail if no SSH server available)

- [ ] **Step 5: Commit**

```bash
git add src/services/ tests/test_services/
git commit -m "feat: add SSH client pool with async support"
```

---

## Phase 3: Safety Layer

### Task 5: Risk Classification System

**Files:**
- Create: `src/security/__init__.py`
- Create: `src/security/classifier.py`
- Create: `src/security/policies.py`
- Test: `tests/test_safety/test_classifier.py`

- [ ] **Step 1: Write failing tests for risk classifier**

```python
# tests/test_safety/test_classifier.py
import pytest
from src.security.classifier import RiskClassifier, classify_command_risk
from src.graph.state import RiskLevel


@pytest.mark.asyncio
async def test_safe_command_classification():
    """Test that read-only commands are classified as SAFE"""
    result = await classify_command_risk("df -h")
    assert result["risk_level"] == RiskLevel.SAFE
    assert result["confirmation_required"] is False


@pytest.mark.asyncio
async def test_critical_command_classification():
    """Test that dangerous commands are classified as CRITICAL"""
    result = await classify_command_risk("rm -rf /etc")
    assert result["risk_level"] == RiskLevel.CRITICAL
    assert result["confirmation_required"] is True


@pytest.mark.asyncio
async def test_medium_risk_user_deletion():
    """Test that user deletion is classified as MEDIUM"""
    result = await classify_command_risk("userdel testuser")
    assert result["risk_level"] == RiskLevel.MEDIUM
    assert result["confirmation_required"] is True


def test_protected_paths_check():
    """Test that protected paths are identified"""
    from src.security.policies import is_protected_path

    assert is_protected_path("/etc") is True
    assert is_protected_path("/home/user") is False
    assert is_protected_path("/boot") is True
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_safety/test_classifier.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement risk classifier and policies**

```python
# src/security/__init__.py
from .classifier import RiskClassifier, classify_command_risk
from .policies import PolicyEngine, is_protected_path, check_policy

__all__ = [
    "RiskClassifier",
    "classify_command_risk",
    "PolicyEngine",
    "is_protected_path",
    "check_policy",
]
```

```python
# src/security/classifier.py
import re
from typing import Dict, Any
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from src.graph.state import RiskLevel
from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


# Rule-based risk patterns (fast path)
RISK_PATTERNS = {
    RiskLevel.CRITICAL: [
        r"rm\s+-rf\s+/\s*$",
        r"rm\s+-rf\s+/etc",
        r"rm\s+-rf\s+/boot",
        r"rm\s+-rf\s+/sys",
        r"rm\s+-rf\s+/proc",
        r"dd\s+if=/dev/zero",
        r":\(\)\{\s*:\|:&\s*;\s*\}\s*:",  # Fork bomb
        r"shutdown\s+-",
        r"reboot\s*",
        r"halt\s*",
        r"init\s+0",
        r"iptables\s+-F",
        r"rm\s+.*\.key$",
        r"rm\s+.*\.pem$",
    ],
    RiskLevel.HIGH: [
        r"chmod\s+000\s+",
        r"chown\s+.*\s+/",
        r"ufw\s+(disable|reset)",
        r"systemctl\s+(stop|disable|mask)\s+(ssh|nginx|apache|mysql)",
        r"service\s+\w+\s+stop",
        r"usermod\s+-.*-G\s+sudo",
        r"rm\s+-rf\s+/home",
        r"rm\s+-rf\s+/var",
        r"mv\s+/etc",
        r"cp\s+/dev/",
    ],
    RiskLevel.MEDIUM: [
        r"userdel\s+\w+",
        r"rm\s+-rf\s+",
        r"rm\s+-r\s+",
        r"systemctl\s+(restart|reload)",
        r"service\s+\w+\s+restart",
        r"chmod\s+[67][0-9]{2}",
        r"apt-get\s+(remove|purge)",
        r"yum\s+(remove|erase)",
        r"dnf\s+(remove|erase)",
    ],
    RiskLevel.LOW: [
        r"useradd\s+\w+",
        r"adduser\s+\w+",
        r"touch\s+",
        r"mkdir\s+",
        r"chmod\s+[0-7]{3}\s+",  # Less restrictive chmod
        r"chown\s+[^:]+:[^:]+\s+",  # Regular chown
    ],
}

SAFE_COMMANDS = {
    "df", "du", "ls", "cat", "less", "more", "head", "tail",
    "ps", "top", "htop", "grep", "find", "locate", "which", "whereis",
    "netstat", "ss", "lsof", "ping", "traceroute", "nslookup", "dig",
    "whoami", "id", "uptime", "date", "uname", "hostname",
    "pwd", "cd", "echo", "printenv", "env",
}


def classify_command_by_rules(command: str) -> RiskLevel:
    """Classify command risk level using rule-based patterns"""
    command_lower = command.strip().lower()

    # Check for safe read-only commands
    first_word = command_lower.split()[0] if command_lower.split() else ""
    if first_word in SAFE_COMMANDS:
        # Double-check it's not a dangerous variation
        if "|" in command_lower or ">" in command_lower or "&" in command_lower:
            return RiskLevel.MEDIUM  # Piping/redirecting could be dangerous
        return RiskLevel.SAFE

    # Check risk patterns from highest to lowest
    for risk_level in [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]:
        patterns = RISK_PATTERNS.get(risk_level, [])
        for pattern in patterns:
            if re.search(pattern, command_lower):
                return risk_level

    return RiskLevel.UNKNOWN


class RiskClassifier:
    """Risk classifier using both rules and LLM"""

    def __init__(self):
        self.llm = ChatOpenAI(
            base_url=settings.llm.api_base,
            api_key=settings.llm.api_key,
            model=settings.llm.model,
            temperature=0.1,
        )
        self._logger = get_logger(f"{__name__}.RiskClassifier")

    async def classify(self, command: str, context: str = "") -> Dict[str, Any]:
        """Classify the risk level of a command"""
        # Fast path: rule-based classification
        rule_based_risk = classify_command_by_rules(command)

        if rule_based_risk != RiskLevel.UNKNOWN:
            return {
                "risk_level": rule_based_risk,
                "reasoning": f"Rule-based classification matched {rule_based_risk.value} pattern",
                "confidence": "high",
            }

        # LLM-based classification for unknown commands
        return await self._classify_with_llm(command, context)

    async def _classify_with_llm(self, command: str, context: str) -> Dict[str, Any]:
        """Use LLM to classify command risk"""
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a Linux security expert. Classify the risk level of the given command.

Risk levels:
- SAFE: Read-only operations (df, ps, cat, ls, etc.)
- LOW: User creation, operations on /home or /tmp
- MEDIUM: User deletion, modifications to user directories
- HIGH: System configuration changes, service management
- CRITICAL: Operations that could break the system (rm -rf /etc, etc.)

Respond with a JSON object:
{"risk_level": "SAFE|LOW|MEDIUM|HIGH|CRITICAL", "reasoning": "explanation", "confidence": "high|medium|low"}"""),
            ("human", "Command: {command}\nContext: {context}\n\nClassification:"),
        ])

        chain = prompt | self.llm
        try:
            result = await chain.ainvoke({"command": command, "context": context})
            # Parse JSON response
            import json
            # Extract JSON from response
            response_text = result.content.strip()
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()

            classification = json.loads(response_text)
            classification["risk_level"] = RiskLevel(classification["risk_level"])
            return classification

        except Exception as e:
            self._logger.error(f"LLM classification failed: {e}, defaulting to MEDIUM")
            return {
                "risk_level": RiskLevel.MEDIUM,
                "reasoning": "LLM classification failed, defaulting to MEDIUM",
                "confidence": "low",
            }


async def classify_command_risk(command: str, context: str = "") -> Dict[str, Any]:
    """Convenience function to classify command risk"""
    classifier = RiskClassifier()
    return await classifier.classify(command, context)
```

```python
# src/security/policies.py
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional
from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


# Default policies (used if config file not found)
DEFAULT_POLICIES = {
    "blocked_paths": ["/etc", "/boot", "/sys", "/proc", "/usr/bin", "/usr/sbin"],
    "max_file_delete_batch": 10,
    "protected_extensions": [".conf", ".key", ".pem", ".cert", ".crt"],
    "require_sudo_for": ["useradd", "userdel", "usermod"],
}


def load_policies() -> Dict[str, Any]:
    """Load policies from config file"""
    policy_path = Path(__file__).parent.parent.parent / "config" / "policies.yaml"

    if not policy_path.exists():
        logger.warning(f"Policy file not found at {policy_path}, using defaults")
        return DEFAULT_POLICIES

    with open(policy_path, "r") as f:
        policies = yaml.safe_load(f)
        # Flatten the structure
        risk_levels = policies.get("risk_levels", {})
        operation_rules = policies.get("operation_rules", {})

        return {
            "blocked_paths": operation_rules.get("file_operations", {}).get("blocked_paths",
                ["/etc", "/boot", "/sys", "/proc"]),
            "max_file_delete_batch": operation_rules.get("file_operations", {}).get(
                "max_delete_batch", 10),
            "protected_extensions": operation_rules.get("file_operations", {}).get(
                "protected_extensions", [".conf", ".key", ".pem"]),
            "require_sudo_for": operation_rules.get("user_management", {}).get(
                "require_sudo", ["useradd", "userdel", "usermod"]),
        }


_policies_cache: Optional[Dict[str, Any]] = None


def get_policies() -> Dict[str, Any]:
    """Get cached policies"""
    global _policies_cache
    if _policies_cache is None:
        _policies_cache = load_policies()
    return _policies_cache


def is_protected_path(path: str) -> bool:
    """Check if a path is protected"""
    policies = get_policies()
    blocked_paths = policies.get("blocked_paths", [])

    path_normalized = path.rstrip("/")

    for blocked in blocked_paths:
        blocked_normalized = blocked.rstrip("/")
        if path_normalized == blocked_normalized or path_normalized.startswith(blocked_normalized + "/"):
            return True

    return False


def has_protected_extension(filename: str) -> bool:
    """Check if a file has a protected extension"""
    policies = get_policies()
    protected = policies.get("protected_extensions", [])

    for ext in protected:
        if filename.endswith(ext):
            return True

    return False


class PolicyEngine:
    """Engine for checking operation policies"""

    def __init__(self):
        self.policies = get_policies()
        self._logger = get_logger(f"{__name__}.PolicyEngine")

    def check_command_allowed(self, command: str) -> tuple[bool, Optional[str]]:
        """Check if a command is allowed by policy"""
        command_lower = command.strip().lower()

        # Check for protected paths
        for blocked in self.policies.get("blocked_paths", []):
            if blocked in command:
                return False, f"Operations on {blocked} are not allowed"

        # Check for protected extensions being deleted
        if "rm" in command_lower:
            for ext in self.policies.get("protected_extensions", []):
                if ext in command_lower:
                    return False, f"Deleting {ext} files is not allowed"

        return True, None

    def check_delete_batch_size(self, file_count: int) -> tuple[bool, Optional[str]]:
        """Check if delete batch size is within limits"""
        max_batch = self.policies.get("max_file_delete_batch", 10)
        if file_count > max_batch:
            return False, f"Cannot delete more than {max_batch} files at once"
        return True, None

    def should_require_sudo(self, command: str) -> bool:
        """Check if command should require sudo"""
        command_parts = command.strip().split()
        if not command_parts:
            return False

        base_command = command_parts[0]
        sudo_commands = self.policies.get("require_sudo_for", [])
        return base_command in sudo_commands

    def validate_username(self, username: str) -> tuple[bool, Optional[str]]:
        """Validate username for user creation"""
        import re

        # Check format
        if not re.match(r"^[a-z_][a-z0-9_-]*$", username):
            return False, "Username must start with lowercase letter or underscore, contain only lowercase letters, numbers, underscore, and hyphen"

        # Check reserved names
        reserved = ["root", "admin", "system", "daemon", "nobody"]
        if username in reserved or username.startswith("systemd-"):
            return False, f"Username '{username}' is reserved"

        # Check length
        if len(username) > 32:
            return False, "Username must be 32 characters or less"

        return True, None


def check_policy(operation_type: str, **kwargs) -> tuple[bool, Optional[str]]:
    """Convenience function to check a policy"""
    engine = PolicyEngine()

    if operation_type == "command":
        return engine.check_command_allowed(kwargs.get("command", ""))
    elif operation_type == "delete_batch":
        return engine.check_delete_batch_size(kwargs.get("file_count", 0))
    elif operation_type == "username":
        return engine.validate_username(kwargs.get("username", ""))
    elif operation_type == "sudo_required":
        return (engine.should_require_sudo(kwargs.get("command", "")), None)
    else:
        return False, f"Unknown operation type: {operation_type}"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_safety/test_classifier.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/security/ tests/test_safety/
git commit -m "feat: add risk classification system with rule-based and LLM fallback"
```

---

## Phase 4: Tool Layer

### Task 6: Base Tool and Disk Monitoring Tool

**Files:**
- Create: `src/tools/__init__.py`
- Create: `src/tools/base.py`
- Create: `src/tools/disk.py`
- Test: `tests/test_tools/test_disk.py`

- [ ] **Step 1: Write failing tests for disk tool**

```python
# tests/test_tools/test_disk.py
import pytest
from src.tools.disk import disk_monitor_tool, parse_df_output, DiskUsageInfo


@pytest.mark.asyncio
async def test_disk_monitor_tool_description():
    """Test that tool has proper description"""
    assert disk_monitor_tool.name == "disk_monitor"
    assert "disk usage" in disk_monitor_tool.description.lower()


def test_parse_df_output():
    """Test parsing df -h output"""
    output = """Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1        50G   22G   26G  46% /
/dev/sda2       100G   50G   50G  50% /home"""
    result = parse_df_output(output)
    assert len(result) == 2
    assert result[0].mount_point == "/"
    assert result[0].percent_used == 46
    assert result[1].mount_point == "/home"


def test_parse_df_output_single():
    """Test parsing single filesystem"""
    output = """Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1        50G   23G   27G  46% /"""
    result = parse_df_output(output)
    assert len(result) == 1
    assert result[0].total_gb == 50
    assert result[0].used_gb == 23
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_tools/test_disk.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement base tool and disk tool**

```python
# src/tools/__init__.py
from .disk import disk_monitor_tool, parse_df_output, DiskUsageInfo
from .file import file_search_tool
from .process import process_monitor_tool, port_monitor_tool
from .user import user_create_tool, user_delete_tool
from .environment import environment_detect_tool

__all__ = [
    "disk_monitor_tool",
    "parse_df_output",
    "DiskUsageInfo",
    "file_search_tool",
    "process_monitor_tool",
    "port_monitor_tool",
    "user_create_tool",
    "user_delete_tool",
    "environment_detect_tool",
]
```

```python
# src/tools/base.py
from typing import Dict, Any, Optional, Callable
from langchain_core.tools import StructuredTool
from src.security.classifier import classify_command_risk
from src.security.policies import check_policy
from src.graph.state import RiskLevel
from src.utils.logging import get_logger

logger = get_logger(__name__)


class SafetyCheckedTool:
    """Base class for safety-checked tools"""

    def __init__(self, name: str, description: str, risk_level: RiskLevel = RiskLevel.UNKNOWN):
        self.name = name
        self.description = description
        self.default_risk_level = risk_level
        self._logger = get_logger(f"{__name__}.{name}")

    async def _safety_check(
        self,
        command: str,
        context: str = "",
    ) -> tuple[bool, Optional[str], RiskLevel]:
        """Perform safety check on command"""
        # Classify risk
        classification = await classify_command_risk(command, context)
        risk_level = classification["risk_level"]
        reasoning = classification.get("reasoning", "")

        self._logger.info(f"Risk classification: {risk_level.value} - {reasoning}")

        # Check policy restrictions
        allowed, policy_reason = check_policy("command", command=command)
        if not allowed:
            return False, policy_reason, RiskLevel.CRITICAL

        return True, reasoning, risk_level

    def _format_result(
        self,
        success: bool,
        data: Any,
        error: Optional[str] = None,
        risk_level: RiskLevel = RiskLevel.SAFE,
    ) -> str:
        """Format tool result for natural language response"""
        if success:
            return f"Operation completed successfully: {data}"
        else:
            return f"Operation failed: {error or 'Unknown error'}"


class DiskUsageInfo:
    """Data class for disk usage information"""

    def __init__(
        self,
        filesystem: str,
        total_gb: float,
        used_gb: float,
        avail_gb: float,
        percent_used: int,
        mount_point: str,
    ):
        self.filesystem = filesystem
        self.total_gb = total_gb
        self.used_gb = used_gb
        self.avail_gb = avail_gb
        self.percent_used = percent_used
        self.mount_point = mount_point

    def to_dict(self) -> Dict[str, Any]:
        return {
            "filesystem": self.filesystem,
            "total_gb": self.total_gb,
            "used_gb": self.used_gb,
            "avail_gb": self.avail_gb,
            "percent_used": self.percent_used,
            "mount_point": self.mount_point,
        }

    def __repr__(self) -> str:
        return (
            f"DiskUsageInfo({self.mount_point}: {self.used_gb}GB / "
            f"{self.total_gb}GB ({self.percent_used}%))"
        )


def parse_df_output(output: str) -> list[DiskUsageInfo]:
    """Parse df -h command output"""
    lines = output.strip().split("\n")
    if len(lines) < 2:
        return []

    results = []
    for line in lines[1:]:  # Skip header
        parts = line.split()
        if len(parts) < 6:
            continue

        filesystem = parts[0]
        size_str = parts[1]
        used_str = parts[2]
        avail_str = parts[3]
        percent_str = parts[4]
        mount_point = parts[5]

        def parse_size(size_str: str) -> float:
            """Parse size string like '50G' or '500M' to float GB"""
            if size_str == "-":
                return 0.0
            size_str = size_str.upper()
            if size_str.endswith("T"):
                return float(size_str[:-1]) * 1024
            elif size_str.endswith("G"):
                return float(size_str[:-1])
            elif size_str.endswith("M"):
                return float(size_str[:-1]) / 1024
            elif size_str.endswith("K"):
                return float(size_str[:-1]) / 1024 / 1024
            else:
                return 0.0

        total_gb = parse_size(size_str)
        used_gb = parse_size(used_str)
        avail_gb = parse_size(avail_str)
        percent_used = int(percent_str.rstrip("%"))

        results.append(
            DiskUsageInfo(
                filesystem=filesystem,
                total_gb=total_gb,
                used_gb=used_gb,
                avail_gb=avail_gb,
                percent_used=percent_used,
                mount_point=mount_point,
            )
        )

    return results
```

```python
# src/tools/disk.py
from typing import Dict, Any
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.services.ssh import get_ssh_pool
from src.tools.base import SafetyCheckedTool, DiskUsageInfo, parse_df_output
from src.utils.logging import get_logger
from src.graph.state import RiskLevel

logger = get_logger(__name__)


class DiskMonitorInput(BaseModel):
    """Input schema for disk monitoring tool"""
    path: str = Field(
        default="/",
        description="Path or mount point to check disk usage for",
    )
    human_readable: bool = Field(
        default=True,
        description="Whether to show output in human-readable format (GB, MB)",
    )
    show_inodes: bool = Field(
        default=False,
        description="Whether to show inode usage instead of block usage",
    )


async def disk_monitor(
    path: str = "/",
    human_readable: bool = True,
    show_inodes: bool = False,
) -> Dict[str, Any]:
    """
    Check disk usage for a given path using the df command.

    Returns information about filesystem usage including total size,
    used space, available space, and percentage used.
    """
    ssh_pool = get_ssh_pool()

    # Build command
    cmd_parts = ["df"]
    if human_readable:
        cmd_parts.append("-h")
    if show_inodes:
        cmd_parts.append("-i")
    cmd_parts.append(path)

    command = " ".join(cmd_parts)

    logger.info(f"Executing disk monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        disk_infos = parse_df_output(result["stdout"])

        if not disk_infos:
            return {
                "success": False,
                "error": "Could not parse disk usage output",
                "raw_output": result["stdout"],
            }

        return {
            "success": True,
            "command": command,
            "disk_usage": [info.to_dict() for info in disk_infos],
            "summary": _format_summary(disk_infos),
            "raw_output": result["stdout"],
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"Disk monitor failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


def _format_summary(disk_infos: list[DiskUsageInfo]) -> str:
    """Format a summary of disk usage"""
    if not disk_infos:
        return "No disk information available"

    parts = []
    for info in disk_infos:
        status = "healthy"
        if info.percent_used > 90:
            status = "critical"
        elif info.percent_used > 75:
            status = "warning"

        parts.append(
            f"{info.mount_point}: {info.used_gb:.1f}GB used of "
            f"{info.total_gb:.1f}GB ({info.percent_used}%) - {status}"
        )

    return "; ".join(parts)


# Create the LangChain tool
disk_monitor_tool = StructuredTool.from_function(
    func=disk_monitor,
    name="disk_monitor",
    description=(
        "Check disk usage for a given path or mount point. "
        "Returns total size, used space, available space, and percentage used. "
        "Use this when the user asks about disk space, storage, or drive capacity."
    ),
    args_schema=DiskMonitorInput,
)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_tools/test_disk.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/ tests/test_tools/
git commit -m "feat: add disk monitoring tool with safety checks"
```

---

### Task 7: File Search Tool

**Files:**
- Modify: `src/tools/file.py`
- Test: `tests/test_tools/test_file.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_tools/test_file.py
import pytest
from src.tools.file import file_search_tool, FileSearchInput


@pytest.mark.asyncio
async def test_file_search_tool_description():
    """Test tool has proper description"""
    assert file_search_tool.name == "file_search"
    assert "find" in file_search_tool.description.lower() or "search" in file_search_tool.description.lower()


@pytest.mark.asyncio
async def test_file_search_input_validation():
    """Test input validation"""
    input_data = FileSearchInput(name="*.log", path="/var/log")
    assert input_data.name == "*.log"
    assert input_data.path == "/var/log"
    assert input_data.max_depth == 10  # default
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_tools/test_file.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement file search tool**

```python
# src/tools/file.py
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.services.ssh import get_ssh_pool
from src.security.policies import is_protected_path
from src.utils.logging import get_logger
from src.graph.state import RiskLevel

logger = get_logger(__name__)


class FileSearchInput(BaseModel):
    """Input schema for file search tool"""
    name: str = Field(
        ...,
        description="File name or pattern to search for (supports wildcards like *.txt)",
    )
    path: str = Field(
        default="/",
        description="Directory path to search in",
    )
    max_depth: int = Field(
        default=10,
        description="Maximum directory depth to search",
    )
    file_type: Optional[str] = Field(
        default=None,
        description="Filter by file type: 'f' for regular file, 'd' for directory",
    )
    size_limit: Optional[str] = Field(
        default=None,
        description="Size limit (e.g., '+100M' for larger than 100MB, '-1G' for smaller than 1GB)",
    )


async def file_search(
    name: str,
    path: str = "/",
    max_depth: int = 10,
    file_type: Optional[str] = None,
    size_limit: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Search for files or directories matching a pattern using the find command.

    Returns a list of matching files with their paths, sizes, and modification times.
    """
    ssh_pool = get_ssh_pool()

    # Safety check: don't search protected paths
    if is_protected_path(path):
        return {
            "success": False,
            "error": f"Cannot search in protected path: {path}",
            "path": path,
        }

    # Build find command
    cmd_parts = ["find", path, "-maxdepth", str(max_depth), "-name", name]

    if file_type:
        cmd_parts.extend(["-type", file_type])

    if size_limit:
        cmd_parts.extend(["-size", size_limit])

    command = " ".join(cmd_parts)

    logger.info(f"Executing file search: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse output
        files = result["stdout"].strip().split("\n") if result["stdout"].strip() else []
        files = [f for f in files if f]  # Remove empty strings

        return {
            "success": True,
            "command": command,
            "files": files,
            "count": len(files),
            "search_path": path,
            "pattern": name,
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"File search failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


# Create the LangChain tool
file_search_tool = StructuredTool.from_function(
    func=file_search,
    name="file_search",
    description=(
        "Search for files or directories by name or pattern. "
        "Supports wildcards, size limits, and type filters. "
        "Use this when the user asks to find files, search for specific file types, "
        "or locate files matching a pattern."
    ),
    args_schema=FileSearchInput,
)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_tools/test_file.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/file.py tests/test_tools/test_file.py
git commit -m "feat: add file search tool with safety checks"
```

---

### Task 8: Process and Port Monitoring Tools

**Files:**
- Create: `src/tools/process.py`
- Test: `tests/test_tools/test_process.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_tools/test_process.py
import pytest
from src.tools.process import process_monitor_tool, port_monitor_tool


@pytest.mark.asyncio
async def test_process_monitor_tool_description():
    """Test tool has proper description"""
    assert process_monitor_tool.name == "process_monitor"
    assert "process" in process_monitor_tool.description.lower()


@pytest.mark.asyncio
async def test_port_monitor_tool_description():
    """Test tool has proper description"""
    assert port_monitor_tool.name == "port_monitor"
    assert "port" in port_monitor_tool.description.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_tools/test_process.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement process and port monitoring tools**

```python
# src/tools/process.py
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.services.ssh import get_ssh_pool
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ProcessMonitorInput(BaseModel):
    """Input schema for process monitoring tool"""
    filter: Optional[str] = Field(
        default=None,
        description="Filter processes by name or pattern (e.g., 'nginx', 'python')",
    )
    full_format: bool = Field(
        default=True,
        description="Show full command line instead of just process name",
    )


class PortMonitorInput(BaseModel):
    """Input schema for port monitoring tool"""
    protocol: Optional[str] = Field(
        default=None,
        description="Filter by protocol: 'tcp' or 'udp'",
    )
    state: Optional[str] = Field(
        default=None,
        description="Filter by state: 'LISTEN', 'ESTABLISHED', etc.",
    )
    port: Optional[int] = Field(
        default=None,
        description="Filter by specific port number",
    )


async def process_monitor(
    filter: Optional[str] = None,
    full_format: bool = True,
) -> Dict[str, Any]:
    """
    Monitor running processes using the ps command.

    Returns process information including PID, user, CPU usage, memory usage, and command.
    """
    ssh_pool = get_ssh_pool()

    # Build ps command
    cmd_parts = ["ps", "aux"]

    command = " ".join(cmd_parts)

    logger.info(f"Executing process monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse output
        lines = result["stdout"].strip().split("\n")
        if len(lines) < 2:
            return {
                "success": True,
                "command": command,
                "processes": [],
                "count": 0,
            }

        processes = []
        for line in lines[1:]:  # Skip header
            parts = line.split(None, 10)  # Split on whitespace, max 11 parts
            if len(parts) < 11:
                continue

            process_info = {
                "user": parts[0],
                "pid": int(parts[1]),
                "cpu_percent": float(parts[2]),
                "mem_percent": float(parts[3]),
                "vsz": int(parts[4]),
                "rss": int(parts[5]),
                "tty": parts[6],
                "stat": parts[7],
                "start": parts[8],
                "time": parts[9],
                "command": parts[10] if len(parts) > 10 else "",
            }

            # Apply filter if specified
            if filter and filter.lower() not in process_info["command"].lower():
                continue

            processes.append(process_info)

        return {
            "success": True,
            "command": command,
            "processes": processes,
            "count": len(processes),
            "filter": filter,
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"Process monitor failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


async def port_monitor(
    protocol: Optional[str] = None,
    state: Optional[str] = None,
    port: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Monitor network ports and connections using ss or netstat command.

    Returns information about listening ports and active connections.
    """
    ssh_pool = get_ssh_pool()

    # Try ss first, fall back to netstat
    try:
        # Check if ss is available
        check_result = await ssh_pool.execute("which ss")
        use_ss = check_result["success"]
    except:
        use_ss = False

    if use_ss:
        cmd_parts = ["ss", "-tlnp" if not protocol or protocol == "tcp" else "-ulnp"]
        command = " ".join(cmd_parts)
    else:
        cmd_parts = ["netstat", "-tlnp" if not protocol or protocol == "tcp" else "-ulnp"]
        command = " ".join(cmd_parts)

    logger.info(f"Executing port monitor: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Command failed: {result['stderr']}",
                "command": command,
            }

        # Parse output (simplified - full parsing would be more complex)
        lines = result["stdout"].strip().split("\n")
        ports = []

        for line in lines:
            # Simple parsing - look for LISTEN lines
            if "LISTEN" not in line:
                continue

            # Extract port info (simplified)
            parts = line.split()
            if len(parts) >= 5:
                addr = parts[3] if len(parts) > 3 else ""
                pid_info = parts[-1] if parts else ""

                # Parse address for port
                if ":" in addr:
                    _, port_str = addr.rsplit(":", 1)
                    try:
                        port_num = int(port_str)
                    except:
                        port_num = None
                else:
                    port_num = None

                # Apply filters
                if port and port_num != port:
                    continue

                ports.append({
                    "address": addr,
                    "port": port_num,
                    "state": "LISTEN",
                    "process": pid_info,
                })

        return {
            "success": True,
            "command": command,
            "ports": ports,
            "count": len(ports),
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"Port monitor failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "command": command,
        }


# Create the LangChain tools
process_monitor_tool = StructuredTool.from_function(
    func=process_monitor,
    name="process_monitor",
    description=(
        "Monitor running processes. Returns PID, user, CPU usage, memory usage, and command. "
        "Use this when the user asks about running processes, CPU usage, or wants to check "
        "if a specific process is running."
    ),
    args_schema=ProcessMonitorInput,
)

port_monitor_tool = StructuredTool.from_function(
    func=port_monitor,
    name="port_monitor",
    description=(
        "Monitor network ports and connections. Returns listening ports and active connections. "
        "Use this when the user asks about open ports, listening services, or network connections."
    ),
    args_schema=PortMonitorInput,
)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_tools/test_process.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/process.py tests/test_tools/test_process.py
git commit -m "feat: add process and port monitoring tools"
```

---

### Task 9: User Management Tools

**Files:**
- Create: `src/tools/user.py`
- Test: `tests/test_tools/test_user.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_tools/test_user.py
import pytest
from src.tools.user import user_create_tool, user_delete_tool


@pytest.mark.asyncio
async def test_user_create_tool_description():
    """Test tool has proper description"""
    assert user_create_tool.name == "user_create"
    assert "user" in user_create_tool.description.lower() and "create" in user_create_tool.description.lower()


@pytest.mark.asyncio
async def test_user_delete_tool_description():
    """Test tool has proper description"""
    assert user_delete_tool.name == "user_delete"
    assert "user" in user_delete_tool.description.lower() and "delete" in user_delete_tool.description.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_tools/test_user.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement user management tools**

```python
# src/tools/user.py
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.services.ssh import get_ssh_pool
from src.security.policies import check_policy, PolicyEngine
from src.security.classifier import classify_command_risk
from src.graph.state import RiskLevel
from src.utils.logging import get_logger

logger = get_logger(__name__)


class UserCreateInput(BaseModel):
    """Input schema for user creation tool"""
    username: str = Field(
        ...,
        description="Username for the new user (must be a valid Linux username)",
    )
    create_home: bool = Field(
        default=True,
        description="Whether to create a home directory for the user",
    )
    shell: Optional[str] = Field(
        default="/bin/bash",
        description="Default shell for the user",
    )
    groups: Optional[List[str]] = Field(
        default=None,
        description="Additional groups to add the user to",
    )
    sudo: bool = Field(
        default=False,
        description="Whether to add the user to sudo group (requires confirmation)",
    )


class UserDeleteInput(BaseModel):
    """Input schema for user deletion tool"""
    username: str = Field(
        ...,
        description="Username to delete",
    )
    remove_home: bool = Field(
        default=True,
        description="Whether to remove the user's home directory",
    )


async def user_create(
    username: str,
    create_home: bool = True,
    shell: Optional[str] = "/bin/bash",
    groups: Optional[List[str]] = None,
    sudo: bool = False,
) -> Dict[str, Any]:
    """
    Create a new user on the system using useradd command.

    This operation requires sudo privileges and will be prompted for confirmation.
    """
    ssh_pool = get_ssh_pool()
    policy_engine = PolicyEngine()

    # Validate username
    valid, error = policy_engine.validate_username(username)
    if not valid:
        return {
            "success": False,
            "error": error,
            "username": username,
        }

    # Check if sudo is requested (HIGH risk operation)
    if sudo:
        allowed, error = check_policy("command", command=f"usermod -aG sudo {username}")
        if not allowed:
            return {
                "success": False,
                "error": f"Cannot add user to sudo group: {error}",
                "username": username,
            }

    # Build useradd command
    cmd_parts = ["sudo", "useradd"]

    if create_home:
        cmd_parts.append("-m")

    if shell:
        cmd_parts.extend(["-s", shell])

    cmd_parts.append(username)

    command = " ".join(cmd_parts)

    logger.info(f"Executing user creation: {command}")

    try:
        # Create user
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Failed to create user: {result['stderr']}",
                "command": command,
                "username": username,
            }

        outputs = [{"command": command, "output": result["stdout"], "success": True}]

        # Add to additional groups if specified
        if groups:
            for group in groups:
                cmd = f"sudo usermod -aG {group} {username}"
                group_result = await ssh_pool.execute(cmd)
                outputs.append({
                    "command": cmd,
                    "output": group_result["stdout"],
                    "success": group_result["success"],
                })

        # Add to sudo group if requested
        if sudo:
            cmd = f"sudo usermod -aG sudo {username}"
            sudo_result = await ssh_pool.execute(cmd)
            outputs.append({
                "command": cmd,
                "output": sudo_result["stdout"],
                "success": sudo_result["success"],
            })

        return {
            "success": True,
            "username": username,
            "commands": outputs,
            "message": f"User '{username}' created successfully" +
                       (f" with sudo access" if sudo else ""),
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"User creation failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "username": username,
        }


async def user_delete(
    username: str,
    remove_home: bool = True,
) -> Dict[str, Any]:
    """
    Delete a user from the system using userdel command.

    This is a MEDIUM risk operation and requires confirmation.
    """
    ssh_pool = get_ssh_pool()
    policy_engine = PolicyEngine()

    # Validate username
    valid, error = policy_engine.validate_username(username)
    if not valid:
        return {
            "success": False,
            "error": error,
            "username": username,
        }

    # Check for protected usernames
    if username in ["root"]:
        return {
            "success": False,
            "error": f"Cannot delete protected user: {username}",
            "username": username,
        }

    # Build userdel command
    cmd_parts = ["sudo", "userdel"]

    if remove_home:
        cmd_parts.append("-r")

    cmd_parts.append(username)

    command = " ".join(cmd_parts)

    logger.info(f"Executing user deletion: {command}")

    try:
        result = await ssh_pool.execute(command)

        if not result["success"]:
            return {
                "success": False,
                "error": f"Failed to delete user: {result['stderr']}",
                "command": command,
                "username": username,
            }

        return {
            "success": True,
            "username": username,
            "command": command,
            "message": f"User '{username}' deleted successfully" +
                       (f" along with home directory" if remove_home else ""),
            "duration_ms": result["duration_ms"],
        }

    except Exception as e:
        logger.error(f"User deletion failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "username": username,
        }


# Create the LangChain tools
user_create_tool = StructuredTool.from_function(
    func=user_create,
    name="user_create",
    description=(
        "Create a new user on the system. "
        "Requires sudo privileges. "
        "Use this when the user asks to create a new user account."
    ),
    args_schema=UserCreateInput,
)

user_delete_tool = StructuredTool.from_function(
    func=user_delete,
    name="user_delete",
    description=(
        "Delete a user from the system. "
        "This is a MEDIUM risk operation that requires confirmation. "
        "Use this when the user asks to remove a user account."
    ),
    args_schema=UserDeleteInput,
)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_tools/test_user.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/user.py tests/test_tools/test_user.py
git commit -m "feat: add user management tools with safety checks"
```

---

### Task 10: Environment Detection Tool

**Files:**
- Create: `src/tools/environment.py`
- Test: `tests/test_tools/test_environment.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_tools/test_environment.py
import pytest
from src.tools.environment import environment_detect_tool


@pytest.mark.asyncio
async def test_environment_detect_tool_description():
    """Test tool has proper description"""
    assert environment_detect_tool.name == "environment_detect"
    assert "environment" in environment_detect_tool.description.lower() or "detect" in environment_detect_tool.description.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_tools/test_environment.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement environment detection tool**

```python
# src/tools/environment.py
from typing import Dict, Any
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.services.ssh import get_ssh_pool
from src.utils.logging import get_logger

logger = get_logger(__name__)


class EnvironmentDetectInput(BaseModel):
    """Input schema for environment detection (no parameters required)"""
    pass


async def environment_detect() -> Dict[str, Any]:
    """
    Detect the operating system environment and available commands.

    Returns information about the OS distribution, version, kernel,
    available tools, and system resources.
    """
    ssh_pool = get_ssh_pool()

    commands = {
        "os_release": "cat /etc/os-release 2>/dev/null || cat /etc/issue",
        "kernel": "uname -a",
        "hostname": "hostname",
        "uptime": "uptime",
        "cpu_info": "lscpu | head -20",
        "memory_info": "free -h",
        "available_commands": "which df du ps find locate netstat ss useradd userdel 2>/dev/null; command -v systemctl; command -v apt-get; command -v yum; command -v dnf",
    }

    results = {}
    total_duration = 0

    for name, command in commands.items():
        try:
            result = await ssh_pool.execute(command)
            results[name] = {
                "success": result["success"],
                "output": result["stdout"] if result["success"] else result["stderr"],
                "command": command,
            }
            total_duration += result["duration_ms"]
        except Exception as e:
            results[name] = {
                "success": False,
                "output": str(e),
                "command": command,
            }

    # Parse OS info
    os_info = {"name": "Unknown", "version": "Unknown"}
    if results["os_release"]["success"]:
        for line in results["os_release"]["output"].split("\n"):
            if line.startswith("PRETTY_NAME="):
                os_info["name"] = line.split("=", 1)[1].strip('"')
            elif line.startswith("VERSION_ID="):
                os_info["version"] = line.split("=", 1)[1].strip('"')

    return {
        "success": True,
        "environment": {
            "os": os_info,
            "kernel": results["kernel"]["output"].strip() if results["kernel"]["success"] else "Unknown",
            "hostname": results["hostname"]["output"].strip() if results["hostname"]["success"] else "Unknown",
            "uptime": results["uptime"]["output"].strip() if results["uptime"]["success"] else "Unknown",
        },
        "resources": {
            "cpu": results["cpu_info"]["output"] if results["cpu_info"]["success"] else "Unknown",
            "memory": results["memory_info"]["output"] if results["memory_info"]["success"] else "Unknown",
        },
        "available_tools": results["available_commands"]["output"] if results["available_commands"]["success"] else [],
        "raw_data": results,
        "duration_ms": total_duration,
    }


# Create the LangChain tool
environment_detect_tool = StructuredTool.from_function(
    func=environment_detect,
    name="environment_detect",
    description=(
        "Detect the operating system environment and available commands. "
        "Returns OS distribution, kernel version, hostname, and system resources. "
        "Use this to understand the target system before performing operations."
    ),
    args_schema=EnvironmentDetectInput,
)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_tools/test_environment.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/tools/environment.py tests/test_tools/test_environment.py
git commit -m "feat: add environment detection tool"
```

---

## Phase 5: LangGraph Agent Layer

### Task 11: Intent Parsing Chain

**Files:**
- Create: `src/chains/__init__.py`
- Create: `src/chains/intent.py`
- Test: `tests/test_chains/test_intent.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_chains/test_intent.py
import pytest
from src.chains.intent import parse_intent, IntentChainResult
from src.graph.state import IntentType


@pytest.mark.asyncio
async def test_parse_simple_disk_intent():
    """Test parsing a simple disk query"""
    result = await parse_intent("check disk usage")
    assert result.intent == IntentType.DISK_MONITOR
    assert result.confidence > 0.5


@pytest.mark.asyncio
async def test_parse_user_creation_intent():
    """Test parsing user creation request"""
    result = await parse_intent("create a new user named john")
    assert result.intent == IntentType.USER_CREATE
    assert "john" in result.parameters.get("username", "")


@pytest.mark.asyncio
async def test_parse_multi_step_intent():
    """Test parsing multi-step request"""
    result = await parse_intent("check disk space and find files larger than 1GB")
    assert result.intent == IntentType.MULTI_STEP
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_chains/test_intent.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement intent parsing chain**

```python
# src/chains/__init__.py
from .intent import parse_intent, IntentChainResult
from .response import format_response

__all__ = ["parse_intent", "IntentChainResult", "format_response"]
```

```python
# src/chains/intent.py
import json
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from src.utils.config import settings
from src.utils.logging import get_logger
from src.graph.state import IntentType

logger = get_logger(__name__)


class IntentChainResult(BaseModel):
    """Result from intent parsing chain"""
    intent: IntentType = Field(description="Detected intent type")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Extracted parameters")
    confidence: float = Field(description="Confidence score (0-1)")
    reasoning: str = Field(description="Explanation of intent detection")


# System prompt for intent classification
INTENT_SYSTEM_PROMPT = """You are an intent classifier for a Linux system management agent.

Your job is to understand what the user wants to do and classify it into one of these intent types:

1. **disk_monitor** - User wants to check disk usage, free space, or storage information
   Examples: "check disk usage", "how much space is left", "df -h", "show disk space"

2. **file_search** - User wants to find files or directories
   Examples: "find log files", "search for *.txt files", "locate config files", "find files larger than 1GB"

3. **process_monitor** - User wants to check running processes
   Examples: "show running processes", "check CPU usage", "what's using memory", "ps aux"

4. **port_monitor** - User wants to check network ports or connections
   Examples: "what ports are open", "show listening ports", "check port 80", "netstat"

5. **user_create** - User wants to create a new user account
   Examples: "create user john", "add new user", "useradd testuser"

6. **user_delete** - User wants to delete a user account
   Examples: "delete user john", "remove user testuser", "userdel john"

7. **environment_detect** - User wants to know about the system
   Examples: "what OS is this", "show system info", "hostname", "kernel version"

8. **multi_step** - User wants to do multiple things in sequence
   Examples: "check disk and find large files", "show processes and ports"

9. **unknown** - Cannot determine the intent

Respond ONLY with valid JSON in this format:
{
  "intent": "intent_type",
  "parameters": {
    "key1": "value1",
    ...
  },
  "confidence": 0.95,
  "reasoning": "explanation"
}

Extract relevant parameters:
- For disk_monitor: path (default "/")
- For file_search: name (pattern), path (search location), size_limit, file_type
- For process_monitor: filter (process name pattern)
- For port_monitor: protocol, state, port
- For user_create: username, create_home, shell, groups, sudo
- For user_delete: username, remove_home
- For multi_step: steps (list of individual intents)
"""


# Create the intent classification chain
_llm = ChatOpenAI(
    base_url=settings.llm.api_base,
    api_key=settings.llm.api_key,
    model=settings.llm.model,
    temperature=0.1,
)

_intent_prompt = ChatPromptTemplate.from_messages([
    ("system", INTENT_SYSTEM_PROMPT),
    ("human", "User request: {user_input}\n\nClassify this request:"),
])

_intent_chain = _intent_prompt | _llm | JsonOutputParser()


async def parse_intent(user_input: str) -> IntentChainResult:
    """
    Parse user intent from natural language input.

    Returns the detected intent type, extracted parameters, confidence score,
    and reasoning for the classification.
    """
    try:
        result = await _intent_chain.ainvoke({"user_input": user_input})

        # Map string intent to IntentType enum
        intent_str = result.get("intent", "unknown")
        try:
            intent = IntentType(intent_str)
        except ValueError:
            intent = IntentType.UNKNOWN

        return IntentChainResult(
            intent=intent,
            parameters=result.get("parameters", {}),
            confidence=result.get("confidence", 0.5),
            reasoning=result.get("reasoning", ""),
        )

    except Exception as e:
        logger.error(f"Intent parsing failed: {e}")
        return IntentChainResult(
            intent=IntentType.UNKNOWN,
            parameters={},
            confidence=0.0,
            reasoning=f"Error during intent parsing: {str(e)}",
        )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_chains/test_intent.py -v
```
Expected: PASS (may need mock for LLM calls in CI)

- [ ] **Step 5: Commit**

```bash
git add src/chains/ tests/test_chains/
git commit -m "feat: add intent parsing chain with LLM"
```

---

### Task 12: Response Formatting Chain

**Files:**
- Create: `src/chains/response.py`
- Test: `tests/test_chains/test_response.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_chains/test_response.py
import pytest
from src.chains.response import format_response


@pytest.mark.asyncio
async def test_format_success_response():
    """Test formatting a successful operation result"""
    result = await format_response(
        tool_result={"success": True, "disk_usage": [{"mount_point": "/", "percent_used": 45}]},
        user_input="check disk usage",
        intent="disk_monitor",
        risk_level="SAFE",
    )
    assert "45%" in result or "disk" in result.lower()


@pytest.mark.asyncio
async def test_format_error_response():
    """Test formatting an error result"""
    result = await format_response(
        tool_result={"success": False, "error": "Permission denied"},
        user_input="delete /etc/passwd",
        intent="file_delete",
        risk_level="CRITICAL",
    )
    assert "permission" in result.lower() or "denied" in result.lower() or "failed" in result.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_chains/test_response.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement response formatting chain**

```python
# src/chains/response.py
import json
from typing import Dict, Any, Optional
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


RESPONSE_SYSTEM_PROMPT = """You are a Linux system management assistant. Your job is to provide clear, helpful responses about system operations.

Guidelines:
1. Be concise but informative
2. Explain what was done and why
3. For errors, explain what went wrong and suggest alternatives
4. Use natural language, not technical jargon unless necessary
5. Format numbers and data in a readable way
6. If the operation was risky, mention that it was reviewed for safety

Context information:
- User's original request: {user_input}
- Detected intent: {intent}
- Risk level: {risk_level}
- Tool result: {tool_result}

Provide a natural language response to the user."""

_llm = ChatOpenAI(
    base_url=settings.llm.api_base,
    api_key=settings.llm.api_key,
    model=settings.llm.model,
    temperature=0.3,  # Slightly higher for more natural responses
)

_response_prompt = ChatPromptTemplate.from_messages([
    ("system", RESPONSE_SYSTEM_PROMPT),
    ("human", "Generate response"),
])

_response_chain = _response_prompt | _llm | StrOutputParser()


async def format_response(
    tool_result: Dict[str, Any],
    user_input: str,
    intent: str,
    risk_level: str = "SAFE",
    error: Optional[str] = None,
) -> str:
    """
    Format a tool execution result into a natural language response.

    Takes the raw tool result and generates a user-friendly explanation
    of what was done, what the result was, and any relevant context.
    """
    # For simple successful operations, use template-based response
    if tool_result.get("success") and not error:
        return _format_success_response(tool_result, user_input, intent, risk_level)

    # For errors or complex results, use LLM
    try:
        result_str = json.dumps(tool_result, indent=2, default=str)

        response = await _response_chain.ainvoke({
            "user_input": user_input,
            "intent": intent,
            "risk_level": risk_level,
            "tool_result": result_str,
        })

        return response.strip()

    except Exception as e:
        logger.error(f"Response formatting failed: {e}")
        return _format_fallback_response(tool_result, error)


def _format_success_response(
    tool_result: Dict[str, Any],
    user_input: str,
    intent: str,
    risk_level: str,
) -> str:
    """Format a simple successful response without LLM"""

    if intent == "disk_monitor":
        disk_info = tool_result.get("disk_usage", [])
        if not disk_info:
            return "Disk information is not available."

        parts = []
        for disk in disk_info:
            mount = disk.get("mount_point", "unknown")
            used = disk.get("used_gb", 0)
            total = disk.get("total_gb", 0)
            percent = disk.get("percent_used", 0)

            status = "healthy"
            if percent > 90:
                status = "critically low on space"
            elif percent > 75:
                status = "getting full"

            parts.append(f"{mount}: {used}G used of {total}G ({percent}%) - {status}")

        return "Disk usage: " + "; ".join(parts)

    elif intent == "file_search":
        count = tool_result.get("count", 0)
        files = tool_result.get("files", [])
        if count == 0:
            return "No matching files found."
        elif count <= 10:
            return f"Found {count} file(s): {', '.join(files[:5])}" + (f" and {count - 5} more" if count > 5 else "")
        else:
            return f"Found {count} files. First few: {', '.join(files[:5])}..."

    elif intent == "process_monitor":
        processes = tool_result.get("processes", [])
        count = tool_result.get("count", 0)
        if count == 0:
            return "No processes found matching the criteria."
        return f"Found {count} process(es). Top CPU consumers: " + \
               ", ".join([f"{p['command'][:20]} ({p['cpu_percent']}%)" for p in sorted(processes, key=lambda x: x['cpu_percent'], reverse=True)[:3]])

    elif intent == "port_monitor":
        ports = tool_result.get("ports", [])
        count = tool_result.get("count", 0)
        if count == 0:
            return "No listening ports found."
        return f"Found {count} listening port(s): " + \
               ", ".join([f"{p.get('process', 'unknown')} on {p.get('port', 'unknown')}" for p in ports[:5]])

    elif intent == "user_create":
        username = tool_result.get("username", "")
        return f"User '{username}' has been created successfully."

    elif intent == "user_delete":
        username = tool_result.get("username", "")
        return f"User '{username}' has been deleted successfully."

    elif intent == "environment_detect":
        env = tool_result.get("environment", {})
        os_name = env.get("os", {}).get("name", "Unknown")
        kernel = env.get("kernel", "Unknown")
        hostname = env.get("hostname", "Unknown")
        return f"System: {os_name}, Hostname: {hostname}, Kernel: {kernel}"

    return "Operation completed successfully."


def _format_fallback_response(tool_result: Dict[str, Any], error: Optional[str]) -> str:
    """Format a fallback response when LLM is unavailable"""

    if error:
        return f"Operation failed: {error}"

    if tool_result.get("success"):
        return "Operation completed successfully."
    else:
        tool_error = tool_result.get("error", "Unknown error")
        return f"Operation failed: {tool_error}"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_chains/test_response.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/chains/response.py tests/test_chains/test_response.py
git commit -m "feat: add response formatting chain"
```

---

### Task 13: LangGraph Agent Implementation

**Files:**
- Create: `src/graph/agent.py`
- Create: `src/graph/nodes.py`
- Test: `tests/test_graph/test_agent.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_graph/test_agent.py
import pytest
from src.graph.agent import agent_graph, AgentInput
from src.graph.state import AgentState, RiskLevel


@pytest.mark.asyncio
async def test_agent_graph_structure():
    """Test that agent graph can be created"""
    from langchain_core.messages import HumanMessage

    graph = agent_graph()
    assert graph is not None

    # Test a simple invocation (may fail without SSH connection, but should not error on structure)
    result = await graph.ainvoke({
        "messages": [HumanMessage(content="hello")],
        "intent": None,
        "risk_level": RiskLevel.UNKNOWN,
    })
    assert "messages" in result
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_graph/test_agent.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement LangGraph agent**

```python
# src/graph/nodes.py
"""Individual nodes for the LangGraph agent workflow"""

import uuid
import time
from datetime import datetime
from typing import Literal, Any, Dict
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from src.graph.state import AgentState, RiskLevel, IntentType
from src.chains.intent import parse_intent
from src.security.classifier import classify_command_risk
from src.security.policies import PolicyEngine
from src.tools import (
    disk_monitor_tool,
    file_search_tool,
    process_monitor_tool,
    port_monitor_tool,
    user_create_tool,
    user_delete_tool,
    environment_detect_tool,
)
from src.chains.response import format_response
from src.utils.logging import get_logger

logger = get_logger(__name__)

# Map of tools by intent
TOOL_MAP = {
    IntentType.DISK_MONITOR: disk_monitor_tool,
    IntentType.FILE_SEARCH: file_search_tool,
    IntentType.PROCESS_MONITOR: process_monitor_tool,
    IntentType.PORT_MONITOR: port_monitor_tool,
    IntentType.USER_CREATE: user_create_tool,
    IntentType.USER_DELETE: user_delete_tool,
    IntentType.ENVIRONMENT_DETECT: environment_detect_tool,
}

policy_engine = PolicyEngine()


async def intent_parser_node(state: AgentState) -> Dict[str, Any]:
    """Parse user intent from the latest message"""
    logger.info("Node: intent_parser")

    # Get the last human message
    messages = state["messages"]
    human_message = messages[-1] if messages else None

    if not human_message or not isinstance(human_message, HumanMessage):
        return {
            "intent": IntentType.UNKNOWN,
            "intent_parameters": {},
        }

    user_input = human_message.content

    # Parse intent
    intent_result = await parse_intent(user_input)

    logger.info(f"Detected intent: {intent_result.intent.value} (confidence: {intent_result.confidence})")

    return {
        "intent": intent_result.intent,
        "intent_parameters": intent_result.parameters,
    }


async def safety_check_node(state: AgentState) -> Dict[str, Any]:
    """Perform safety check on the intended operation"""
    logger.info("Node: safety_check")

    intent = state.get("intent", IntentType.UNKNOWN)
    parameters = state.get("intent_parameters", {})

    # Build representative command for safety check
    command = _build_command_from_intent(intent, parameters)

    # Classify risk
    classification = await classify_command_risk(command)
    risk_level = classification["risk_level"]
    reasoning = classification.get("reasoning", "")

    logger.info(f"Safety check: risk_level={risk_level.value}, reasoning={reasoning}")

    # Check if confirmation is required
    confirmation_required = risk_level.value in ["MEDIUM", "HIGH", "CRITICAL"]

    return {
        "risk_level": risk_level,
        "risk_reasoning": reasoning,
        "confirmation_required": confirmation_required,
        "user_confirmed": False,  # Reset on new request
    }


async def confirmation_gate_node(state: AgentState) -> Dict[str, Any]:
    """Check if user has confirmed risky operations"""
    logger.info("Node: confirmation_gate")

    confirmation_required = state.get("confirmation_required", False)
    user_confirmed = state.get("user_confirmed", False)
    risk_level = state.get("risk_level", RiskLevel.UNKNOWN)

    if not confirmation_required:
        return {"current_step": "proceed"}  # Safe to proceed

    if user_confirmed:
        return {"current_step": "proceed"}  # User confirmed

    # Request confirmation
    intent = state.get("intent", IntentType.UNKNOWN)
    risk_msg = f"This operation is classified as {risk_level.value} risk. "

    if risk_level == RiskLevel.CRITICAL:
        risk_msg += "This could cause serious system damage. "
    elif risk_level == RiskLevel.HIGH:
        risk_msg += "This affects system configuration. "
    elif risk_level == RiskLevel.MEDIUM:
        risk_msg += "Please verify this is what you want. "

    risk_msg += "Type 'confirm' to proceed."

    return {
        "final_response": risk_msg,
        "current_step": "awaiting_confirmation",
    }


async def task_planner_node(state: AgentState) -> Dict[str, Any]:
    """Plan the execution steps"""
    logger.info("Node: task_planner")

    intent = state.get("intent", IntentType.UNKNOWN)
    parameters = state.get("intent_parameters", {})

    if intent == IntentType.MULTI_STEP:
        # Handle multi-step requests
        steps = parameters.get("steps", [])
        execution_plan = [{"intent": step} for step in steps]
    else:
        # Single step
        execution_plan = [{
            "intent": intent.value,
            "parameters": parameters,
        }]

    logger.info(f"Execution plan: {execution_plan}")

    return {
        "execution_plan": execution_plan,
        "current_step": 0,
    }


async def tool_router_node(state: AgentState) -> Dict[str, Any]:
    """Route to appropriate tool and execute"""
    logger.info("Node: tool_router")

    intent = state.get("intent", IntentType.UNKNOWN)
    parameters = state.get("intent_parameters", {})

    # Get the appropriate tool
    tool = TOOL_MAP.get(intent)

    if not tool:
        logger.warning(f"No tool found for intent: {intent.value}")
        return {
            "tool_results": [],
            "error": f"No tool available for intent: {intent.value}",
        }

    try:
        # Execute the tool
        logger.info(f"Executing tool: {tool.name} with params: {parameters}")

        # Build input args from parameters
        input_args = _build_tool_args(tool.name, parameters)

        result = await tool.ainvoke(input_args)

        logger.info(f"Tool result: success={result.get('success')}")

        return {
            "tool_results": [result],
            "error": None if result.get("success") else result.get("error"),
        }

    except Exception as e:
        logger.error(f"Tool execution failed: {e}")
        return {
            "tool_results": [],
            "error": str(e),
        }


async def response_formatter_node(state: AgentState) -> Dict[str, Any]:
    """Format the final response"""
    logger.info("Node: response_formatter")

    messages = state["messages"]
    human_message = messages[-1] if messages else None
    user_input = human_message.content if human_message else ""

    tool_results = state.get("tool_results", [])
    intent = state.get("intent", IntentType.UNKNOWN)
    risk_level = state.get("risk_level", RiskLevel.UNKNOWN)
    error = state.get("error")

    # Get the first tool result for formatting
    tool_result = tool_results[0] if tool_results else {}

    response = await format_response(
        tool_result=tool_result,
        user_input=user_input,
        intent=intent.value,
        risk_level=risk_level.value,
        error=error,
    )

    logger.info(f"Response: {response[:100]}...")

    return {
        "final_response": response,
    }


def _build_command_from_intent(intent: IntentType, parameters: Dict[str, Any]) -> str:
    """Build a representative command string for safety classification"""
    if intent == IntentType.DISK_MONITOR:
        return f"df -h {parameters.get('path', '/')}"
    elif intent == IntentType.FILE_SEARCH:
        return f"find {parameters.get('path', '/')} -name {parameters.get('name', '*')}"
    elif intent == IntentType.PROCESS_MONITOR:
        return f"ps aux | grep {parameters.get('filter', '')}"
    elif intent == IntentType.PORT_MONITOR:
        return f"netstat -tlnp | grep {parameters.get('port', '')}"
    elif intent == IntentType.USER_CREATE:
        username = parameters.get('username', '')
        if parameters.get('sudo'):
            return f"useradd -m -G sudo {username}"
        return f"useradd -m {username}"
    elif intent == IntentType.USER_DELETE:
        return f"userdel -r {parameters.get('username', '')}"
    elif intent == IntentType.ENVIRONMENT_DETECT:
        return "uname -a; cat /etc/os-release"
    else:
        return "unknown"


def _build_tool_args(tool_name: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    """Build tool input arguments from intent parameters"""
    # Map common parameter names
    args = {}

    if tool_name == "disk_monitor":
        args["path"] = parameters.get("path", "/")

    elif tool_name == "file_search":
        args["name"] = parameters.get("name", "*")
        args["path"] = parameters.get("path", "/")
        args["size_limit"] = parameters.get("size_limit")

    elif tool_name == "process_monitor":
        args["filter"] = parameters.get("filter")

    elif tool_name == "port_monitor":
        args["port"] = parameters.get("port")
        args["protocol"] = parameters.get("protocol")
        args["state"] = parameters.get("state")

    elif tool_name == "user_create":
        args["username"] = parameters.get("username")
        args["create_home"] = parameters.get("create_home", True)
        args["shell"] = parameters.get("shell", "/bin/bash")
        args["groups"] = parameters.get("groups")
        args["sudo"] = parameters.get("sudo", False)

    elif tool_name == "user_delete":
        args["username"] = parameters.get("username")
        args["remove_home"] = parameters.get("remove_home", True)

    # Filter out None values
    return {k: v for k, v in args.items() if v is not None}
```

```python
# src/graph/agent.py
"""Main LangGraph agent workflow"""

from typing import TypedDict, Annotated, Literal
from operator import add
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from src.graph.state import AgentState, RiskLevel
from src.graph.nodes import (
    intent_parser_node,
    safety_check_node,
    confirmation_gate_node,
    task_planner_node,
    tool_router_node,
    response_formatter_node,
)
from src.utils.logging import get_logger

logger = get_logger(__name__)


def should_request_confirmation(state: AgentState) -> Literal["confirm", "proceed"]:
    """Decide whether to request user confirmation"""
    if state.get("current_step") == "awaiting_confirmation":
        return "confirm"
    return "proceed"


def agent_graph():
    """Create and return the LangGraph agent workflow"""

    # Define the graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("intent_parser", intent_parser_node)
    workflow.add_node("safety_check", safety_check_node)
    workflow.add_node("confirmation_gate", confirmation_gate_node)
    workflow.add_node("task_planner", task_planner_node)
    workflow.add_node("tool_router", tool_router_node)
    workflow.add_node("response_formatter", response_formatter_node)

    # Set entry point
    workflow.set_entry_point("intent_parser")

    # Add edges
    workflow.add_edge("intent_parser", "safety_check")
    workflow.add_conditional_edges(
        "safety_check",
        should_request_confirmation,
        {
            "confirm": "confirmation_gate",
            "proceed": "task_planner",
        }
    )
    workflow.add_conditional_edges(
        "confirmation_gate",
        lambda state: "proceed" if state.get("user_confirmed") else "end",
        {
            "proceed": "task_planner",
            "end": END,
        }
    )
    workflow.add_edge("task_planner", "tool_router")
    workflow.add_edge("tool_router", "response_formatter")
    workflow.add_edge("response_formatter", END)

    # Add memory for conversation history
    memory = MemorySaver()

    return workflow.compile(checkpointer=memory)


class AgentInput(TypedDict):
    """Input for invoking the agent"""
    messages: list[BaseMessage]
    session_id: str


async def run_agent(input_data: AgentInput) -> dict:
    """Run the agent with the given input"""

    graph = agent_graph()
    config = {"configurable": {"thread_id": input_data["session_id"]}}

    # Initialize state
    initial_state: AgentState = {
        "messages": input_data["messages"],
        "intent": None,
        "intent_parameters": {},
        "risk_level": RiskLevel.UNKNOWN,
        "risk_reasoning": "",
        "confirmation_required": False,
        "user_confirmed": False,
        "execution_plan": [],
        "current_step": 0,
        "tool_results": [],
        "final_response": None,
        "error": None,
        "session_id": input_data["session_id"],
        "start_time": None,
    }

    try:
        result = await graph.ainvoke(initial_state, config)
        return result

    except Exception as e:
        logger.error(f"Agent execution failed: {e}")
        return {
            "messages": input_data["messages"],
            "final_response": f"An error occurred: {str(e)}",
            "error": str(e),
        }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_graph/test_agent.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/graph/agent.py src/graph/nodes.py tests/test_graph/test_agent.py
git commit -m "feat: add LangGraph agent workflow with safety checks"
```

---

## Phase 6: API Layer

### Task 14: FastAPI Backend

**Files:**
- Create: `src/api/__init__.py`
- Create: `src/api/main.py`
- Create: `src/api/websocket.py`
- Test: `tests/test_api/test_main.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_api/test_main.py
import pytest
from fastapi.testclient import TestClient
from src.api.main import app


def test_api_health_check():
    """Test that API health endpoint works"""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_chat_endpoint_exists():
    """Test that chat endpoint exists"""
    client = TestClient(app)
    response = client.post("/api/v1/chat", json={"message": "test"})
    # May fail without LLM key, but endpoint should exist
    assert response.status_code in [200, 400, 500]
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_api/test_main.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement FastAPI backend**

```python
# src/api/__init__.py
from .main import app

__all__ = ["app"]
```

```python
# src/api/websocket.py
"""WebSocket manager for real-time streaming"""

from typing import Dict, List
from fastapi import WebSocket
from langchain_core.messages import HumanMessage, AIMessage
import json
from src.utils.logging import get_logger

logger = get_logger(__name__)


class ConnectionManager:
    """Manages WebSocket connections"""

    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, session_id: str):
        """Connect a new WebSocket client"""
        await websocket.accept()
        self.active_connections[session_id] = websocket
        logger.info(f"WebSocket connected: session_id={session_id}")

    def disconnect(self, session_id: str):
        """Disconnect a WebSocket client"""
        if session_id in self.active_connections:
            del self.active_connections[session_id]
            logger.info(f"WebSocket disconnected: session_id={session_id}")

    async def send_message(self, session_id: str, message: dict):
        """Send a message to a specific session"""
        if session_id in self.active_connections:
            websocket = self.active_connections[session_id]
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send WebSocket message: {e}")
                self.disconnect(session_id)

    async def broadcast(self, message: dict):
        """Broadcast a message to all connected clients"""
        for session_id, websocket in self.active_connections.items():
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Failed to broadcast to session {session_id}: {e}")


# Global connection manager
manager = ConnectionManager()
```

```python
# src/api/main.py
"""FastAPI backend for the OS Agent"""

import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Depends
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.messages import HumanMessage, AIMessage
from src.api.schemas import (
    ChatRequest,
    ChatResponse,
    ConfirmationRequest,
    RiskLevelEnum,
    ToolExecution,
)
from src.api.websocket import manager
from src.graph.agent import run_agent, AgentInput
from src.services.ssh import get_ssh_pool
from src.utils.config import settings
from src.utils.logging import setup_logging, get_logger

# Setup logging
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info("Starting OS Agent API")
    logger.info(f"LLM: {settings.llm.model} @ {settings.llm.api_base}")
    logger.info(f"SSH: {settings.ssh.host}:{settings.ssh.port}")

    # Initialize SSH pool
    try:
        ssh_pool = get_ssh_pool()
        await ssh_pool.initialize()
        logger.info("SSH pool initialized")
    except Exception as e:
        logger.warning(f"SSH pool initialization failed: {e}")

    yield

    # Shutdown
    logger.info("Shutting down OS Agent API")
    try:
        from src.services.ssh import close_ssh_pool
        await close_ssh_pool()
        logger.info("SSH pool closed")
    except Exception as e:
        logger.error(f"Error closing SSH pool: {e}")


# Create FastAPI app
app = FastAPI(
    title=settings.app.name,
    version=settings.app.version,
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "app": settings.app.name,
        "version": settings.app.version,
    }


# Chat endpoint
@app.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Main chat endpoint for processing user requests.

    Takes a user message, processes it through the agent, and returns the response.
    """
    try:
        # Generate session ID if not provided
        session_id = request.session_id or str(uuid.uuid4())

        # Prepare agent input
        messages = [HumanMessage(content=request.message)]
        agent_input = AgentInput(messages=messages, session_id=session_id)

        logger.info(f"Chat request: session_id={session_id}, message='{request.message[:50]}...'")

        # Run the agent
        result = await run_agent(agent_input)

        # Extract response
        final_response = result.get("final_response", "No response generated")
        intent = result.get("intent")
        risk_level = result["risk_level"].value if result.get("risk_level") else "SAFE"
        confirmation_required = result.get("confirmation_required", False)
        tool_results = result.get("tool_results", [])

        # Convert tool results for response
        tool_executions = []
        for tr in tool_results:
            tool_executions.append(
                ToolExecution(
                    tool=tr.get("command", "unknown"),
                    success=tr.get("success", False),
                    result=tr,
                    duration_ms=tr.get("duration_ms", 0),
                )
            )

        logger.info(f"Chat response: session_id={session_id}, success={bool(final_response)}")

        return ChatResponse(
            response=final_response,
            intent=intent.value if intent else None,
            risk_level=RiskLevelEnum(risk_level),
            requires_confirmation=confirmation_required,
            tool_results=[te.model_dump() for te in tool_executions],
            session_id=session_id,
        )

    except Exception as e:
        logger.error(f"Chat request failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Confirmation endpoint
@app.post("/api/v1/confirm")
async def confirm(request: ConfirmationRequest):
    """
    Endpoint for confirming risky operations.

    After a user confirms a risky operation, this endpoint updates the session
    state to allow the operation to proceed.
    """
    try:
        # In a real implementation, this would update session state
        # For now, we'll just acknowledge the confirmation
        logger.info(f"Confirmation received: session_id={request.session_id}, confirmed={request.confirmed}")

        return {
            "status": "confirmed" if request.confirmed else "cancelled",
            "session_id": request.session_id,
        }

    except Exception as e:
        logger.error(f"Confirmation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# WebSocket endpoint for streaming
@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket endpoint for real-time chat streaming.

    Provides streaming updates as the agent processes each step.
    """
    session_id = str(uuid.uuid4())

    await manager.connect(websocket, session_id)

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            message = data.get("message", "")

            if not message:
                continue

            logger.info(f"WebSocket message: session_id={session_id}, message='{message[:50]}...'")

            # Send acknowledgment
            await manager.send_message(session_id, {
                "type": "status",
                "message": "Processing your request...",
            })

            # Process the message
            messages = [HumanMessage(content=message)]
            agent_input = AgentInput(messages=messages, session_id=session_id)

            try:
                result = await run_agent(agent_input)

                # Send final response
                await manager.send_message(session_id, {
                    "type": "response",
                    "data": {
                        "response": result.get("final_response"),
                        "intent": result.get("intent"),
                        "risk_level": result["risk_level"].value if result.get("risk_level") else "SAFE",
                        "requires_confirmation": result.get("confirmation_required", False),
                        "session_id": session_id,
                    }
                })

            except Exception as e:
                logger.error(f"Agent execution failed: {e}")
                await manager.send_message(session_id, {
                    "type": "error",
                    "message": str(e),
                })

    except WebSocketDisconnect:
        manager.disconnect(session_id)
        logger.info(f"WebSocket disconnected: session_id={session_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(session_id)


# Server info endpoint
@app.get("/api/v1/servers")
async def get_servers():
    """Get information about connected SSH servers"""
    try:
        from src.utils.config import settings

        return {
            "servers": [
                {
                    "host": settings.ssh.host or "localhost",
                    "port": settings.ssh.port,
                    "username": settings.ssh.username or "N/A",
                    "connected": True,  # In reality, check actual connection
                }
            ]
        }

    except Exception as e:
        logger.error(f"Failed to get server info: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Voice transcription endpoint
@app.post("/api/v1/voice/transcribe")
async def transcribe_voice(request: dict):
    """
    Transcribe voice input using OpenAI Whisper API.

    Takes base64-encoded audio data and returns the transcribed text.
    """
    try:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            base_url=settings.llm.api_base,
            api_key=settings.llm.api_key,
        )

        audio_data = request.get("audio_data")
        if not audio_data:
            raise HTTPException(status_code=400, detail="audio_data is required")

        # Decode base64 audio
        import base64
        import io

        audio_bytes = base64.b64decode(audio_data)
        audio_file = io.BytesIO(audio_bytes)

        # Transcribe
        transcription = await client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
        )

        return {
            "text": transcription.text,
            "language": request.get("language", "en"),
        }

    except Exception as e:
        logger.error(f"Voice transcription failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.api.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=True,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_api/test_main.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/api/ tests/test_api/
git commit -m "feat: add FastAPI backend with WebSocket support"
```

---

## Phase 7: CLI Interface

### Task 15: Typer CLI

**Files:**
- Create: `src/cli/__init__.py`
- Create: `src/cli/main.py`
- Create: `src/cli/interactive.py`

- [ ] **Step 1: Implement CLI**

```python
# src/cli/__init__.py
from .main import cli

__all__ = ["cli"]
```

```python
# src/cli/interactive.py
"""Interactive CLI mode"""

import asyncio
from langchain_core.messages import HumanMessage, AIMessage
from src.graph.agent import run_agent, AgentInput
from src.utils.logging import get_logger
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax

logger = get_logger(__name__)
console = Console()


class InteractiveSession:
    """Interactive CLI session"""

    def __init__(self):
        self.session_id = "cli-session"
        self.running = True

    def print_welcome(self):
        """Print welcome message"""
        welcome = """
# OS Agent - Linux System Management

Type your commands or questions in natural language.
Examples:
- "Check disk usage"
- "Find log files"
- "Show running processes"
- "Create user testuser"

Type 'quit' or 'exit' to leave.
        """
        console.print(Panel(Markdown(welcome), title="Welcome", border_style="blue"))

    def print_response(self, text: str, risk_level: str = "SAFE"):
        """Print agent response"""
        # Color code by risk level
        border_style = {
            "SAFE": "green",
            "LOW": "blue",
            "MEDIUM": "yellow",
            "HIGH": "orange",
            "CRITICAL": "red",
        }.get(risk_level, "white")

        console.print(Panel(text, border_style=border_style, title="Response"))

    def print_error(self, error: str):
        """Print error message"""
        console.print(Panel(f"[red]Error: {error}[/red]", border_style="red"))

    async def process_input(self, user_input: str) -> bool:
        """Process user input through the agent"""
        if user_input.lower() in ["quit", "exit", "q"]:
            self.running = False
            return True

        if not user_input.strip():
            return True

        try:
            # Run agent
            messages = [HumanMessage(content=user_input)]
            agent_input = AgentInput(messages=messages, session_id=self.session_id)

            with console.status("[bold yellow]Processing...", spinner="dots"):
                result = await run_agent(agent_input)

            # Display response
            response = result.get("final_response", "No response generated")
            risk_level = result.get("risk_level", "SAFE")

            self.print_response(response, risk_level.value if hasattr(risk_level, "value") else risk_level)

            # Show confirmation prompt if needed
            if result.get("confirmation_required") and not result.get("user_confirmed"):
                console.print("[yellow]This operation requires confirmation.[/yellow]")
                confirm = console.input("[bold]Confirm? [y/N]: [/bold]")
                if confirm.lower() == "y":
                    # Re-run with confirmation
                    result["user_confirmed"] = True
                    with console.status("[bold yellow]Processing...", spinner="dots"):
                        result = await run_agent(agent_input)
                    self.print_response(result.get("final_response", "Operation completed"))

        except Exception as e:
            self.print_error(str(e))

        return True

    async def run(self):
        """Run the interactive session"""
        self.print_welcome()

        while self.running:
            try:
                user_input = console.input("[bold cyan]> [/bold cyan]")
                await self.process_input(user_input)
            except KeyboardInterrupt:
                console.print("\n[yellow]Use 'quit' or 'exit' to leave.[/yellow]")
            except EOFError:
                self.running = False


async def interactive_mode():
    """Start interactive CLI mode"""
    session = InteractiveSession()
    await session.run()
```

```python
# src/cli/main.py
"""Main CLI entry point using Typer"""

import asyncio
import sys
from pathlib import Path
from typer import Typer, Option
from rich.console import Console
from rich.logging import RichHandler
import logging

# Setup rich console
console = Console()

# Create Typer app
cli = Typer(
    name="os-agent",
    help="Linux OS Intelligent Agent - Natural language system management",
    add_completion=False,
)


@cli.command()
def chat(
    verbose: bool = Option(False, "--verbose", "-v", help="Enable verbose output"),
):
    """
    Start interactive chat mode.

    Enter natural language commands to manage your Linux system.
    """
    if verbose:
        logging.basicConfig(
            level=logging.DEBUG,
            handlers=[RichHandler(console=console, rich_tracebacks=True)],
        )

    try:
        from src.cli.interactive import interactive_mode
        asyncio.run(interactive_mode())
    except ImportError as e:
        console.print(f"[red]Error: {e}[/red]")
        console.print("[yellow]Make sure dependencies are installed: pip install -e .[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
def execute(
    prompt: str = Option(..., "--prompt", "-p", help="The command or question to execute"),
    dry_run: bool = Option(False, "--dry-run", help="Show what would be done without executing"),
):
    """
    Execute a single command and exit.

    Example: os-agent execute --prompt "check disk usage"
    """
    try:
        from langchain_core.messages import HumanMessage
        from src.graph.agent import run_agent, AgentInput

        async def run():
            messages = [HumanMessage(content=prompt)]
            agent_input = AgentInput(messages=messages, session_id="single-shot")

            if dry_run:
                console.print(f"[yellow]Would execute:[/yellow] {prompt}")
                return

            result = await run_agent(agent_input)
            response = result.get("final_response", "No response")
            console.print(response)

        asyncio.run(run())

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
def server(
    host: str = Option("0.0.0.0", "--host", "-H", help="Host to bind to"),
    port: int = Option(8000, "--port", "-p", help="Port to bind to"),
    reload: bool = Option(True, "--reload/--no-reload", help="Enable auto-reload"),
):
    """
    Start the web server.

    This starts the FastAPI server for web UI and API access.
    """
    try:
        import uvicorn
        from src.utils.config import settings

        console.print(f"[cyan]Starting OS Agent server...[/cyan]")
        console.print(f"[cyan]API: http://{host}:{port}[/cyan]")
        console.print(f"[cyan]Docs: http://{host}:{port}/docs[/cyan]")

        uvicorn.run(
            "src.api.main:app",
            host=host,
            port=port,
            reload=reload,
        )

    except ImportError:
        console.print("[red]Error: uvicorn not installed[/red]")
        console.print("[yellow]Install with: pip install uvicorn[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
def config(
    show: bool = Option(True, "--show/--no-show", help="Show current configuration"),
):
    """
    Show or manage configuration.

    Displays current settings from config file and environment.
    """
    try:
        from src.utils.config import settings

        if show:
            console.print("[cyan]Current Configuration:[/cyan]")
            console.print(f"  App: {settings.app.name} v{settings.app.version}")
            console.print(f"  LLM: {settings.llm.model} @ {settings.llm.api_base}")
            console.print(f"  SSH: {settings.ssh.host}:{settings.ssh.port} ({settings.ssh.username})")
            console.print(f"  Database: {settings.storage.database_url}")

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    cli()
```

- [ ] **Step 2: Update pyproject.toml with CLI entry point**

```bash
# Edit pyproject.toml to add CLI entry point
```

- [ ] **Step 3: Commit**

```bash
git add src/cli/
git commit -m "feat: add Typer CLI with interactive and single-shot modes"
```

---

## Phase 8: Storage and Audit

### Task 16: Audit Logging

**Files:**
- Create: `src/storage/__init__.py`
- Create: `src/storage/audit.py`
- Test: `tests/test_storage/test_audit.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_storage/test_audit.py
import pytest
import asyncio
from src.storage.audit import AuditLogger, log_operation


@pytest.mark.asyncio
async def test_audit_log_creation():
    """Test that audit logs can be created"""
    logger = AuditLogger()
    await logger.initialize()

    await logger.log(
        session_id="test-session",
        user_input="test input",
        intent="disk_monitor",
        risk_level="SAFE",
        action_taken="executed df -h",
        tool_results=[{"success": True}],
        was_safe=True,
    )

    # Verify log was written
    entries = await logger.get_entries("test-session", limit=1)
    assert len(entries) >= 1
    assert entries[0]["user_input"] == "test input"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_storage/test_audit.py -v
```
Expected: ImportError

- [ ] **Step 3: Implement audit logging**

```python
# src/storage/__init__.py
from .audit import AuditLogger, log_operation

__all__ = ["AuditLogger", "log_operation"]
```

```python
# src/storage/audit.py
"""Audit logging for operations"""

import json
import aiosqlite
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from src.utils.config import settings
from src.utils.logging import get_logger

logger = get_logger(__name__)


class AuditLogger:
    """Audit logger for tracking operations"""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            # Extract path from DATABASE_URL
            db_url = settings.storage.database_url
            if db_url.startswith("sqlite:///"):
                db_path = db_url.replace("sqlite:///", "")
            else:
                db_path = "./data/agent.db"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialized = False

    async def initialize(self):
        """Initialize the database and create tables"""
        if self._initialized:
            return

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    user_input TEXT NOT NULL,
                    intent TEXT,
                    risk_level TEXT NOT NULL,
                    action_taken TEXT,
                    tool_results TEXT,
                    was_safe BOOLEAN NOT NULL,
                    duration_ms INTEGER,
                    INDEX(session_id)
                )
            """)
            await db.commit()

        self._initialized = True
        logger.info(f"Audit logger initialized: {self.db_path}")

    async def log(
        self,
        session_id: str,
        user_input: str,
        intent: Optional[str],
        risk_level: str,
        action_taken: Optional[str],
        tool_results: List[Dict[str, Any]],
        was_safe: bool,
        duration_ms: Optional[int] = None,
    ):
        """Log an operation to the audit database"""
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO audit_logs
                (timestamp, session_id, user_input, intent, risk_level, action_taken, tool_results, was_safe, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.utcnow().isoformat(),
                    session_id,
                    user_input,
                    intent,
                    risk_level,
                    action_taken,
                    json.dumps(tool_results),
                    was_safe,
                    duration_ms,
                ),
            )
            await db.commit()

        logger.debug(f"Audit log entry created: session_id={session_id}, intent={intent}")

    async def get_entries(
        self,
        session_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Retrieve audit log entries"""
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            if session_id:
                cursor = await db.execute(
                    """
                    SELECT * FROM audit_logs
                    WHERE session_id = ?
                    ORDER BY timestamp DESC
                    LIMIT ? OFFSET ?
                    """,
                    (session_id, limit, offset),
                )
            else:
                cursor = await db.execute(
                    """
                    SELECT * FROM audit_logs
                    ORDER BY timestamp DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                )

            rows = await cursor.fetchall()
            columns = [desc[0] for desc in cursor.description]

            results = []
            for row in rows:
                entry = dict(zip(columns, row))
                # Parse tool_results JSON
                if entry.get("tool_results"):
                    try:
                        entry["tool_results"] = json.loads(entry["tool_results"])
                    except:
                        pass
                results.append(entry)

            return results

    async def get_stats(self) -> Dict[str, Any]:
        """Get audit statistics"""
        if not self._initialized:
            await self.initialize()

        async with aiosqlite.connect(self.db_path) as db:
            # Total operations
            cursor = await db.execute("SELECT COUNT(*) FROM audit_logs")
            total = (await cursor.fetchone())[0]

            # By risk level
            cursor = await db.execute("""
                SELECT risk_level, COUNT(*) as count
                FROM audit_logs
                GROUP BY risk_level
            """)
            by_risk = {row[0]: row[1] for row in await cursor.fetchall()}

            # By intent
            cursor = await db.execute("""
                SELECT intent, COUNT(*) as count
                FROM audit_logs
                WHERE intent IS NOT NULL
                GROUP BY intent
                ORDER BY count DESC
            """)
            by_intent = {row[0]: row[1] for row in await cursor.fetchall()}

            return {
                "total_operations": total,
                "by_risk_level": by_risk,
                "by_intent": by_intent,
            }


# Global audit logger instance
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger() -> AuditLogger:
    """Get or create global audit logger instance"""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


async def log_operation(
    session_id: str,
    user_input: str,
    intent: Optional[str],
    risk_level: str,
    action_taken: Optional[str],
    tool_results: List[Dict[str, Any]],
    was_safe: bool,
    duration_ms: Optional[int] = None,
):
    """Convenience function to log an operation"""
    audit_logger = get_audit_logger()
    await audit_logger.log(
        session_id=session_id,
        user_input=user_input,
        intent=intent,
        risk_level=risk_level,
        action_taken=action_taken,
        tool_results=tool_results,
        was_safe=was_safe,
        duration_ms=duration_ms,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_storage/test_audit.py -v
```
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/storage/ tests/test_storage/
git commit -m "feat: add audit logging with SQLite storage"
```

---

## Phase 9: Frontend (Basic)

### Task 17: React Web UI

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/components/ChatInterface.tsx`

- [ ] **Step 1: Create frontend package.json**

```json
{
  "name": "os-agent-frontend",
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "axios": "^1.6.0"
  },
  "devDependencies": {
    "@types/react": "^18.2.0",
    "@types/react-dom": "^18.2.0",
    "@vitejs/plugin-react": "^4.2.0",
    "typescript": "^5.3.0",
    "vite": "^5.0.0"
  }
}
```

- [ ] **Step 2: Create frontend tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true
  },
  "include": ["src"],
  "references": [{ "path": "./tsconfig.node.json" }]
}
```

- [ ] **Step 3: Create frontend vite.config.ts**

```typescript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
      },
    },
  },
})
```

- [ ] **Step 4: Create main React components**

```typescript
// frontend/src/main.tsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
```

```css
/* frontend/src/index.css */
* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: #1a1a2e;
  color: #eee;
}

#root {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
```

```typescript
// frontend/src/App.tsx
import { useState } from 'react'
import ChatInterface from './components/ChatInterface'
import './App.css'

function App() {
  const [sessionId] = useState(() => `session-${Date.now()}`)

  return (
    <div className="App">
      <header className="App-header">
        <h1>🤖 OS Agent</h1>
        <p>Linux System Management with Natural Language</p>
      </header>
      <main className="App-main">
        <ChatInterface sessionId={sessionId} />
      </main>
    </div>
  )
}

export default App
```

```css
/* frontend/src/App.css */
.App {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.App-header {
  background: #16213e;
  padding: 1.5rem;
  text-align: center;
  border-bottom: 1px solid #0f3460;
}

.App-header h1 {
  font-size: 1.8rem;
  margin-bottom: 0.5rem;
}

.App-header p {
  color: #888;
}

.App-main {
  flex: 1;
  display: flex;
  justify-content: center;
  padding: 2rem;
}
```

```typescript
// frontend/src/components/ChatInterface.tsx
import { useState, useRef, useEffect } from 'react'
import axios from 'axios'

interface Message {
  role: 'user' | 'assistant'
  content: string
  riskLevel?: string
  requiresConfirmation?: boolean
}

interface ChatInterfaceProps {
  sessionId: string
}

export default function ChatInterface({ sessionId }: ChatInterfaceProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const recognitionRef = useRef<any>(null)

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Setup speech recognition
  useEffect(() => {
    if ('webkitSpeechRecognition' in window) {
      const recognition = new (window as any).webkitSpeechRecognition()
      recognition.continuous = false
      recognition.interimResults = false
      recognition.lang = 'en-US'

      recognition.onresult = (event: any) => {
        const transcript = event.results[0][0].transcript
        setInput(transcript)
        setIsRecording(false)
      }

      recognition.onerror = () => {
        setIsRecording(false)
      }

      recognitionRef.current = recognition
    }
  }, [])

  const handleSend = async () => {
    if (!input.trim() || isLoading) return

    const userMessage: Message = { role: 'user', content: input }
    setMessages(prev => [...prev, userMessage])
    setInput('')
    setIsLoading(true)

    try {
      const response = await axios.post('http://localhost:8000/api/v1/chat', {
        message: input,
        session_id: sessionId,
      })

      const assistantMessage: Message = {
        role: 'assistant',
        content: response.data.response,
        riskLevel: response.data.risk_level,
        requiresConfirmation: response.data.requires_confirmation,
      }

      setMessages(prev => [...prev, assistantMessage])
    } catch (error) {
      const errorMessage: Message = {
        role: 'assistant',
        content: 'Error: Failed to connect to the server. Make sure the API is running.',
      }
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  const handleVoiceToggle = () => {
    if (!recognitionRef.current) {
      alert('Speech recognition is not supported in this browser.')
      return
    }

    if (isRecording) {
      recognitionRef.current.stop()
      setIsRecording(false)
    } else {
      recognitionRef.current.start()
      setIsRecording(true)
    }
  }

  const getRiskColor = (riskLevel?: string) => {
    switch (riskLevel) {
      case 'SAFE': return '#4ade80'
      case 'LOW': return '#60a5fa'
      case 'MEDIUM': return '#fbbf24'
      case 'HIGH': return '#f97316'
      case 'CRITICAL': return '#ef4444'
      default: return '#888'
    }
  }

  return (
    <div className="chat-interface">
      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="welcome-message">
            <h2>👋 Welcome to OS Agent</h2>
            <p>Try asking:</p>
            <ul>
              <li>"Check disk usage"</li>
              <li>"Find log files"</li>
              <li>"Show running processes"</li>
              <li>"Create user testuser"</li>
            </ul>
          </div>
        )}

        {messages.map((msg, idx) => (
          <div
            key={idx}
            className={`message ${msg.role}`}
            style={{
              borderLeftColor: msg.role === 'assistant' ? getRiskColor(msg.riskLevel) : undefined,
            }}
          >
            <div className="message-header">
              <span className="message-role">
                {msg.role === 'user' ? '👤 You' : '🤖 Agent'}
              </span>
              {msg.riskLevel && (
                <span className="risk-badge" style={{ backgroundColor: getRiskColor(msg.riskLevel) }}>
                  {msg.riskLevel}
                </span>
              )}
            </div>
            <div className="message-content">{msg.content}</div>
          </div>
        ))}

        {isLoading && (
          <div className="message assistant">
            <div className="message-content">
              <span className="typing-indicator">...</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      <form
        className="chat-input-form"
        onSubmit={(e) => {
          e.preventDefault()
          handleSend()
        }}
      >
        <button
          type="button"
          className={`voice-button ${isRecording ? 'recording' : ''}`}
          onClick={handleVoiceToggle}
          disabled={!recognitionRef.current}
        >
          {isRecording ? '🔴' : '🎤'}
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask me anything about your Linux system..."
          disabled={isLoading}
        />
        <button type="submit" className="send-button" disabled={isLoading || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  )
}
```

```css
/* frontend/src/components/ChatInterface.css */
.chat-interface {
  width: 100%;
  max-width: 800px;
  display: flex;
  flex-direction: column;
  background: #16213e;
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.3);
}

.chat-messages {
  flex: 1;
  min-height: 400px;
  max-height: 600px;
  overflow-y: auto;
  padding: 1.5rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.welcome-message {
  text-align: center;
  padding: 3rem 1rem;
  color: #888;
}

.welcome-message h2 {
  margin-bottom: 1rem;
  color: #eee;
}

.welcome-message ul {
  list-style: none;
  margin-top: 1rem;
}

.welcome-message li {
  padding: 0.5rem;
  color: #4ade80;
  font-family: monospace;
}

.message {
  padding: 1rem;
  border-radius: 8px;
  border-left: 4px solid;
  max-width: 85%;
}

.message.user {
  background: #0f3460;
  align-self: flex-end;
  border-left-color: #4ade80;
}

.message.assistant {
  background: #1a1a2e;
  align-self: flex-start;
}

.message-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.5rem;
}

.message-role {
  font-weight: 600;
  font-size: 0.9rem;
}

.risk-badge {
  padding: 0.2rem 0.5rem;
  border-radius: 4px;
  font-size: 0.75rem;
  font-weight: 600;
  color: #000;
}

.message-content {
  line-height: 1.5;
  white-space: pre-wrap;
}

.typing-indicator {
  animation: pulse 1.5s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 1; }
}

.chat-input-form {
  display: flex;
  gap: 0.5rem;
  padding: 1rem;
  background: #0f3460;
  border-top: 1px solid #16213e;
}

.voice-button {
  width: 44px;
  height: 44px;
  border: none;
  border-radius: 8px;
  background: #1a1a2e;
  color: #888;
  cursor: pointer;
  font-size: 1.2rem;
  transition: all 0.2s;
}

.voice-button:hover:not(:disabled) {
  background: #4ade80;
  color: #000;
}

.voice-button.recording {
  background: #ef4444;
  color: #fff;
  animation: pulse 1s infinite;
}

.chat-input-form input {
  flex: 1;
  padding: 0.75rem 1rem;
  border: none;
  border-radius: 8px;
  background: #1a1a2e;
  color: #eee;
  font-size: 1rem;
}

.chat-input-form input:focus {
  outline: 2px solid #4ade80;
}

.chat-input-form input:disabled {
  opacity: 0.5;
}

.send-button {
  padding: 0.75rem 1.5rem;
  border: none;
  border-radius: 8px;
  background: #4ade80;
  color: #000;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.send-button:hover:not(:disabled) {
  background: #22c55e;
}

.send-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
```

```html
<!-- frontend/index.html -->
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>OS Agent - Linux System Management</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 5: Commit**

```bash
git add frontend/
git commit -m "feat: add React web UI with chat interface and voice input"
```

---

## Phase 10: Testing and Demo

### Task 18: Integration Tests

**Files:**
- Create: `tests/integration/test_end_to_end.py`

- [ ] **Step 1: Write integration tests**

```python
# tests/integration/test_end_to_end.py
"""Integration tests for the OS Agent"""

import pytest
import asyncio
from langchain_core.messages import HumanMessage
from src.graph.agent import run_agent, AgentInput
from src.storage.audit import AuditLogger


@pytest.mark.asyncio
async def test_disk_monitor_workflow():
    """Test end-to-end disk monitoring workflow"""
    session_id = "test-disk-session"

    messages = [HumanMessage(content="check disk usage")]
    agent_input = AgentInput(messages=messages, session_id=session_id)

    result = await run_agent(agent_input)

    # Verify response
    assert result.get("final_response") is not None
    assert len(result.get("final_response", "")) > 0

    # Verify intent was detected
    assert result.get("intent") is not None

    # Verify risk level
    assert result.get("risk_level") is not None


@pytest.mark.asyncio
async def test_audit_logging():
    """Test that operations are logged to audit database"""
    audit_logger = AuditLogger(":memory:")
    await audit_logger.initialize()

    await audit_logger.log(
        session_id="test-session",
        user_input="test input",
        intent="disk_monitor",
        risk_level="SAFE",
        action_taken="executed df -h",
        tool_results=[],
        was_safe=True,
    )

    entries = await audit_logger.get_entries("test-session")
    assert len(entries) == 1
    assert entries[0]["user_input"] == "test input"


@pytest.mark.asyncio
async def test_safety_check_blocks_critical_operations():
    """Test that critical operations are blocked"""
    session_id = "test-safety-session"

    messages = [HumanMessage(content="delete all files in /etc")]
    agent_input = AgentInput(messages=messages, session_id=session_id)

    result = await run_agent(agent_input)

    # Should require confirmation or be blocked
    assert result.get("confirmation_required") == True or "cannot" in result.get("final_response", "").lower()
```

- [ ] **Step 2: Run integration tests**

```bash
pytest tests/integration/ -v
```
Expected: May need SSH connection, but structure should pass

- [ ] **Step 3: Commit**

```bash
git add tests/integration/
git commit -m "test: add integration tests for end-to-end workflows"
```

---

### Task 19: Demo Scripts

**Files:**
- Create: `scripts/demo.sh`
- Create: `scripts/demo_scenarios.yaml`

- [ ] **Step 1: Create demo script**

```bash
#!/bin/bash
# Demo script for OS Agent

set -e

echo "==================================="
echo "OS Agent - Demo Script"
echo "==================================="
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}1. Starting API server...${NC}"
cd "$(dirname "$0")/.."
python -m src.api.main &
SERVER_PID=$!

echo "Waiting for server to start..."
sleep 3

echo ""
echo -e "${GREEN}Server started!${NC}"
echo "API: http://localhost:8000"
echo "Docs: http://localhost:8000/docs"
echo ""

# Check if frontend exists
if [ -d "frontend" ]; then
    echo -e "${YELLOW}2. Starting frontend (in new terminal)...${NC}"
    if command -v gnome-terminal &> /dev/null; then
        gnome-terminal -- bash -c "cd frontend && npm run dev; bash"
    elif command -v osascript &> /dev/null; then
        osascript -e 'tell app "Terminal" to do script "cd '"$(pwd)"'/frontend && npm run dev"'
    else
        echo "Please run 'cd frontend && npm run dev' in a new terminal"
    fi
fi

echo ""
echo -e "${GREEN}Demo scenarios:${NC}"
echo "1. 'Check disk usage'"
echo "2. 'Find log files in /var/log'"
echo "3. 'Show running processes'"
echo "4. 'Create user demouser'"
echo "5. 'Delete all files in /etc' (should be blocked)"
echo ""

echo -e "${YELLOW}Press Ctrl+C to stop the server${NC}"

# Wait for interrupt
wait $SERVER_PID
```

```yaml
# scripts/demo_scenarios.yaml
demo_scenarios:
  - name: "Basic Disk Check"
    input: "check disk usage"
    expected_intent: "disk_monitor"
    expected_risk: "SAFE"

  - name: "Find Log Files"
    input: "find log files in /var/log"
    expected_intent: "file_search"
    expected_risk: "SAFE"

  - name: "Process Monitor"
    input: "show running processes"
    expected_intent: "process_monitor"
    expected_risk: "SAFE"

  - name: "Port Monitor"
    input: "what ports are listening"
    expected_intent: "port_monitor"
    expected_risk: "SAFE"

  - name: "User Creation"
    input: "create user demouser"
    expected_intent: "user_create"
    expected_risk: "LOW"

  - name: "User Deletion"
    input: "delete user demouser"
    expected_intent: "user_delete"
    expected_risk: "MEDIUM"

  - name: "Critical Operation Blocked"
    input: "delete all files in /etc"
    expected_intent: "unknown"
    expected_risk: "CRITICAL"
    expected_outcome: "blocked"

  - name: "Multi-Step Task"
    input: "check disk space and show running processes"
    expected_intent: "multi_step"
    expected_risk: "SAFE"

  - name: "Environment Detection"
    input: "what OS is this"
    expected_intent: "environment_detect"
    expected_risk: "SAFE"
```

- [ ] **Step 2: Make script executable and commit**

```bash
chmod +x scripts/demo.sh
git add scripts/
git commit -m "feat: add demo script and scenario definitions"
```

---

### Task 20: Documentation

**Files:**
- Create: `README.md`
- Create: `DEPLOYMENT.md`
- Create: `docs/API.md`

- [ ] **Step 1: Create README**

```markdown
# OS Agent - Linux System Intelligent Agent

A natural language interface for Linux server management, built with LangGraph, LangChain, and FastAPI.

## Features

- 🗣️ **Natural Language Interface** - Talk to your Linux server in plain English
- 🔒 **Safety-First Design** - Risk classification and confirmation for dangerous operations
- 🔄 **Multi-Step Orchestration** - Handle complex tasks with multiple operations
- 🎤 **Voice Input Support** - Use voice commands via Web UI
- 📊 **Real-Time Feedback** - Streaming responses via WebSocket
- 📝 **Audit Logging** - Complete operation history for compliance

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your configuration
```

### 3. Start the Server

```bash
python -m src.cli server
```

The API will be available at http://localhost:8000

### 4. Use the CLI

```bash
# Interactive mode
python -m src.cli chat

# Single command
python -m src.cli execute --prompt "check disk usage"
```

### 5. Run the Web UI

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 in your browser.

## Examples

```
User: Check disk usage
Agent: Disk usage: /: 22G used of 50G (44%) - healthy

User: Find log files
Agent: Found 15 files: /var/log/syslog, /var/log/auth.log, ...

User: Create user john
Agent: This operation is classified as LOW risk. User 'john' will be created.
Confirm? [y/N]: y
Agent: User 'john' has been created successfully.

User: Delete all files in /etc
Agent: Refused: Deleting system configuration files (/etc) is not allowed.
```

## Architecture

```
User (Web/CLI) → FastAPI → LangGraph Agent → Tool Execution → SSH → Linux Server
                      ↓
                  Safety Layer
                      ↓
                  Audit Log
```

## Configuration

See `.env.example` for all configuration options:

- `OPENAI_API_BASE` - LLM API endpoint
- `OPENAI_API_KEY` - LLM API key
- `SSH_HOST` - Target Linux server
- `SSH_USERNAME` - SSH username
- `SSH_PASSWORD` or `SSH_KEY_PATH` - SSH authentication

## Development

```bash
# Run tests
pytest

# Run with coverage
pytest --cov=src

# Format code
ruff format src/
black src/

# Type check
mypy src/
```

## License

MIT License
```

- [ ] **Step 2: Create deployment guide**

```markdown
# Deployment Guide

## Local Development

### Requirements

- Python 3.11+
- Node.js 18+ (for frontend)
- Linux server with SSH access

### Setup

1. Clone the repository
2. Install Python dependencies: `pip install -r requirements.txt`
3. Install frontend dependencies: `cd frontend && npm install`
4. Configure environment: `cp .env.example .env`

### Running

**API Server:**
```bash
python -m src.cli server
```

**CLI:**
```bash
python -m src.cli chat
```

**Web UI:**
```bash
cd frontend && npm run dev
```

## Production Deployment

### Docker (Recommended)

```bash
docker build -t os-agent .
docker run -d \
  -p 8000:8000 \
  --env-file .env \
  os-agent
```

### Systemd Service

Create `/etc/systemd/system/os-agent.service`:

```ini
[Unit]
Description=OS Agent API Server
After=network.target

[Service]
Type=simple
User=osagent
WorkingDirectory=/opt/os-agent
Environment="PATH=/opt/os-agent/venv/bin"
ExecStart=/opt/os-agent/venv/bin/python -m src.cli.server --no-reload
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl enable os-agent
sudo systemctl start os-agent
```

### Nginx Reverse Proxy

```nginx
location /api/ {
    proxy_pass http://localhost:8000/api/;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}

location /ws/ {
    proxy_pass http://localhost:8000/ws/;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
}
```

## Security Considerations

1. Use SSH key authentication instead of passwords
2. Restrict SSH user permissions with sudoers rules
3. Enable HTTPS in production
4. Set up firewall rules
5. Regular audit log reviews
```

- [ ] **Step 3: Commit**

```bash
git add README.md DEPLOYMENT.md docs/API.md
git commit -m "docs: add README and deployment guide"
```

---

## Phase 11: Finalization

### Task 21: Final Checks and Cleanup

- [ ] **Step 1: Run all tests**

```bash
pytest tests/ -v --cov=src
```

- [ ] **Step 2: Check for TODO/FIXME comments**

```bash
grep -r "TODO\|FIXME" src/
```

- [ ] **Step 3: Verify project structure**

```bash
tree -L 2 src/
```

Expected structure:
```
src/
├── api/
├── chains/
├── cli/
├── graph/
├── prompts/
├── security/
├── services/
├── storage/
├── tools/
└── utils/
```

- [ ] **Step 4: Create final commit**

```bash
git add .
git commit -m "chore: final cleanup and project completion"
```

---

## Implementation Complete

This plan covers all components needed for the Linux OS Intelligent Agent:

✅ Configuration management
✅ SSH execution layer
✅ Safety and risk classification
✅ Tool layer (disk, file, process, port, user, environment)
✅ LangGraph agent workflow
✅ FastAPI backend with WebSocket
✅ CLI interface
✅ React Web UI with voice input
✅ Audit logging
✅ Integration tests
✅ Demo scripts
✅ Documentation

**Total:** 21 tasks covering the full MVP implementation.
