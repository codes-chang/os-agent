# API Documentation

This document describes the REST and WebSocket APIs for OS Agent.

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

Currently, the API does not require authentication. For production deployment, implement authentication using:

- API keys in headers
- JWT tokens
- OAuth2 integration

## REST API Endpoints

### Execute Command

Execute a natural language command and get the result.

**Endpoint:** `POST /execute`

**Request Body:**

```json
{
  "message": "Check disk usage for /home",
  "session_id": "optional-session-id",
  "auto_confirm": false,
  "server_hostname": "optional-server-host",
  "server_port": 22,
  "server_username": "optional-user",
  "server_ssh_key_path": "/path/to/key"
}
```

**Response (Success):**

```json
{
  "session_id": "session-uuid",
  "intent": "disk_monitor",
  "risk_level": "SAFE",
  "risk_reasoning": "Risk assessed based on command pattern: df /home",
  "confirmation_required": false,
  "user_confirmed": true,
  "execution_plan": [
    {
      "step": 1,
      "action": "disk_monitor",
      "parameters": {"path": "/home"},
      "tool": "disk_monitor_tool"
    }
  ],
  "tool_results": [
    {
      "success": true,
      "command": "df -h /home",
      "disk_usage": [
        {
          "filesystem": "/dev/sda1",
          "total_gb": 100.0,
          "used_gb": 50.0,
          "available_gb": 50.0,
          "percent_used": 50,
          "mount_point": "/home"
        }
      ],
      "summary": "/home: 50.0GB used of 100.0GB (50%) - healthy",
      "duration_ms": 100
    }
  ],
  "final_response": "I checked the disk usage for /home. The filesystem is at 50% capacity (50.0GB used of 100.0GB total), which is healthy.",
  "error": null,
  "start_time": "2024-01-01T12:00:00"
}
```

**Response (Confirmation Required):**

```json
{
  "session_id": "session-uuid",
  "intent": "user_create",
  "risk_level": "MEDIUM",
  "risk_reasoning": "User creation requires confirmation",
  "confirmation_required": true,
  "user_confirmed": false,
  "final_response": "I need your confirmation to create a new user. This operation is classified as MEDIUM risk. Do you want to proceed?",
  "pending_action": {
    "action": "user_create",
    "parameters": {"username": "newuser"}
  }
}
```

**Response (Error):**

```json
{
  "error": "SSH connection failed",
  "details": "Connection refused",
  "session_id": "session-uuid"
}
```

### Get Session History

Retrieve all operations for a specific session.

**Endpoint:** `GET /sessions/{session_id}`

**Parameters:**
- `session_id` (path): The session identifier
- `limit` (query, optional): Maximum number of entries (default: 100)

**Response:**

```json
{
  "session_id": "session-uuid",
  "operations": [
    {
      "id": "entry-uuid",
      "timestamp": "2024-01-01T12:00:00",
      "user_message": "Check disk usage",
      "intent": "disk_monitor",
      "risk_level": "SAFE",
      "final_response": "Disk usage is at 50%",
      "tool_executions": [...]
    }
  ]
}
```

### Get Audit Logs

Retrieve recent audit log entries.

**Endpoint:** `GET /audit/recent`

**Parameters:**
- `limit` (query, optional): Maximum number of entries (default: 100)
- `intent` (query, optional): Filter by intent type
- `risk_level` (query, optional): Filter by risk level

**Response:**

```json
{
  "total": 42,
  "entries": [
    {
      "id": "entry-uuid",
      "session_id": "session-uuid",
      "timestamp": "2024-01-01T12:00:00",
      "user_message": "Check disk usage",
      "intent": "disk_monitor",
      "risk_level": "SAFE",
      "risk_reasoning": "Safe operation",
      "execution_plan": [...],
      "tool_executions": [...],
      "confirmation_required": false,
      "user_confirmed": true,
      "final_response": "Disk usage is at 50%",
      "error": null
    }
  ]
}
```

### Search Audit Logs

Search audit logs by text content.

**Endpoint:** `GET /audit/search`

**Parameters:**
- `q` (query, required): Search query string
- `limit` (query, optional): Maximum number of entries (default: 100)

**Response:**

```json
{
  "query": "disk",
  "total": 5,
  "entries": [...]
}
```

### Get Statistics

Get aggregated statistics about operations.

**Endpoint:** `GET /audit/stats`

**Response:**

```json
{
  "total_entries": 1000,
  "by_intent": {
    "disk_monitor": 250,
    "file_search": 200,
    "process_monitor": 150,
    "user_create": 50,
    "user_delete": 30
  },
  "by_risk_level": {
    "SAFE": 700,
    "LOW": 150,
    "MEDIUM": 100,
    "HIGH": 40,
    "CRITICAL": 0
  },
  "error_count": 20,
  "confirmation_rate": 0.15
}
```

### Health Check

Check the health status of the service.

**Endpoint:** `GET /health`

**Response:**

```json
{
  "status": "healthy",
  "version": "0.1.0",
  "uptime": 3600,
  "services": {
    "ssh": {
      "status": "connected",
      "last_check": "2024-01-01T12:00:00"
    },
    "database": {
      "status": "connected",
      "entries": 1000
    },
    "llm": {
      "status": "available",
      "model": "gpt-4"
    }
  }
}
```

## WebSocket API

### Connection

Connect to the WebSocket endpoint for real-time streaming of agent execution.

**Endpoint:** `ws://localhost:8000/ws`

### Message Format (Client to Server)

```json
{
  "type": "execute",
  "message": "Check disk usage",
  "session_id": "optional-session-id",
  "auto_confirm": false
}
```

### Message Format (Server to Client)

The server sends multiple message types during execution:

#### Intent Parsed

```json
{
  "type": "intent_parsed",
  "intent": "disk_monitor",
  "parameters": {"path": "/"},
  "confidence": 0.95
}
```

#### Safety Check

```json
{
  "type": "safety_check",
  "risk_level": "SAFE",
  "reasoning": "Disk inspection is safe",
  "confirmation_required": false
}
```

#### Confirmation Request

```json
{
  "type": "confirmation_required",
  "message": "This operation requires confirmation. Create user 'newuser'?",
  "risk_level": "MEDIUM"
}
```

#### Execution Started

```json
{
  "type": "execution_started",
  "step": 1,
  "tool": "disk_monitor",
  "command": "df -h /"
}
```

#### Execution Progress

```json
{
  "type": "execution_progress",
  "step": 1,
  "progress": 0.5,
  "message": "Executing command..."
}
```

#### Execution Complete

```json
{
  "type": "execution_complete",
  "step": 1,
  "result": {
    "success": true,
    "summary": "/home: 50.0GB used of 100.0GB (50%) - healthy"
  }
}
```

#### Response Formatted

```json
{
  "type": "response",
  "content": "I checked the disk usage for /home. The filesystem is at 50% capacity (50.0GB used of 100.0GB total), which is healthy.",
  "session_id": "session-uuid"
}
```

#### Error

```json
{
  "type": "error",
  "message": "SSH connection failed",
  "details": "Connection refused"
}
```

### WebSocket Example (Python)

```python
import asyncio
import websockets
import json

async def stream_agent():
    uri = "ws://localhost:8000/ws"

    async with websockets.connect(uri) as ws:
        # Send request
        request = {
            "type": "execute",
            "message": "Check disk usage",
            "session_id": "my-session"
        }
        await ws.send(json.dumps(request))

        # Stream responses
        async for message in ws:
            data = json.loads(message)

            if data["type"] == "intent_parsed":
                print(f"Intent: {data['intent']}")
            elif data["type"] == "safety_check":
                print(f"Risk: {data['risk_level']}")
            elif data["type"] == "execution_complete":
                print(f"Result: {data['result']}")
            elif data["type"] == "response":
                print(f"Final: {data['content']}")
                break
            elif data["type"] == "error":
                print(f"Error: {data['message']}")
                break

asyncio.run(stream_agent())
```

### WebSocket Example (JavaScript)

```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onopen = () => {
  const request = {
    type: 'execute',
    message: 'Check disk usage',
    session_id: 'my-session'
  };
  ws.send(JSON.stringify(request));
};

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);

  switch (data.type) {
    case 'intent_parsed':
      console.log('Intent:', data.intent);
      break;
    case 'safety_check':
      console.log('Risk:', data.risk_level);
      break;
    case 'execution_complete':
      console.log('Result:', data.result);
      break;
    case 'response':
      console.log('Final:', data.content);
      ws.close();
      break;
    case 'error':
      console.error('Error:', data.message);
      ws.close();
      break;
  }
};
```

## Schemas

### IntentType

Enum of possible intent types:

- `disk_monitor` - Check disk usage
- `file_search` - Search for files
- `process_monitor` - Monitor processes
- `port_monitor` - Monitor network ports
- `user_create` - Create a user
- `user_delete` - Delete a user
- `environment_detect` - Detect system environment
- `multi_step` - Multi-step workflow
- `unknown` - Unknown intent

### RiskLevel

Enum of risk levels:

- `SAFE` - Read-only operations
- `LOW` - Minimal impact
- `MEDIUM` - Modifying operations
- `HIGH` - Service disruption risk
- `CRITICAL` - System-destructive operations

### Tool Execution Result

```json
{
  "success": boolean,
  "command": string,
  "exit_code": number,
  "stdout": string,
  "stderr": string,
  "duration_ms": number,
  "error": string | null
}
```

## Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad Request - Invalid input |
| 401 | Unauthorized - Authentication required |
| 403 | Forbidden - Operation not allowed |
| 404 | Not Found - Resource doesn't exist |
| 422 | Unprocessable Entity - Validation failed |
| 500 | Internal Server Error |
| 503 | Service Unavailable - Temporarily down |

## Rate Limiting

Rate limits may be applied in production:

- 100 requests per minute per IP
- 1000 requests per hour per IP

Rate limit headers are included in responses:

```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 95
X-RateLimit-Reset: 1640995200
```

## CORS

Cross-Origin Resource Sharing is configured for development. For production, update the allowed origins in `src/api/main.py`:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```
