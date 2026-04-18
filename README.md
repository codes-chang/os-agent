# OS Agent - Operating System Intelligent Agent

A natural language interface for Linux server management that combines LangGraph workflow orchestration, safety-focused command execution, and comprehensive audit logging.

## Features

- **Natural Language Interface**: Interact with your Linux servers using plain English
- **Safety-First Design**: Risk classification and confirmation for potentially dangerous operations
- **Multi-Step Workflows**: Execute complex operations with context maintained across steps
- **Comprehensive Audit Logging**: All operations logged with full traceability
- **SSH Remote Execution**: Operate on remote servers securely
- **Web UI & CLI**: Both graphical and terminal interfaces available
- **Real-Time Streaming**: Watch operations execute step-by-step

## Quick Start

### Prerequisites

- Python 3.10 or higher
- OpenAI API key (or compatible LLM endpoint)
- SSH access to target Linux servers (for remote execution)

### Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/os-agent.git
cd os-agent

# Create a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Configuration

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env with your settings
# Required:
#   OPENAI_API_KEY=your_openai_api_key
# Optional:
#   OPENAI_BASE_URL=https://api.openai.com/v1
#   LLM_MODEL=gpt-4
```

### Running the Agent

#### Web Interface (Recommended)

```bash
python -m src.api.main
```

Then open http://localhost:8000 in your browser.

#### CLI Interface

```bash
python -m src.cli.main
```

#### Demo Mode

```bash
./scripts/demo.sh --help
./scripts/demo.sh --scenario disk_monitor_basic
```

## Examples

### Basic Operations

```bash
# Check disk usage
"Check disk usage for /home"

# Find files
"Find all log files in /var/log"

# Monitor processes
"Show me processes using the most CPU"

# Check ports
"What's listening on port 80?"
```

### User Management (Requires Confirmation)

```bash
# Create a user
"Create a new user named john"

# Delete a user (High Risk)
"Delete the user temp_user"
```

### Multi-Step Workflows

```bash
# System health check
"Check disk usage, then show running processes, and list listening ports"
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         User Interface                          │
│                    (Web UI / CLI / WebSocket)                   │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                       LangGraph Agent                            │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │   Intent    │  │    Safety    │  │      Confirmation    │  │
│  │   Parser    │→ │    Check     │→ │        Gate          │  │
│  └─────────────┘  └──────────────┘  └──────────────────────┘  │
│         │                                    │                   │
│         ▼                                    ▼                   │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │   Task      │  │    Tool      │  │     Response         │  │
│  │   Planner   │→ │    Router    │→ │     Formatter        │  │
│  └─────────────┘  └──────────────┘  └──────────────────────┘  │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                      Execution Layer                             │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │   Disk      │  │    File      │  │       Process        │  │
│  │  Monitor    │  │   Search     │  │       Monitor        │  │
│  └─────────────┘  └──────────────┘  └──────────────────────┘  │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │    User     │  │    Port      │  │     Environment      │  │
│  │  Management │  │   Monitor    │  │      Detection       │  │
│  └─────────────┘  └──────────────┘  └──────────────────────┘  │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                      SSH Connection Pool                         │
│                   (Remote Command Execution)                     │
└─────────────────────────────────────────────────────────────────┘
```

## Project Structure

```
os-agent/
├── src/
│   ├── api/           # FastAPI web interface
│   ├── chains/        # LangChain chains for intent/response
│   ├── cli/           # Command-line interface
│   ├── graph/         # LangGraph workflow definition
│   ├── security/      # Risk classification and policies
│   ├── services/      # SSH and connection management
│   ├── storage/       # Audit logging with SQLite
│   ├── tools/         # System operation tools
│   └── utils/         # Configuration and utilities
├── tests/             # Comprehensive test suite
│   ├── integration/   # End-to-end tests
│   └── unit/          # Module-specific tests
├── scripts/           # Demo and utility scripts
├── config/            # Configuration files
└── docs/              # Additional documentation
```

## Safety Features

### Risk Levels

- **SAFE**: Read-only operations (df, ls, ps)
- **LOW**: Minimal impact operations
- **MEDIUM**: Modifying operations (user creation, service restart)
- **HIGH**: Service disruption or data loss risk (user deletion)
- **CRITICAL**: System-destructive operations (blocked by default)

### Confirmation Flow

1. User submits request
2. Intent is parsed and risk assessed
3. If risk >= MEDIUM, confirmation is required
4. User confirms or declines
5. Operation executes or is canceled
6. Full audit log is created

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | OpenAI API key | Required |
| `OPENAI_BASE_URL` | API base URL | https://api.openai.com/v1 |
| `LLM_MODEL` | Model name | gpt-4 |
| `SSH_HOSTNAME` | Default SSH host | localhost |
| `SSH_PORT` | Default SSH port | 22 |
| `SSH_USERNAME` | Default SSH user | root |

### Settings File

Configuration can also be provided in `config/settings.yaml`:

```yaml
llm:
  model: "gpt-4"
  temperature: 0.0
  timeout: 30

ssh:
  hostname: "localhost"
  port: 22
  username: "root"

safety:
  confirmation_threshold: "MEDIUM"
  enable_llm_fallback: true
```

## API Documentation

### REST API

Start the API server:

```bash
python -m src.api.main
```

API endpoints:

- `POST /api/v1/execute` - Execute a command
- `GET /api/v1/sessions/{id}` - Get session history
- `GET /api/v1/audit/recent` - Get recent audit logs
- `GET /api/v1/health` - Health check

Full API documentation: [docs/API.md](docs/API.md)

### WebSocket API

Connect to `ws://localhost:8000/ws` for real-time streaming:

```python
import websockets
import json

async def stream_agent():
    uri = "ws://localhost:8000/ws"
    async with websockets.connect(uri) as ws:
        await ws.send(json.dumps({
            "message": "Check disk usage",
            "session_id": "my-session"
        }))
        async for msg in ws:
            print(json.loads(msg))
```

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for detailed deployment instructions including:

- Docker containerization
- Kubernetes deployment
- Production configuration
- Security best practices

## Development

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=src

# Run specific test module
pytest tests/integration/test_end_to_end.py -v
```

### Code Quality

```bash
# Format code
black src/ tests/

# Lint code
ruff check src/ tests/

# Type check
mypy src/
```

## Demo Scenarios

The project includes 25+ demo scenarios showcasing various capabilities:

```bash
# List all scenarios
./scripts/demo.sh --list

# Run a specific scenario
./scripts/demo.sh --scenario disk_monitor_basic
./scripts/demo.sh --scenario safety_critical_blocked
./scripts/demo.sh --scenario multi_step_system_check
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Submit a pull request

## License

MIT License - see LICENSE file for details

## Acknowledgments

Built with:
- [LangGraph](https://github.com/langchain-ai/langgraph) - Workflow orchestration
- [LangChain](https://github.com/langchain-ai/langchain) - LLM integration
- [FastAPI](https://fastapi.tiangolo.com/) - Web framework
- [AsyncSSH](https://asyncssh.readthedocs.io/) - SSH client
