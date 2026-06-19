"""Health check and monitoring API routes."""

import time
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends

from src.api.middleware.auth import get_current_user
from src.llm.router import LLMRouter
from src.models.schemas import SystemHealth
from src.tools.registry import get_registry
from src.utils.logging import get_logger

router = APIRouter(prefix="/health", tags=["health"])

_startup_time = time.time()
logger = get_logger(__name__)


@router.get("", response_model=SystemHealth)
async def health_check() -> SystemHealth:
    """Basic health check endpoint (no auth required)."""
    return SystemHealth(
        status="healthy",
        uptime_seconds=time.time() - _startup_time,
        version="1.0.0",
        checks={"api": True},
    )


@router.get("/detailed")
async def detailed_health(
    user: dict = Depends(get_current_user),
) -> Dict[str, Any]:
    """Detailed health check with component status."""
    from src.config import get_settings
    
    settings = get_settings()
    checks = {
        "api": True,
        "configuration": True,
        "tools_registered": len(get_registry()),
    }
    
    # Check LLM providers
    llm_router = LLMRouter()
    provider_health = await llm_router.health_check_all()
    checks["llm_providers"] = provider_health
    
    # Determine overall status
    status = "healthy"
    errors = []
    
    if not any(provider_health.values()):
        status = "degraded"
        errors.append("No LLM providers available")
    
    return {
        "status": status,
        "uptime_seconds": time.time() - _startup_time,
        "version": "1.0.0",
        "checks": checks,
        "errors": errors,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/ready")
async def readiness_probe() -> Dict[str, str]:
    """Kubernetes readiness probe."""
    return {"status": "ready"}


@router.get("/live")
async def liveness_probe() -> Dict[str, str]:
    """Kubernetes liveness probe."""
    return {"status": "alive"}


@router.get("/metrics")
async def prometheus_metrics(
    user: dict = Depends(get_current_user),
) -> str:
    """Prometheus-compatible metrics endpoint."""
    from prometheus_client import Counter, Gauge, generate_latest, CONTENT_TYPE_LATEST
    
    # Basic metrics
    uptime_gauge = Gauge("itops_uptime_seconds", "System uptime in seconds")
    uptime_gauge.set(time.time() - _startup_time)
    
    requests_counter = Counter("itops_requests_total", "Total requests")
    requests_counter.inc()
    
    return generate_latest()
