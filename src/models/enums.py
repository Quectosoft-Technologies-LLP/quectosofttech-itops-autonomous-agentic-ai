"""Enumeration definitions for the ITOps AI Agent."""

from enum import Enum, auto


class TaskStatus(str, Enum):
    """Task execution status."""

    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    RETRYING = "retrying"


class ApprovalStatus(str, Enum):
    """Human approval status."""

    PENDING = "pending"
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    ESCALATED = "escalated"
    AUTO_APPROVED = "auto_approved"


class RiskLevel(str, Enum):
    """Risk assessment levels for operations."""

    CRITICAL = "critical"      # Immediate action required, always needs approval
    HIGH = "high"              # Significant impact, needs approval below threshold
    MEDIUM = "medium"          # Moderate impact, may need approval
    LOW = "low"                # Minimal impact, typically auto-approved
    INFO = "info"              # Informational only


class LLMProvider(str, Enum):
    """Supported LLM providers."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    AZURE_OPENAI = "azure_openai"
    LOCAL = "local"
    CUSTOM = "custom"


class ToolCategory(str, Enum):
    """Categories of tools available to agents."""

    SYSTEM = "system"
    PROCESS = "process"
    FILE = "file"
    NETWORK = "network"
    DATABASE = "database"
    CLOUD = "cloud"
    SECURITY = "security"
    CONTAINER = "container"
    KUBERNETES = "kubernetes"
    MONITORING = "monitoring"
    BACKUP = "backup"
    CONFIGURATION = "configuration"


class NotificationChannel(str, Enum):
    """Notification channels for human escalation."""

    EMAIL = "email"
    SLACK = "slack"
    TEAMS = "teams"
    PAGERDUTY = "pagerduty"
    WEBHOOK = "webhook"
    SMS = "sms"


class AgentState(str, Enum):
    """Agent execution states."""

    IDLE = "idle"
    PLANNING = "planning"
    EXECUTING = "executing"
    AWAITING_TOOL = "awaiting_tool"
    AWAITING_APPROVAL = "awaiting_approval"
    REFLECTING = "reflecting"
    COMPLETED = "completed"
    FAILED = "failed"


class LogLevel(str, Enum):
    """Structured log levels."""

    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class MetricType(str, Enum):
    """Types of metrics collected."""

    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


class Environment(str, Enum):
    """Deployment environments."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"
