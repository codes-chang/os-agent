# Deployment Guide

This guide covers deploying the OS Agent in various environments.

## Table of Contents

1. [Local Development](#local-development)
2. [Docker Deployment](#docker-deployment)
3. [Production Deployment](#production-deployment)
4. [Kubernetes Deployment](#kubernetes-deployment)
5. [Security Considerations](#security-considerations)
6. [Monitoring and Logging](#monitoring-and-logging)

## Local Development

### Prerequisites

- Python 3.10+
- OpenAI API key
- SSH access to target servers

### Setup

```bash
# Clone and navigate
git clone <repository-url>
cd os-agent

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys and configuration
```

### Running

```bash
# Development server with auto-reload
uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

# CLI mode
python -m src.cli.main
```

## Docker Deployment

### Building the Image

```bash
docker build -t os-agent:latest .
```

### Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    openssh-client \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY src/ src/
COPY config/ config/

# Create non-root user
RUN useradd -m -u 1000 agentuser && \
    chown -R agentuser:agentuser /app
USER agentuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/api/v1/health')"

# Run application
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Running with Docker

```bash
# Basic run
docker run -d \
  --name os-agent \
  -p 8000:8000 \
  --env-file .env \
  -v ~/.ssh:/home/agentuser/.ssh:ro \
  os-agent:latest

# With custom configuration
docker run -d \
  --name os-agent \
  -p 8000:8000 \
  --env OPENAI_API_KEY=your_key \
  --mount type=bind,source=./config,target=/app/config \
  --mount type=bind,source=./data,target=/app/data \
  os-agent:latest
```

### Docker Compose

```yaml
version: '3.8'

services:
  os-agent:
    build: .
    ports:
      - "8000:8000"
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - SSH_HOSTNAME=${SSH_HOSTNAME}
      - SSH_PORT=${SSH_PORT}
      - SSH_USERNAME=${SSH_USERNAME}
    volumes:
      - ./config:/app/config:ro
      - ./data:/app/data
      - ~/.ssh:/home/agentuser/.ssh:ro
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health"]
      interval: 30s
      timeout: 10s
      retries: 3
```

## Production Deployment

### Environment Configuration

Create a production `.env` file:

```bash
# API Configuration
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4
LLM_TEMPERATURE=0.0
LLM_TIMEOUT=30

# SSH Configuration
SSH_HOSTNAME=your-server.example.com
SSH_PORT=22
SSH_USERNAME=os-agent
SSH_KEY_PATH=/run/secrets/ssh_key

# Security
CONFIRMATION_THRESHOLD=MEDIUM
ENABLE_LLM_FALLBACK=true
MAX_SESSION_DURATION=3600

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json
AUDIT_DB_PATH=/data/audit.db

# Server
HOST=0.0.0.0
PORT=8000
WORKERS=4
```

### Using Gunicorn

```bash
# Install gunicorn
pip install gunicorn

# Run with gunicorn
gunicorn src.api.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --access-logfile - \
  --error-logfile - \
  --log-level info
```

### Systemd Service

Create `/etc/systemd/system/os-agent.service`:

```ini
[Unit]
Description=OS Agent Service
After=network.target

[Service]
Type=notify
User=osagent
Group=osagent
WorkingDirectory=/opt/os-agent
Environment="PATH=/opt/os-agent/venv/bin"
EnvironmentFile=/etc/os-agent/env
ExecStart=/opt/os-agent/venv/bin/gunicorn \
    src.api.main:app \
    --workers 4 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:8000
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=5
PrivateTmp=true
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl enable os-agent
sudo systemctl start os-agent
sudo systemctl status os-agent
```

### Nginx Reverse Proxy

```nginx
upstream os_agent {
    server 127.0.0.1:8000;
}

server {
    listen 80;
    server_name agent.example.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name agent.example.com;

    ssl_certificate /etc/ssl/certs/agent.example.com.crt;
    ssl_certificate_key /etc/ssl/private/agent.example.com.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    location / {
        proxy_pass http://os_agent;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    location /ws {
        proxy_pass http://os_agent;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 3600s;
    }
}
```

## Kubernetes Deployment

### Deployment Manifest

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: os-agent-config
data:
  settings.yaml: |
    llm:
      model: "gpt-4"
      temperature: 0.0
    safety:
      confirmation_threshold: "MEDIUM"
---
apiVersion: v1
kind: Secret
metadata:
  name: os-agent-secrets
type: Opaque
stringData:
  OPENAI_API_KEY: "your-api-key"
  SSH_PRIVATE_KEY: |
    -----BEGIN OPENSSH PRIVATE KEY-----
    ...
    -----END OPENSSH PRIVATE KEY-----
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: os-agent
  labels:
    app: os-agent
spec:
  replicas: 2
  selector:
    matchLabels:
      app: os-agent
  template:
    metadata:
      labels:
        app: os-agent
    spec:
      containers:
      - name: os-agent
        image: os-agent:latest
        ports:
        - containerPort: 8000
          name: http
        env:
        - name: OPENAI_API_KEY
          valueFrom:
            secretKeyRef:
              name: os-agent-secrets
              key: OPENAI_API_KEY
        - name: SSH_KEY_PATH
          value: /run/secrets/ssh_key
        volumeMounts:
        - name: config
          mountPath: /app/config
          readOnly: true
        - name: ssh-key
          mountPath: /run/secrets
          readOnly: true
        - name: data
          mountPath: /app/data
        livenessProbe:
          httpGet:
            path: /api/v1/health
            port: http
          initialDelaySeconds: 10
          periodSeconds: 30
        readinessProbe:
          httpGet:
            path: /api/v1/health
            port: http
          initialDelaySeconds: 5
          periodSeconds: 10
        resources:
          requests:
            memory: "256Mi"
            cpu: "250m"
          limits:
            memory: "512Mi"
            cpu: "500m"
      volumes:
      - name: config
        configMap:
          name: os-agent-config
      - name: ssh-key
        secret:
          secretName: os-agent-secrets
          items:
          - key: SSH_PRIVATE_KEY
            path: ssh_key
            mode: 0600
      - name: data
        persistentVolumeClaim:
          claimName: os-agent-data
---
apiVersion: v1
kind: Service
metadata:
  name: os-agent
spec:
  selector:
    app: os-agent
  ports:
  - port: 80
    targetPort: http
    name: http
  type: ClusterIP
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: os-agent-data
spec:
  accessModes:
  - ReadWriteOnce
  resources:
    requests:
      storage: 1Gi
```

### Deploy to Kubernetes

```bash
# Apply manifests
kubectl apply -f k8s/

# Check status
kubectl get pods -l app=os-agent
kubectl logs -f deployment/os-agent

# Port forward for testing
kubectl port-forward svc/os-agent 8000:80
```

## Security Considerations

### SSH Key Management

1. **Use dedicated SSH keys** for the agent
2. **Restrict key permissions** on target servers
3. **Use ssh-agent** for key management in production
4. **Rotate keys regularly**

Example authorized_keys restriction:

```
command="internal-sftp" ssh-rsa AAAAB3... agent@controller
```

### Network Security

1. **Use VPNs** for server access
2. **Firewall rules** to limit agent access
3. **Network segmentation** for production environments

### Application Security

1. **API Key Rotation**: Regularly rotate OpenAI API keys
2. **Rate Limiting**: Implement rate limiting on the API
3. **Input Validation**: All inputs validated before execution
4. **Audit Logging**: Enable comprehensive audit logging

### Secrets Management

Use a secrets manager for production:

- **HashiCorp Vault**
- **AWS Secrets Manager**
- **Azure Key Vault**
- **Kubernetes Secrets**

## Monitoring and Logging

### Health Checks

The agent provides a health endpoint:

```bash
curl http://localhost:8000/api/v1/health
```

Response:

```json
{
  "status": "healthy",
  "version": "0.1.0",
  "uptime": 3600,
  "services": {
    "ssh": "connected",
    "database": "connected",
    "llm": "available"
  }
}
```

### Metrics

Consider exposing metrics for Prometheus:

```python
# Add to src/api/main.py
from prometheus_client import Counter, Histogram

operation_counter = Counter('operations_total', 'Total operations', ['intent', 'status'])
operation_duration = Histogram('operation_duration_seconds', 'Operation duration')
```

### Logging

Configure structured logging in production:

```python
# In config/settings.yaml
logging:
  version: 1
  formatters:
    json:
      class: pythonjsonlogger.jsonlogger.JsonFormatter
  handlers:
    console:
      class: logging.StreamHandler
      formatter: json
      stream: ext://sys.stdout
  root:
    level: INFO
    handlers: [console]
```

### Audit Log Analysis

Query audit logs for analysis:

```python
import asyncio
from src.storage.audit import get_audit_logger

async def analyze_operations():
    logger = get_audit_logger()
    await logger.initialize()

    # Get stats
    stats = await logger.get_stats()
    print(f"Total operations: {stats['total_entries']}")
    print(f"By intent: {stats['by_intent']}")
    print(f"Error rate: {stats['error_count'] / stats['total_entries']}")
```

## Troubleshooting

### Common Issues

**SSH Connection Failures**

```bash
# Test SSH connection manually
ssh -i /path/to/key user@host

# Check SSH key permissions
chmod 600 /path/to/key
```

**API Key Issues**

```bash
# Verify API key
curl -H "Authorization: Bearer $OPENAI_API_KEY" \
  https://api.openai.com/v1/models
```

**Database Issues**

```bash
# Check database location
ls -la ~/.os-agent/audit.db

# Reset database (WARNING: deletes all logs)
rm ~/.os-agent/audit.db
```

### Debug Mode

Enable debug logging:

```bash
LOG_LEVEL=DEBUG python -m src.api.main
```

## Backup and Recovery

### Backup Audit Database

```bash
# Backup
cp ~/.os-agent/audit.db ~/.os-agent/backup/audit-$(date +%Y%m%d).db

# Automated backup script
#!/bin/bash
BACKUP_DIR="/backup/os-agent"
mkdir -p "$BACKUP_DIR"
sqlite3 ~/.os-agent/audit.db ".backup $BACKUP_DIR/audit-$(date +%Y%m%d-%H%M%S).db"
```

### Recovery

```bash
# Restore from backup
cp ~/.os-agent/backup/audit-20240101.db ~/.os-agent/audit.db
```

## Upgrade Procedure

```bash
# Backup current version
cp -r os-agent os-agent-backup

# Pull latest code
git pull origin main

# Update dependencies
pip install -r requirements.txt --upgrade

# Restart service
sudo systemctl restart os-agent

# Verify
curl http://localhost:8000/api/v1/health
```
