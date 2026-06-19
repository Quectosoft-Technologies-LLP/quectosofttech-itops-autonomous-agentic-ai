# ITOps AI Agent - Deployment Guide

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Local Development](#local-development)
3. [Docker Deployment](#docker-deployment)
4. [Kubernetes Deployment](#kubernetes-deployment)
5. [Cloud Deployment](#cloud-deployment)
6. [Configuration](#configuration)
7. [Security](#security)
8. [Troubleshooting](#troubleshooting)

## Prerequisites

### Required

- Python 3.11+
- Docker 24.0+ (for containerized deployment)
- Kubernetes 1.28+ (for production)
- LLM API key (at least one provider)

### Optional

- PostgreSQL 16+ (or use Docker)
- Redis 7+ (or use Docker)
- Prometheus + Grafana (for monitoring)

## Local Development

### Quick Start

```bash
# Clone repository
git clone https://github.com/your-org/itops-ai-agent.git
cd itops-ai-agent

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install with dev dependencies
pip install -e ".[dev]"

# Copy and configure environment
cp .env.example .env
# Edit .env - add your API keys

# Run development server
make run
```

### Database Setup

```bash
# PostgreSQL via Docker
docker run -d \
  --name itops-postgres \
  -e POSTGRES_USER=itops \
  -e POSTGRES_PASSWORD=itops_password \
  -e POSTGRES_DB=itops_agent \
  -p 5432:5432 \
  postgres:16-alpine

# Redis via Docker
docker run -d \
  --name itops-redis \
  -p 6379:6379 \
  redis:7-alpine

# Run migrations
make migrate
```

### Verification

```bash
# Health check
curl http://localhost:8000/health

# Execute test task
curl -X POST http://localhost:8000/agents/execute \
  -H "Content-Type: application/json" \
  -d '{"query": "Check disk space"}'
```

## Docker Deployment

### Development Stack

```bash
# Start all services
make docker-run

# View logs
make docker-logs

# Stop services
make docker-stop
```

Services included:
- API server (port 8000)
- PostgreSQL (port 5432)
- Redis (port 6379)
- Prometheus (port 9090)
- Grafana (port 3000)

### Production Stack

```bash
# Configure production environment
cp .env.example .env.prod
# Edit .env.prod with production values

# Load environment
export $(cat .env.prod | xargs)

# Start production stack
make docker-prod
```

### Custom Build

```bash
# Build with custom tag
docker build -f deployments/docker/Dockerfile -t my-registry/itops-ai-agent:v1.0 .

# Push to registry
docker push my-registry/itops-ai-agent:v1.0
```

## Kubernetes Deployment

### Prerequisites

- Kubernetes cluster (1.28+)
- kubectl configured
- Container registry access
- cert-manager (for TLS)
- NGINX Ingress Controller

### Quick Deploy

```bash
# Update image in deployment
sed -i 's|itops-ai-agent:latest|your-registry/itops-ai-agent:v1.0|g' deployments/kubernetes/deployment.yaml

# Apply all manifests
kubectl apply -f deployments/kubernetes/

# Check deployment status
kubectl get pods -n itops-agent -w

# View logs
kubectl logs -l app.kubernetes.io/name=itops-ai-agent -n itops-agent -f
```

### Step-by-Step

#### 1. Namespace and RBAC

```bash
kubectl apply -f deployments/kubernetes/namespace.yaml
kubectl apply -f deployments/kubernetes/rbac.yaml
```

#### 2. Configuration

```bash
# Apply ConfigMap
kubectl apply -f deployments/kubernetes/configmap.yaml

# Create secrets (do NOT commit this file)
kubectl create secret generic itops-secrets \
  --from-literal=APP_SECRET_KEY=$(openssl rand -hex 32) \
  --from-literal=OPENAI_API_KEY=sk-... \
  --from-literal=DATABASE_URL=postgresql+asyncpg://... \
  --from-literal=REDIS_URL=redis://... \
  -n itops-agent
```

#### 3. Application

```bash
kubectl apply -f deployments/kubernetes/deployment.yaml
kubectl apply -f deployments/kubernetes/service.yaml
kubectl apply -f deployments/kubernetes/hpa.yaml
```

#### 4. Ingress

```bash
# Update ingress hostname
sed -i 's/itops-agent.your-domain.com/your-actual-domain.com/g' deployments/kubernetes/ingress.yaml

kubectl apply -f deployments/kubernetes/ingress.yaml
```

### Scaling

```bash
# Manual scaling
kubectl scale deployment itops-agent --replicas=5 -n itops-agent

# View HPA
kubectl get hpa -n itops-agent

# Check metrics
kubectl top pods -n itops-agent
```

### Updates

```bash
# Rolling update
kubectl set image deployment/itops-agent \
  api=your-registry/itops-ai-agent:v1.1 \
  -n itops-agent

# Monitor rollout
kubectl rollout status deployment/itops-agent -n itops-agent

# Rollback if needed
kubectl rollout undo deployment/itops-agent -n itops-agent
```

## Cloud Deployment

### AWS

#### EKS Deployment

```bash
# Create EKS cluster
eksctl create cluster --name itops-agent --region us-east-1 --node-type t3.large --nodes 3

# Deploy
kubectl apply -f deployments/kubernetes/

# Create ALB Ingress
# Update ingress.yaml with ALB annotations
kubectl apply -f deployments/kubernetes/ingress.yaml

# Use RDS for PostgreSQL
# Use ElastiCache for Redis
# Update secrets with endpoint URLs
```

#### ECS Deployment

```bash
# Create ECS cluster
aws ecs create-cluster --cluster-name itops-agent

# Register task definition
aws ecs register-task-definition --cli-input-json file://deployments/aws/ecs-task-definition.json

# Create service
aws ecs create-service \
  --cluster itops-agent \
  --service-name itops-agent \
  --task-definition itops-agent:1 \
  --desired-count 2 \
  --launch-type FARGATE
```

### Azure

#### AKS Deployment

```bash
# Create AKS cluster
az aks create --resource-group myRG --name itops-agent --node-count 3 --enable-cluster-autoscaler --min-count 2 --max-count 10

# Get credentials
az aks get-credentials --resource-group myRG --name itops-agent

# Deploy
kubectl apply -f deployments/kubernetes/
```

### GCP

#### GKE Deployment

```bash
# Create GKE cluster
gcloud container clusters create itops-agent \
  --zone us-central1-a \
  --num-nodes 3 \
  --enable-autoscaling \
  --min-nodes 2 \
  --max-nodes 10

# Get credentials
gcloud container clusters get-credentials itops-agent --zone us-central1-a

# Deploy
kubectl apply -f deployments/kubernetes/
```

## Configuration

### Environment Variables

See `.env.example` for all available options. Key configurations:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `APP_ENV` | No | `development` | Environment name |
| `APP_SECRET_KEY` | Yes | - | JWT signing key |
| `DATABASE_URL` | Yes* | - | PostgreSQL connection string |
| `REDIS_URL` | Yes* | - | Redis connection string |
| `DEFAULT_LLM_PROVIDER` | No | `openai` | Default LLM provider |
| `DEFAULT_LLM_MODEL` | No | `gpt-4o` | Default model |
| `OPENAI_API_KEY` | Yes** | - | OpenAI API key |
| `APPROVAL_THRESHOLD` | No | `0.9` | Auto-approval confidence threshold |
| `LOG_LEVEL` | No | `INFO` | Logging level |

*Required for production, optional for development
**Required if using OpenAI

### Feature Flags

| Flag | Default | Description |
|------|---------|-------------|
| `FEATURE_AUTOREMEDIATE` | `true` | Enable auto-remediation |
| `FEATURE_PREDICTIVE_ALERTS` | `false` | Enable predictive alerting |
| `FEATURE_COST_OPTIMIZATION` | `true` | Enable cost optimization |
| `FEATURE_SECURITY_SCANNING` | `true` | Enable security scanning |

## Security

### Authentication

Two methods supported:
1. **JWT Tokens**: For web UI integration
2. **API Keys**: For service-to-service communication

```bash
# Generate API key
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Configure
ADMIN_API_KEYS="key1,key2,key3"
```

### Network Security

```yaml
# Kubernetes NetworkPolicy
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: itops-agent
  namespace: itops-agent
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: itops-ai-agent
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              name: ingress-nginx
      ports:
        - protocol: TCP
          port: 8000
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              name: itops-agent
      ports:
        - protocol: TCP
          port: 5432
        - protocol: TCP
          port: 6379
```

### Secret Management

```bash
# Kubernetes (recommended)
kubectl create secret generic itops-secrets --from-env-file=.env.secrets -n itops-agent

# AWS Secrets Manager
aws secretsmanager create-secret --name itops-agent --secret-string file://.env.secrets

# Azure Key Vault
az keyvault secret set --vault-name my-vault --name itops-agent --file .env.secrets

# GCP Secret Manager
gcloud secrets create itops-agent --data-file=.env.secrets
```

## Troubleshooting

### Common Issues

#### API won't start

```bash
# Check logs
kubectl logs -l app.kubernetes.io/name=itops-ai-agent -n itops-agent

# Common causes:
# 1. Missing environment variables
kubectl get configmap itops-config -n itops-agent -o yaml
kubectl get secret itops-secrets -n itops-agent -o yaml

# 2. Database connection issue
# Verify DATABASE_URL is correct
# Check network connectivity
kubectl exec -it deploy/itops-agent -n itops-agent -- python -c "
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
async def test():
    engine = create_async_engine('YOUR_DATABASE_URL')
    async with engine.connect() as conn:
        result = await conn.execute('SELECT 1')
        print(result.fetchone())
asyncio.run(test())
"
```

#### LLM provider errors

```bash
# Check provider health
curl http://localhost:8000/health/detailed

# Test specific provider
python -c "
import asyncio
from src.llm.router import LLMRouter
async def test():
    router = LLMRouter()
    health = await router.health_check_all()
    print(health)
asyncio.run(test())
"
```

#### High memory usage

```bash
# Check pod memory
kubectl top pods -n itops-agent

# Review HPA settings
kubectl get hpa itops-agent -n itops-agent -o yaml

# Check for memory leaks in logs
kubectl logs -l app.kubernetes.io/name=itops-ai-agent -n itops-agent | grep -i memory
```

#### Approval workflow not working

```bash
# Check approval configuration
kubectl get configmap itops-config -n itops-agent -o jsonpath='{.data.APPROVAL_THRESHOLD}'

# Check Slack webhook
kubectl get secret itops-secrets -n itops-agent -o jsonpath='{.data.SLACK_WEBHOOK_URL}' | base64 -d

# Test approval endpoint
curl http://localhost:8000/approvals/pending
```

### Getting Help

- Check logs: `kubectl logs -n itops-agent -l app.kubernetes.io/name=itops-ai-agent`
- Check events: `kubectl get events -n itops-agent --sort-by='.lastTimestamp'`
- Enable debug logging: Set `LOG_LEVEL=DEBUG` in ConfigMap
- Open an issue: [GitHub Issues](https://github.com/your-org/itops-ai-agent/issues)
