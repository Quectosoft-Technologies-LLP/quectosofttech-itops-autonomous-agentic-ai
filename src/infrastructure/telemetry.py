"""Observability and telemetry configuration."""

from contextlib import contextmanager
from typing import Any, Dict, Optional

from prometheus_client import Counter, Gauge, Histogram, Info, generate_latest, CONTENT_TYPE_LATEST

from src.config import get_settings
from src.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

# Prometheus metrics
AGENT_INFO = Info("itops_agent", "ITOps AI Agent information")
TASKS_TOTAL = Counter("itops_tasks_total", "Total tasks executed", ["status"])
TASKS_DURATION = Histogram(
    "itops_task_duration_seconds",
    "Task execution duration",
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0],
)
APPROVALS_TOTAL = Counter("itops_approvals_total", "Total approvals", ["status"])
APPROVALS_PENDING = Gauge("itops_approvals_pending", "Pending approvals")
TOOL_EXECUTIONS = Counter("itops_tool_executions_total", "Tool executions", ["tool", "status"])
LLM_REQUESTS = Counter("itops_llm_requests_total", "LLM requests", ["provider", "status"])
LLM_LATENCY = Histogram(
    "itops_llm_latency_seconds",
    "LLM request latency",
    ["provider"],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0],
)


def configure_telemetry() -> None:
    """Configure telemetry components."""
    AGENT_INFO.info({"version": "1.0.0"})
    
    if settings.monitoring.tracing_enabled:
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
            
            provider = TracerProvider()
            processor = BatchSpanProcessor(
                OTLPSpanExporter(endpoint=settings.monitoring.otel_exporter_otlp_endpoint)
            )
            provider.add_span_processor(processor)
            trace.set_tracer_provider(provider)
            
            logger.info("tracing_enabled", endpoint=settings.monitoring.otel_exporter_otlp_endpoint)
        except Exception as e:
            logger.warning("tracing_setup_failed", error=str(e))


@contextmanager
def task_timer():
    """Context manager to time task execution."""
    import time
    start = time.time()
    try:
        yield
    finally:
        duration = time.time() - start
        TASKS_DURATION.observe(duration)


def record_task(status: str) -> None:
    """Record task execution."""
    TASKS_TOTAL.labels(status=status).inc()


def record_approval(status: str) -> None:
    """Record approval action."""
    APPROVALS_TOTAL.labels(status=status).inc()
    if status == "pending":
        APPROVALS_PENDING.inc()
    elif status in ("approved", "rejected", "expired"):
        APPROVALS_PENDING.dec()


def record_tool_execution(tool_name: str, success: bool) -> None:
    """Record tool execution."""
    status = "success" if success else "failure"
    TOOL_EXECUTIONS.labels(tool=tool_name, status=status).inc()


def record_llm_request(provider: str, success: bool, latency: float) -> None:
    """Record LLM request metrics."""
    status = "success" if success else "failure"
    LLM_REQUESTS.labels(provider=provider, status=status).inc()
    LLM_LATENCY.labels(provider=provider).observe(latency)


def get_metrics() -> bytes:
    """Get Prometheus metrics in exposition format."""
    return generate_latest()
