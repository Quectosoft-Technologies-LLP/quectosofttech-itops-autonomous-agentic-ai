"""Pydantic schemas for the ITOps AI Agent."""

from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.models.enums import (
    ApprovalStatus,
    Environment,
    LLMProvider,
    LogLevel,
    NotificationChannel,
    RiskLevel,
    TaskStatus,
    ToolCategory,
)


# ============== Base Models ==============

class TimestampMixin(BaseModel):
    """Mixin for timestamp fields."""

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class MetadataMixin(BaseModel):
    """Mixin for metadata fields."""

    metadata: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)


# ============== Core Agent Models ==============

class ToolCall(BaseModel):
    """Represents a tool call from the agent."""

    model_config = ConfigDict(frozen=False)

    id: str = Field(default_factory=lambda: str(uuid4()))
    tool_name: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    category: ToolCategory = ToolCategory.SYSTEM
    risk_level: RiskLevel = RiskLevel.LOW
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    requires_approval: bool = False
    reason: Optional[str] = None


class ToolResult(BaseModel):
    """Result from a tool execution."""

    model_config = ConfigDict(frozen=False)

    tool_call_id: str
    tool_name: str
    success: bool
    result: Any = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    logs: List[str] = Field(default_factory=list)


class ThoughtStep(BaseModel):
    """A single step in the agent's reasoning process."""

    step_number: int
    thought: str
    action: Optional[str] = None
    tool_calls: List[ToolCall] = Field(default_factory=list)
    tool_results: List[ToolResult] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AgentRequest(BaseModel):
    """Request to execute an agent task."""

    model_config = ConfigDict(frozen=False)

    task_id: str = Field(default_factory=lambda: str(uuid4()))
    query: str
    context: Dict[str, Any] = Field(default_factory=dict)
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    provider: Optional[LLMProvider] = None
    max_steps: int = 20
    auto_approve: Optional[bool] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    callback_url: Optional[str] = None


class AgentResponse(BaseModel):
    """Response from agent execution."""

    model_config = ConfigDict(frozen=False)

    task_id: str
    status: TaskStatus
    result: Optional[str] = None
    thought_steps: List[ThoughtStep] = Field(default_factory=list)
    tool_calls_made: int = 0
    total_tokens_used: int = 0
    execution_time_seconds: float = 0.0
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    risk_level: RiskLevel = RiskLevel.LOW
    requires_human_review: bool = False
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None


# ============== Approval Models ==============

class ApprovalRequest(BaseModel):
    """Request for human approval."""

    model_config = ConfigDict(frozen=False)

    id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str
    tool_call: ToolCall
    agent_reasoning: str
    confidence: float = Field(ge=0.0, le=1.0)
    risk_level: RiskLevel
    requested_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    status: ApprovalStatus = ApprovalStatus.PENDING
    escalation_level: int = 0
    escalation_contacts: List[str] = Field(default_factory=list)


class ApprovalResponse(BaseModel):
    """Human response to an approval request."""

    model_config = ConfigDict(frozen=False)

    approval_id: str
    task_id: str
    status: ApprovalStatus
    reviewer_id: Optional[str] = None
    reviewer_comment: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None


class ApprovalPolicy(BaseModel):
    """Policy for automatic approvals."""

    threshold: float = Field(ge=0.0, le=1.0, default=0.9)
    auto_approve_high_confidence: bool = True
    require_approval_for: List[RiskLevel] = [RiskLevel.CRITICAL, RiskLevel.HIGH]
    always_require_approval_tools: List[str] = Field(
        default_factory=lambda: [
            "delete_",
            "drop_",
            "shutdown_",
            "restart_service",
            "modify_firewall",
            "change_password",
            "revoke_access",
        ]
    )
    max_escalation_levels: int = 3
    escalation_timeout_minutes: int = 15


# ============== Task Models ==============

class Task(BaseModel, TimestampMixin):
    """Represents an IT operations task."""

    model_config = ConfigDict(frozen=False)

    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    description: str
    status: TaskStatus = TaskStatus.PENDING
    priority: int = Field(ge=1, le=5, default=3)
    assigned_agent: Optional[str] = None
    target_servers: List[str] = Field(default_factory=list)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    result: Optional[TaskResult] = None
    parent_task_id: Optional[str] = None
    subtasks: List[str] = Field(default_factory=list)
    scheduled_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class TaskResult(BaseModel):
    """Result of a task execution."""

    task_id: str
    success: bool
    output: Any = None
    error: Optional[str] = None
    logs: List[LogEntry] = Field(default_factory=list)
    metrics: Dict[str, float] = Field(default_factory=dict)


# ============== System Models ==============

class SystemHealth(BaseModel):
    """System health status."""

    status: str  # healthy, degraded, unhealthy
    uptime_seconds: float
    version: str
    checks: Dict[str, bool] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class LogEntry(BaseModel):
    """Structured log entry."""

    timestamp: datetime = Field(default_factory=datetime.utcnow)
    level: LogLevel = LogLevel.INFO
    source: str  # component name
    message: str
    context: Dict[str, Any] = Field(default_factory=dict)
    trace_id: Optional[str] = None


class ConfigChange(BaseModel):
    """Represents a configuration change."""

    model_config = ConfigDict(frozen=False)

    id: str = Field(default_factory=lambda: str(uuid4()))
    change_type: str  # add, modify, delete
    target_path: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    reason: str
    agent_id: str
    approved_by: Optional[str] = None
    status: str = "pending"  # pending, applied, rolled_back
    created_at: datetime = Field(default_factory=datetime.utcnow)
    applied_at: Optional[datetime] = None


# ============== Notification Models ==============

class NotificationPayload(BaseModel):
    """Payload for sending notifications."""

    channel: NotificationChannel
    title: str
    message: str
    urgency: RiskLevel = RiskLevel.MEDIUM
    metadata: Dict[str, Any] = Field(default_factory=dict)
    attachments: List[Dict[str, Any]] = Field(default_factory=list)


class EscalationPolicy(BaseModel):
    """Policy for escalating issues."""

    enabled: bool = True
    levels: List[Dict[str, Any]] = Field(default_factory=list)
    default_contacts: List[str] = Field(default_factory=list)
    channels: List[NotificationChannel] = Field(
        default_factory=lambda: [NotificationChannel.SLACK, NotificationChannel.EMAIL]
    )


# ============== LLM Models ==============

class LLMMessage(BaseModel):
    """A message in the LLM conversation."""

    role: str  # system, user, assistant, tool
    content: str
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_call_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LLMRequest(BaseModel):
    """Request to an LLM provider."""

    model_config = ConfigDict(frozen=False)

    messages: List[LLMMessage]
    model: Optional[str] = None
    temperature: float = 0.1
    max_tokens: Optional[int] = None
    tools: Optional[List[Dict[str, Any]]] = None
    response_format: Optional[Dict[str, str]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    """Response from an LLM provider."""

    content: str
    tool_calls: List[ToolCall] = Field(default_factory=list)
    usage: Dict[str, int] = Field(default_factory=dict)
    model: str
    provider: LLMProvider
    latency_ms: float = 0.0
    finish_reason: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LLMConfig(BaseModel):
    """Configuration for an LLM provider."""

    provider: LLMProvider
    model: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    timeout: int = 60
    max_retries: int = 3
    rate_limit_rpm: int = 60
    organization_id: Optional[str] = None
    extra_headers: Dict[str, str] = Field(default_factory=dict)
    custom_parameters: Dict[str, Any] = Field(default_factory=dict)


# ============== Metrics Models ==============

class MetricPoint(BaseModel):
    """A single metric data point."""

    name: str
    value: float
    labels: Dict[str, str] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AgentMetrics(BaseModel):
    """Metrics for agent performance."""

    agent_id: str
    total_tasks: int = 0
    successful_tasks: int = 0
    failed_tasks: int = 0
    avg_execution_time: float = 0.0
    avg_confidence: float = 0.0
    approvals_required: int = 0
    auto_approved: int = 0
    human_approved: int = 0
    rejected: int = 0
    token_usage: Dict[str, int] = Field(default_factory=dict)
    tool_usage: Dict[str, int] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ============== Server/Inventory Models ==============

class ServerInfo(BaseModel):
    """Information about a managed server."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    hostname: str
    ip_address: str
    os: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    ssh_user: Optional[str] = None
    ssh_port: int = 22
    ssh_key_path: Optional[str] = None
    is_active: bool = True
    metadata: Dict[str, Any] = Field(default_factory=dict)
    last_seen: Optional[datetime] = None


class ServiceInfo(BaseModel):
    """Information about a running service."""

    name: str
    status: str  # running, stopped, failed, unknown
    pid: Optional[int] = None
    uptime_seconds: Optional[float] = None
    memory_mb: Optional[float] = None
    cpu_percent: Optional[float] = None
    ports: List[int] = Field(default_factory=list)


class DiskUsage(BaseModel):
    """Disk usage information."""

    path: str
    total_gb: float
    used_gb: float
    free_gb: float
    percent_used: float


class MemoryUsage(BaseModel):
    """Memory usage information."""

    total_gb: float
    available_gb: float
    used_gb: float
    percent_used: float


# ============== API Models ==============

class APIError(BaseModel):
    """API error response."""

    error_code: str
    message: str
    details: Optional[Dict[str, Any]] = None
    trace_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class PaginatedResponse(BaseModel):
    """Paginated API response."""

    items: List[Any]
    total: int
    page: int
    page_size: int
    total_pages: int


class WebSocketMessage(BaseModel):
    """WebSocket message format."""

    type: str  # task_update, approval_request, notification, heartbeat
    payload: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
