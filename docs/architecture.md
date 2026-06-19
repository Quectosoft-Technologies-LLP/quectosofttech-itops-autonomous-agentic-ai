# ITOps AI Agent - Architecture Documentation

## System Overview

The ITOps AI Agent is built on a modular, event-driven architecture with clear separation of concerns and extensive safety mechanisms.

## Component Architecture

### 1. API Layer

FastAPI-based REST API providing:
- **Synchronous execution**: `POST /agents/execute`
- **Streaming execution**: `POST /agents/execute/stream` (SSE)
- **Workflow orchestration**: `POST /agents/workflow`
- **Approval management**: `/approvals/*`
- **Health checks**: `/health/*`

Middleware stack:
- Structured logging
- CORS handling
- Rate limiting
- JWT/API key authentication

### 2. Agent Core

#### ReAct Reasoning Loop
```
User Query → Planning → Tool Selection → Execution → Observation → Reflection → [Loop or Complete]
```

Key features:
- **Planning**: LLM generates step-by-step execution plan
- **Tool Selection**: Dynamic tool choice based on context
- **Execution**: Async tool execution with timeout handling
- **Observation**: Result analysis and state tracking
- **Reflection**: Self-correction and approach adjustment

#### Memory System
- **Working Memory**: Recent actions and observations (configurable size)
- **Episodic Memory**: Historical data for context retrieval
- **Summarization**: Automatic summarization when memory is full

### 3. LLM Abstraction Layer

Provider-agnostic interface supporting:
- **OpenAI** (GPT-4, GPT-3.5)
- **Anthropic** (Claude 3 family)
- **Google** (Gemini)
- **Azure OpenAI**
- **Local models** (Ollama, vLLM, LM Studio)

Features:
- Automatic fallback between providers
- Health checking and circuit breaking
- Token budget management
- Request routing and load balancing

### 4. Tool System

Plugin-based architecture with 25+ built-in tools:

| Category | Count | Examples |
|----------|-------|----------|
| Monitoring | 7 | check_system_health, get_cpu_usage |
| Process | 5 | restart_service, kill_process |
| File | 8 | read_file, tail_log_file |
| Network | 6 | ping_host, check_ssl_certificate |

Tool features:
- Schema validation
- Risk classification
- Timeout handling
- Execution metrics

### 5. Human-in-the-Loop

Three-tier approval system:

```
Confidence >= 90% → Auto-approve
Confidence < 90% → Human approval (Slack/Email)
Critical Risk → Always human approval
```

Escalation workflow:
1. Initial request → Primary contacts
2. Timeout (15 min) → Escalation Level 1
3. Timeout → Escalation Level 2
4. Max level → Auto-reject

### 6. Guardrails

Multi-layer safety:
1. **Input validation**: Parameter type and range checking
2. **Pattern detection**: Block dangerous commands
3. **Path protection**: Restrict sensitive filesystem locations
4. **Resource limits**: Prevent excessive consumption
5. **Prompt injection**: Detect and block injection attempts

## Data Flow

### Task Execution Flow
```
1. Client POST /agents/execute
2. Request validated and authenticated
3. Agent initializes memory and context
4. ReAct loop begins:
   a. LLM generates plan/thought
   b. Tools selected and guardrails applied
   c. Approval requested if needed
   d. Tools executed
   e. Results observed
   f. Loop or complete
5. Response returned to client
6. Metrics recorded
```

### Approval Flow
```
1. Tool execution requires approval
2. ApprovalManager creates request
3. Notifications sent (Slack/Email)
4. Wait for human response (with timeout)
5. On response: proceed or reject
6. On timeout: escalate or auto-reject
```

## Deployment Patterns

### Docker Compose (Development)
```
API → PostgreSQL + Redis + Prometheus + Grafana
```

### Kubernetes (Production)
```
Ingress → Service → Deployment (2+ replicas)
                ↓
           PostgreSQL (external or StatefulSet)
           Redis (external or StatefulSet)
           Prometheus + Grafana
```

### Scaling
- **Horizontal**: HPA based on CPU/Memory (2-10 replicas)
- **Vertical**: Resource requests/limits per pod
- **Database**: Connection pooling
- **Cache**: Redis clustering

## Security Considerations

1. **Authentication**: JWT tokens and API keys
2. **Authorization**: Role-based access control
3. **Input sanitization**: Command and path validation
4. **Network security**: TLS, rate limiting
5. **Secret management**: Kubernetes secrets
6. **Audit logging**: All actions logged with trace IDs

## Monitoring

### Metrics
- `itops_tasks_total` - Task execution counter
- `itops_task_duration_seconds` - Execution duration histogram
- `itops_approvals_pending` - Pending approvals gauge
- `itops_llm_requests_total` - LLM request counter
- `itops_llm_latency_seconds` - LLM latency histogram

### Alerts
- High error rate (> 5%)
- Approval queue depth (> 10)
- LLM provider health degradation
- High response latency (> 30s)

## Performance

### Benchmarks
- API response time: < 100ms (health), < 5s (task start)
- LLM response: 2-10s depending on provider
- Tool execution: 100ms - 30s depending on tool
- Throughput: 100+ concurrent tasks

### Optimization
- Async/await throughout
- Connection pooling (DB, Redis, HTTP)
- Circuit breaking for LLM providers
- Response caching where appropriate
