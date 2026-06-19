<div align="center">

# ⚙️ ITOps AI Agent
## Autonomous Agentic AI for IT Operations

### *A production-ready IT operations agent that automates diagnostics, remediation, and operational workflows with human approvals, layered safety guardrails, and flexible hosted or local LLM support.*

[![CI](https://github.com/your-org/itops-ai-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/itops-ai-agent/actions/workflows/ci.yml)
[![CD](https://github.com/your-org/itops-ai-agent/actions/workflows/cd.yml/badge.svg)](https://github.com/your-org/itops-ai-agent/actions/workflows/cd.yml)
[![License: QSAL-1.0](https://img.shields.io/badge/License-QSAL--1.0-01696f.svg?style=flat-square)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Docker](https://img.shields.io/badge/Runtime-Docker-2496ED?style=flat-square&logo=docker&logoColor=white)](https://www.docker.com)
[![Kubernetes](https://img.shields.io/badge/Deploy-Kubernetes-326CE5?style=flat-square&logo=kubernetes&logoColor=white)](https://kubernetes.io)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-brightgreen.svg?style=flat-square)](CONTRIBUTING.md)

<br/>

**Author:** [Subrit Dikshit](mailto:subrit@quectosofttech.com)
**Email:** subrit@gmail.com · subrit@quectosofttech.com
**Project:** ITOps AI Agent

<br/>

> **Run natural-language IT operations tasks through a guarded autonomous agent that can inspect systems, execute workflows, request human approvals for risky actions, and integrate with hosted or local LLM backends.**

<br/>

[🚀 Quick Start](#-quick-start) · [🏗️ Architecture](#️-architecture) · [🧩 Capabilities](#-capabilities) · [📦 Deployment](#-deployment) · [📁 Repository Structure](#-repository-structure) · [🤝 Contributing](#-contributing) · [📄 License](#-license)

</div>

---

## ✨ What Makes This Different

| Feature | Description |
|---|---|
| 🤖 **Autonomous IT Operations** | ReAct-style reasoning enables the agent to plan, execute, observe, and adapt across multi-step IT operations workflows |
| 🔌 **Multi-Provider LLM Support** | Supports OpenAI, Anthropic Claude, Google Gemini, Azure OpenAI, and local runtimes such as Ollama, vLLM, and LM Studio |
| 👨‍💼 **Human-in-the-Loop Approvals** | Low-confidence, high-risk, and destructive actions are routed into explicit approval workflows before execution |
| 🧰 **25+ Built-in Tools** | Covers monitoring, process management, file operations, and network diagnostics |
| 🔒 **Layered Guardrails** | Blocks dangerous commands, protects sensitive paths, limits resources, and filters malicious prompts |
| 📈 **Production-Ready Stack** | Includes Docker, Kubernetes, CI/CD pipelines, structured logging, metrics, and tracing hooks |

---

## 🏗️ Architecture

```text
┌─────────────────────────────────────────────────────────────┐
│                        API Layer (FastAPI)                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │  Agents  │  │Approvals │  │  Health  │  │  Metrics │   │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘   │
└───────┼─────────────┼─────────────┼─────────────┼──────────┘
        │             │             │             │
┌───────▼─────────────▼─────────────▼─────────────▼──────────┐
│                        Agent Core                          │
│  ┌──────────────────────────────────────────────────────┐  │
│  │              ReAct Reasoning Loop                    │  │
│  │  Planning → Tool Execution → Observation → Reflection│  │
│  └──────────────────────────────────────────────────────┘  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │  Memory  │  │Guardrails│  │ Approval │  │   LLM    │   │
│  │ (Hybrid) │  │ (Multi)  │  │ Manager  │  │ Router   │   │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘   │
└────────────────────────────────────────────────────────────┘
        │
┌───────▼────────────────────────────────────────────────────┐
│                    Tool Layer (25+ Tools)                 │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │Monitoring│  │ Process  │  │   File   │  │ Network  │  │
│  │   (7)    │  │   (5)    │  │   (8)    │  │   (6)    │  │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │
└────────────────────────────────────────────────────────────┘
```

### Approval Logic

| Condition | Behaviour |
|---|---|
| Confidence >= 90% | Action may be auto-approved |
| Confidence < 90% | Human approval is required |
| High or critical risk tools | Approval is always required |
| Destructive operations | Approval is always required |

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Docker and Docker Compose for containerized workflows
- Kubernetes cluster for production deployment
- LLM API key for a hosted provider, or a compatible local model runtime

### 1 — Installation

```bash
git clone https://github.com/your-org/itops-ai-agent.git
cd itops-ai-agent

python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -e ".[dev]"

cp .env.example .env
# Edit .env with provider credentials and runtime settings
```

### 2 — Run Locally

```bash
make run
# or
make docker-run
```

API docs are available at `http://localhost:8000/docs`.

### 3 — Execute Your First Task

```bash
curl -X POST http://localhost:8000/agents/execute \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Check system health and report any issues",
    "max_steps": 10
  }'
```

### 4 — Respond to Approvals

```bash
curl -X POST http://localhost:8000/approvals/{approval_id}/respond \
  -H "Content-Type: application/json" \
  -d '{"approve": true, "comment": "Approved, maintenance window active"}'
```

---

## 🧩 Capabilities

### API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/health/detailed` | Component-level health status |
| POST | `/agents/execute` | Execute a single IT operations task |
| POST | `/agents/execute/stream` | Execute with streaming responses |
| POST | `/agents/workflow` | Run a multi-step workflow |
| GET | `/agents/tasks/active` | List active tasks |
| GET | `/approvals/pending` | List pending approvals |
| POST | `/approvals/{id}/respond` | Approve or reject an action |
| GET | `/version` | API version and feature metadata |

### LLM Provider Configuration

#### OpenAI

```env
DEFAULT_LLM_PROVIDER=openai
DEFAULT_LLM_MODEL=gpt-4o
OPENAI_API_KEY=sk-...
```

#### Anthropic Claude

```env
DEFAULT_LLM_PROVIDER=anthropic
DEFAULT_LLM_MODEL=claude-3-sonnet-20240229
ANTHROPIC_API_KEY=sk-ant-...
```

#### Google Gemini

```env
DEFAULT_LLM_PROVIDER=google
DEFAULT_LLM_MODEL=gemini-pro
GOOGLE_API_KEY=...
```

#### Azure OpenAI

```env
DEFAULT_LLM_PROVIDER=azure_openai
DEFAULT_LLM_MODEL=gpt-4o-deployment
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
```

#### Local Models

```env
DEFAULT_LLM_PROVIDER=local
DEFAULT_LLM_MODEL=llama2
LOCAL_LLM_BASE_URL=http://localhost:11434/v1
LOCAL_LLM_ENABLED=true
```

### Tool Categories

| Category | Tools |
|---|---|
| Monitoring | `check_system_health`, `get_disk_usage`, `get_memory_usage`, `get_cpu_usage`, `get_process_list`, `get_service_status`, `get_system_logs` |
| Process Management | `restart_service`, `start_service`, `stop_service`, `kill_process`, `run_command` |
| File Operations | `read_file`, `write_file`, `list_directory`, `check_file_exists`, `get_file_size`, `tail_log_file`, `find_files`, `check_disk_space` |
| Network | `ping_host`, `check_port`, `dns_lookup`, `get_network_connections`, `curl_request`, `check_ssl_certificate` |

### Safety Layers

1. Command sanitization for dangerous shell patterns.
2. Sensitive path protection for high-risk system locations.
3. Resource limits for CPU, memory, and disk usage.
4. Prompt injection filtering on user instructions.
5. Human approval gates for destructive or high-risk actions.

---

## 📦 Deployment

### Docker Compose

```bash
make docker-run
# Development stack: API, PostgreSQL, Redis, Prometheus, Grafana
```

### Production Compose

```bash
cp .env.example .env
# Edit production secrets and values
make docker-prod
```

### Kubernetes

```bash
make k8s-deploy

# Or manually
kubectl apply -f deployments/kubernetes/namespace.yaml
kubectl apply -f deployments/kubernetes/configmap.yaml
kubectl apply -f deployments/kubernetes/secret.yaml
kubectl apply -f deployments/kubernetes/rbac.yaml
kubectl apply -f deployments/kubernetes/deployment.yaml
kubectl apply -f deployments/kubernetes/service.yaml
kubectl apply -f deployments/kubernetes/hpa.yaml
kubectl apply -f deployments/kubernetes/ingress.yaml
```

### Observability

```env
LOG_LEVEL=INFO
LOG_FORMAT=json
TRACING_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317
```

Prometheus-style metrics are exposed at `/health/metrics`.

---

## 📁 Repository Structure

```text
itops-ai-agent/
├── src/
│   ├── agents/              # Agent implementations
│   ├── api/                 # FastAPI routes and middleware
│   ├── core/                # Guardrails and safety
│   ├── human_in_loop/       # Approval workflow
│   ├── llm/                 # LLM provider abstractions
│   ├── models/              # Pydantic schemas and enums
│   ├── tools/               # IT operations tools
│   │   ├── system/          # System monitoring tools
│   │   ├── cloud/           # Cloud provider tools
│   │   ├── security/        # Security tools
│   │   └── network/         # Network diagnostic tools
│   ├── utils/               # Utilities
│   ├── config.py            # Configuration management
│   └── main.py              # Application entry point
├── tests/
│   ├── unit/                # Unit tests
│   └── integration/         # Integration tests
├── deployments/
│   ├── docker/              # Docker configurations
│   ├── kubernetes/          # Kubernetes manifests
│   └── terraform/           # Infrastructure as code
├── .github/workflows/       # CI/CD pipelines
├── docs/                    # Documentation
├── pyproject.toml           # Project configuration
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── LICENSE
└── README.md
```

---

## 🛠️ Development

```bash
make dev-install
make setup-hooks
make test
make lint
make format
make docker-build
```

### CI/CD Workflows

| Workflow | Purpose |
|---|---|
| `ci.yml` | Linting, unit and integration tests, security scanning, and Docker build verification |
| `cd.yml` | Multi-arch image build, registry publish, staging deploys, and production release deployments |

---

## 🤝 Contributing

1. Fork the repository.
2. Create a branch: `git checkout -b feature/amazing-feature`.
3. Make changes and validate with `make test`.
4. Commit with a clear message.
5. Push the branch and open a pull request.

See [CONTRIBUTING.md](CONTRIBUTING.md) for full contribution guidance and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for community standards.

---

## 📄 License

This repository uses **QSAL-1.0**. Free use is permitted for students, hobbyists, researchers, educators, non-profits, and open-source developers, while commercial use requires sponsorship or a paid license. See [LICENSE](LICENSE) for full terms.

---

## 📬 Support

| Channel | Details |
|---|---|
| Documentation | [docs/README.md](docs/) |
| Issues | [GitHub Issues](https://github.com/your-org/itops-ai-agent/issues) |
| Discussions | [GitHub Discussions](https://github.com/your-org/itops-ai-agent/discussions) |
| Commercial licensing | subrit@quectosofttech.com |

---

<div align="center">

Built for modern IT operations teams that want safe automation, transparent approvals, and production-ready agentic workflows.

</div>
