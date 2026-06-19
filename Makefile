# ==========================================
# ITOps AI Agent - Makefile
# ==========================================

.PHONY: help install dev-install lint format test test-unit test-integration docker-build docker-run k8s-deploy clean

PYTHON := python3.12
PIP := pip
PYTEST := pytest
DOCKER_IMAGE := itops-ai-agent
NAMESPACE := itops-agent

help:
	@echo "ITOps AI Agent - Available Commands:"
	@echo ""
	@echo "  make install         Install production dependencies"
	@echo "  make dev-install     Install development dependencies"
	@echo "  make lint            Run all linters (ruff, mypy, bandit)"
	@echo "  make format          Format code with black and ruff"
	@echo "  make test            Run all tests"
	@echo "  make test-unit       Run unit tests only"
	@echo "  make test-integration Run integration tests only"
	@echo "  make coverage        Run tests with coverage report"
	@echo "  make docker-build    Build Docker image"
	@echo "  make docker-run      Run with docker-compose (development)"
	@echo "  make docker-prod     Run with docker-compose (production)"
	@echo "  make k8s-deploy      Deploy to Kubernetes"
	@echo "  make k8s-delete      Remove from Kubernetes"
	@echo "  make migrate         Run database migrations"
	@echo "  make clean           Clean up cache files"
	@echo "  make run             Run development server"
	@echo ""

# Installation
install:
	$(PIP) install -e "."

dev-install:
	$(PIP) install -e ".[dev]"

# Code Quality
lint:
	ruff check src/ tests/
	mypy src/ --ignore-missing-imports
	bandit -r src/ -ll

format:
	black src/ tests/
	ruff check --fix src/ tests/

# Testing
test:
	$(PYTEST) tests/ -v --tb=short

test-unit:
	$(PYTEST) tests/unit -v --tb=short

test-integration:
	$(PYTEST) tests/integration -v --tb=short

coverage:
	$(PYTEST) tests/ --cov=src --cov-report=html --cov-report=term-missing

# Development Server
run:
	uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Docker
docker-build:
	docker build -f deployments/docker/Dockerfile -t $(DOCKER_IMAGE):latest .

docker-run:
	docker-compose -f deployments/docker/docker-compose.yml up -d

docker-logs:
	docker-compose -f deployments/docker/docker-compose.yml logs -f

docker-stop:
	docker-compose -f deployments/docker/docker-compose.yml down

docker-prod:
	docker-compose -f deployments/docker/docker-compose.prod.yml up -d

# Kubernetes
k8s-deploy:
	kubectl apply -f deployments/kubernetes/namespace.yaml
	kubectl apply -f deployments/kubernetes/configmap.yaml
	kubectl apply -f deployments/kubernetes/secret.yaml
	kubectl apply -f deployments/kubernetes/rbac.yaml
	kubectl apply -f deployments/kubernetes/deployment.yaml
	kubectl apply -f deployments/kubernetes/service.yaml
	kubectl apply -f deployments/kubernetes/hpa.yaml
	kubectl apply -f deployments/kubernetes/ingress.yaml
	kubectl rollout status deployment/$(DOCKER_IMAGE) -n $(NAMESPACE)

k8s-delete:
	kubectl delete -f deployments/kubernetes/ --ignore-not-found=true

k8s-logs:
	kubectl logs -l app.kubernetes.io/name=$(DOCKER_IMAGE) -n $(NAMESPACE) --tail=100 -f

k8s-scale:
	kubectl scale deployment/$(DOCKER_IMAGE) --replicas=$(REPLICAS) -n $(NAMESPACE)

# Database
migrate:
	alembic upgrade head

migrate-create:
	alembic revision --autogenerate -m "$(MESSAGE)"

# Utilities
clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name ".coverage" -delete
	rm -rf htmlcov/ .pytest_cache/ .mypy_cache/

setup-hooks:
	pre-commit install

# CI/CD Simulation
ci: lint test docker-build
	@echo "CI pipeline complete"

# Load testing
load-test:
	locust -f tests/load/locustfile.py --host=http://localhost:8000
