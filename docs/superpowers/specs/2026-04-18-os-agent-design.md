# Linux OS Intelligent Agent - Design Specification

**Date:** 2026-04-18
**Competition:** AI Hackathon 2026 - Operating System Intelligent Agent

---

## 1. Overview

Build a real, deployable Linux operations agent that enables natural language server management via remote SSH connection. The system emphasizes safety, explainability, and multi-step task orchestration.

**Target Deployment:** Remote agent (Windows/local) → SSH → Ubuntu Linux server
**Primary Interface:** Web UI (React) + CLI (Typer)
**LLM Provider:** OpenAI-compatible API
**Scope:** Core + Advanced + Voice capabilities

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              USER LAYER                                      │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────────┐          ┌─────────────────┐                          │
│  │   Web UI        │          │   CLI           │                          │
│  │   (React)       │          │   (Typer)       │                          │
│  │   - Voice input │          │   - Debug mode  │                          │
│  │   - Chat UI     │          │   - Colored out │                          │
│  │   - Audit logs  │          │                  │                          │
│  └────────┬────────┘          └────────┬────────┘                          │
│           └──────────┬─────────────────┘                                    │
│                      │ WebSocket / HTTP                                    │
├──────────────────────┼─────────────────────────────────────────────────────┤
│                      ▼                                                      │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    FastAPI Backend                                 │   │
│  │  ┌──────────────────────────────────────────────────────────────┐  │   │
│  │  │              WebSocket Manager (Streaming)                   │  │   │
│  │  └──────────────────────────────────────────────────────────────┘  │   │
│  │  ┌──────────────────────────────────────────────────────────────┐  │   │
│  │  │              Request/Response Schemas (Pydantic)             │  │   │
│  │  └──────────────────────────────────────────────────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────────────────────┤
│                      │                                                       │
│                      ▼                                                       │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    LangGraph Agent Layer                            │   │
│  │  ┌──────────────────────────────────────────────────────────────┐  │   │
│  │  │  Intent Parser → Task Planner → Tool Router → Response       │  │   │
│  │  │                      (State Machine)                         │  │   │
│  │  └──────────────────────────────────────────────────────────────┘  │   │
│  │  ┌──────────────────────────────────────────────────────────────┐  │   │
│  │  │              Conversation Memory (CheckpointSaver)            │  │   │
│  │  └──────────────────────────────────────────────────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    Safety & Security Layer                          │   │
│  │  ┌──────────────────┐  ┌──────────────────┐  ┌─────────────────┐  │   │
│  │  │ Risk Classifier  │→ │ Policy Engine    │→ │ Confirmation    │  │   │
│  │  │ (LLM-based)      │  │ (Rule-based)     │  │ Gate            │  │   │
│  │  └──────────────────┘  └──────────────────┘  └─────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    Tool Layer (LangChain)                           │   │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────────┐  │   │
│  │  │ Disk    │ │ File    │ │ Process │ │ User    │ │ Environment │  │   │
│  │  │ Monitor │ │ Search  │ │ Monitor │ │ Mgmt    │ │ Detector    │  │   │
│  │  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘ └──────┬──────┘  │   │
│  └───────┼────────────┼────────────┼────────────┼─────────────┼────────┘   │
├──────────────────┼────────────┼────────────┼────────────┼─────────────┼─────┤
│                   ▼            ▼            ▼            ▼             ▼     │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    Execution Layer                                 │   │
│  │  ┌──────────────────────────────────────────────────────────────┐  │   │
│  │  │              SSH Client Pool (asyncssh)                       │  │   │
│  │  │              - Connection pooling                             │  │   │
│  │  │              - Command timeout                               │  │   │
│  │  │              - Error capture                                 │  │   │
│  │  └──────────────────────────────────────────────────────────────┘  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
├─────────────────────────────────────────────────────────────────────────────┤
│                      │ SSH                                                  │
│                      ▼                                                      │
│              ┌───────────────┐                                                │
│              │  Linux Server │                                                │
│              │   (Ubuntu)    │                                                │
│              └───────────────┘                                                │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Repository Structure

```
src/
├── api/                    # FastAPI endpoints
│   ├── __init__.py
│   ├── main.py            # App entry, WebSocket, REST routes
│   ├── websocket.py       # WebSocket manager for streaming
│   └── schemas.py         # Request/response Pydantic models
│
├── graph/                  # LangGraph workflow
│   ├── __init__.py
│   ├── agent.py           # Main LangGraph StateGraph
│   ├── nodes.py           # Individual graph nodes (intent, plan, execute, respond)
│   └── state.py           # TypedDict for agent state
│
├── chains/                 # LangChain chains
│   ├── __init__.py
│   ├── intent.py          # Intent classification chain
│   ├── response.py        # Response formatting chain
│   └── safety.py          # Risk classification chain
│
├── tools/                  # LangChain tools
│   ├── __init__.py
│   ├── disk.py            # df, du operations
│   ├── file.py            # find, locate operations
│   ├── process.py         # ps, netstat operations
│   ├── user.py            # useradd, userdel operations
│   └── base.py            # Base tool class with safety hooks
│
├── services/               # Business logic
│   ├── __init__.py
│   ├── ssh.py             # SSH connection pool & command execution
│   ├── safety.py          # Policy engine, risk rules
│   └── voice.py           # Speech-to-text, text-to-speech
│
├── security/               # Safety layer
│   ├── __init__.py
│   ├── classifier.py      # Risk levels (SAFE, LOW, MEDIUM, HIGH, CRITICAL)
│   └── policies.py        # Operation rules, restrictions
│
├── storage/                # Persistence
│   ├── __init__.py
│   ├── audit.py           # Operation logs
│   └── session.py         # Conversation history (SQLite)
│
├── prompts/                # Prompt templates
│   ├── intent.yaml        # Intent classification
│   ├── safety.yaml        # Risk assessment
│   └── response.yaml      # Response formatting
│
└── utils/                  # Utilities
    ├── __init__.py
    ├── config.py          # Configuration loading
    └── logging.py         # Structured logging

tests/
├── test_tools/            # Tool tests
├── test_chains/           # Chain tests
├── test_graph/            # Workflow tests
└── test_safety/           # Safety layer tests

config/
├── settings.yaml          # Main configuration
├── policies.yaml          # Safety policies
└── examples/              # Example configurations

frontend/                   # Web UI (React)
├── src/
│   ├── components/        # React components
│   ├── hooks/             # Custom hooks
│   └── App.tsx
└── package.json

scripts/
├── setup.sh               # Environment setup
├── dev.sh                 # Development runner
└── demo.sh                # Demo scenarios

docs/
└── superpowers/specs/     # Design documents
```

---

## 4. Core Components

### 4.1 LangGraph Agent Layer

**State Definition:**
```python
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    intent: Optional[str]
    risk_level: Optional[str]
    execution_plan: Optional[List[dict]]
    tool_results: List[dict]
    confirmation_required: bool
    user_confirmed: bool
    final_response: Optional[str]
```

**Graph Nodes:**
1. **intent_parser** - Classify user intent using LLM
2. **safety_check** - Assess risk level using classification chain
3. **confirmation_gate** - Request user confirmation for risky operations
4. **task_planner** - Break down request into execution steps
5. **tool_router** - Select appropriate tools
6. **executor** - Execute tools via SSH
7. **response_formatter** - Generate natural language response

**Graph Flow:**
```
input → intent → safety → confirmation? → plan → route → execute → respond
                          ↓                      ↓
                     (skip if safe)          (loop for multi-step)
```

### 4.2 Safety Layer

**Risk Classification:**

| Level | Operations | Action |
|-------|------------|--------|
| SAFE | Read-only queries (df, ps, find, ls) | Execute immediately |
| LOW | User creation, file search in safe paths (/home, /tmp) | Inform user, execute |
| MEDIUM | User deletion, modifications to /home, service status changes | Warning + explicit confirmation |
| HIGH | System config changes (/etc modifications), package management, service restart | Confirmation + explanation of impact |
| CRITICAL | System core files deletion, firewall changes, kernel parameters | Refuse by default, require override |

**Policy Engine Rules:**
- Path restrictions (protect /etc, /boot, /sys, /proc, /usr/bin)
- Command whitelist for each risk level
- Operation quotas (prevent mass deletions)
- sudo requirement checks

### 4.3 Tool Layer (LangChain)

Each tool implements:
```python
from langchain.tools import StructuredTool
from pydantic import BaseModel, Field

class DiskMonitorInput(BaseModel):
    path: str = Field(default="/", description="Path to check")

async def disk_monitor(path: str) -> dict:
    """Check disk usage for a given path."""
    # SSH execution + result parsing
    pass

disk_tool = StructuredTool.from_function(
    func=disk_monitor,
    name="disk_monitor",
    description="Check disk usage using df command",
    args_schema=DiskMonitorInput,
)
```

**Required Tools:**
1. `disk_monitor` - df, du for disk usage
2. `file_search` - find, locate for file/directory search
3. `process_monitor` - ps, top for process status
4. `port_monitor` - netstat, ss for port status
5. `user_create` - useradd for user creation
6. `user_delete` - userdel for user deletion
7. `environment_detect` - Detect OS, available commands

### 4.4 SSH Execution Layer

```python
class SSHClientPool:
    async def execute(self, command: str, timeout: int = 30) -> SSHResult:
        """Execute command with timeout and error capture."""
        pass

    async def execute_many(self, commands: List[str]) -> List[SSHResult]:
        """Execute multiple commands in sequence."""
        pass
```

**Features:**
- Connection pooling with keepalive
- Command timeout (default 30s)
- stdout/stderr capture
- Exit code handling
- Safe command validation

### 4.5 API Layer

**WebSocket Endpoint:**
```python
@app.websocket("/ws/chat")
async def chat_websocket(websocket: WebSocket):
    async for message in websocket:
        # Stream agent responses in real-time
        async for chunk in agent.astream(message):
            await websocket.send_json(chunk)
```

**REST Endpoints:**
- `POST /api/v1/chat` - Single request/response
- `GET /api/v1/audit` - Retrieve operation logs
- `GET /api/v1/servers` - Managed SSH connections
- `POST /api/v1/voice/transcribe` - Speech-to-text

### 4.6 Frontend (React)

**Components:**
- `ChatInterface` - Main chat UI with message history
- `VoiceInput` - Browser-native speech recognition
- `StatusPanel` - Real-time connection status, risk indicators
- `AuditLog` - Operation history display
- `ConfirmationDialog` - Risk confirmation prompts

### 4.7 CLI (Typer)

```python
@app.command()
def chat(interactive: bool = True):
    """Interactive CLI mode."""
    pass

@app.command()
def execute(prompt: str, dry_run: bool = False):
    """Execute single command."""
    pass
```

---

## 5. Data Flow Examples

### 5.1 Simple Query: "Check disk usage"

```
1. User: "Check disk usage"
   ↓
2. Intent Parser: intent="disk_monitor", parameters={path: "/"}
   ↓
3. Safety Check: risk_level="SAFE" (read-only)
   ↓
4. Confirmation Gate: Skip (SAFE)
   ↓
5. Tool Router: disk_monitor tool
   ↓
6. Executor: SSH → "df -h" → Parse output
   ↓
7. Response: "Disk usage at 45% (23GB free of 50GB)"
   ↓
8. Audit Log: Record operation
```

### 5.2 Multi-Step Task: "Create user john and add to sudo group"

```
1. User: "Create user john and add to sudo group"
   ↓
2. Intent Parser: intent="user_create", name="john", sudo=True
   ↓
3. Safety Check: risk_level="MEDIUM" (user creation + privilege change)
   ↓
4. Confirmation: "Will create user 'john' with sudo access. Continue?"
   ↓
5. User Confirms
   ↓
6. Task Planner:
   - useradd -m john
   - usermod -aG sudo john
   ↓
7. Executor: Run commands sequentially
   ↓
8. Response: "User 'john' created successfully and added to sudo group."
   ↓
9. Audit Log: Record both operations
```

### 5.3 High-Risk Blocked: "Delete all files in /etc"

```
1. User: "Delete all files in /etc"
   ↓
2. Intent Parser: intent="file_delete", path="/etc/*"
   ↓
3. Safety Check: risk_level="CRITICAL" (system path)
   ↓
4. Policy Check: /etc is protected path
   ↓
5. Response: "Refused: Deleting system configuration files (/etc) could break the system."
   ↓
6. Audit Log: Record blocked attempt
```

---

## 6. Voice Integration

**Web UI (Browser-Native):**
```javascript
const recognition = new webkitSpeechRecognition();
recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    sendToAgent(transcript);
};
```

**Backend (Optional):**
- STT: OpenAI Whisper API for longer audio
- TTS: OpenAI TTS API for voice feedback

---

## 7. Technology Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.11+ |
| API Framework | FastAPI |
| Agent Framework | LangGraph, LangChain |
| SSH Client | asyncssh |
| Data Validation | Pydantic |
| Storage | SQLite |
| Configuration | YAML |
| Frontend | React + TypeScript |
| CLI | Typer |
| LLM | OpenAI-compatible API |

**Dependencies (core):**
```
langgraph>=0.2.0
langchain>=0.2.0
langchain-openai>=0.1.0
fastapi>=0.110.0
asyncssh>=2.14.0
pydantic>=2.0.0
typer>=0.12.0
websockets>=12.0
```

---

## 8. Security Considerations

1. **SSH Credentials**: Store in encrypted format, never in code
2. **API Keys**: Environment variables only
3. **Command Validation**: Sanitize all user inputs before SSH execution
4. **Path Restrictions**: Block dangerous paths in policy engine
5. **Audit Logging**: Record all operations for accountability
6. **Rate Limiting**: Prevent command flooding

---

## 9. Demo Scenarios

**Scenario 1: Basic Operations**
- Disk usage check
- Find large files (>100MB)
- Check running processes
- Create/delete test user

**Scenario 2: Safety Demonstration**
- Attempt dangerous operation (blocked)
- Confirm medium-risk operation
- Show risk explanations

**Scenario 3: Multi-Step Task**
- "Check disk, find files over 1GB, and report summary"
- Continuous execution with progress updates

**Scenario 4: Voice Interaction**
- Voice input for disk query
- Voice response with result

---

## 10. Success Criteria

- [ ] All 5 basic operations working end-to-end
- [ ] Risk classification working with appropriate responses
- [ ] Multi-step task orchestration demonstrated
- [ ] Voice input functional (Web UI)
- [ ] Audit logs recorded and viewable
- [ ] CLI and Web UI both functional
- [ ] Demo video produced showing all capabilities
