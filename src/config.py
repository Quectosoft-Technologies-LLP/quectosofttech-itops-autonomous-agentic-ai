"""Centralized configuration management for ITOps AI Agent."""

import os
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.models.enums import Environment, LLMProvider, NotificationChannel


class DatabaseConfig(BaseModel):
    """Database configuration."""

    url: str = "postgresql+asyncpg://itops:itops_password@localhost:5432/itops_agent"
    pool_size: int = 20
    max_overflow: int = 10
    echo: bool = False
    pool_pre_ping: bool = True
    pool_recycle: int = 3600


class RedisConfig(BaseModel):
    """Redis configuration."""

    url: str = "redis://localhost:6379/0"
    pool_size: int = 50
    socket_timeout: int = 5
    socket_connect_timeout: int = 5
    retry_on_timeout: bool = True


class SecurityConfig(BaseModel):
    """Security configuration."""

    secret_key: str = "change-this-to-a-secure-secret-key-min-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24
    api_key_header: str = "X-API-Key"
    admin_api_keys: List[str] = Field(default_factory=list)
    enable_auth: bool = True
    password_hash_rounds: int = 12
    max_login_attempts: int = 5
    lockout_duration_minutes: int = 30


class LLMProvidersConfig(BaseModel):
    """LLM provider configurations."""

    openai_api_key: Optional[str] = None
    openai_org_id: Optional[str] = None
    openai_base_url: str = "https://api.openai.com/v1"

    anthropic_api_key: Optional[str] = None
    anthropic_base_url: str = "https://api.anthropic.com"

    google_api_key: Optional[str] = None
    google_vertex_project: Optional[str] = None
    google_vertex_location: str = "us-central1"

    azure_openai_api_key: Optional[str] = None
    azure_openai_endpoint: Optional[str] = None
    azure_openai_api_version: str = "2024-02-01"

    local_llm_enabled: bool = False
    local_llm_base_url: str = "http://localhost:11434/v1"
    local_llm_model: str = "llama2"
    local_llm_api_key: Optional[str] = None


class ApprovalConfig(BaseModel):
    """Human-in-the-loop approval configuration."""

    threshold: float = 0.9
    auto_approve_above_threshold: bool = True
    escalation_enabled: bool = True
    escalation_contacts: List[str] = Field(default_factory=list)
    notification_channels: List[str] = Field(default_factory=lambda: ["email", "slack"])
    max_escalation_levels: int = 3
    escalation_timeout_minutes: int = 15
    require_approval_for_risk: List[str] = Field(default_factory=lambda: ["critical", "high"])
    always_approve_tools: List[str] = Field(default_factory=list)
    always_require_tools: List[str] = Field(
        default_factory=lambda: [
            "delete",
            "drop",
            "shutdown",
            "restart_service",
            "modify_firewall",
            "change_password",
            "revoke_access",
        ]
    )


class NotificationConfig(BaseModel):
    """Notification configuration."""

    slack_webhook_url: Optional[str] = None
    slack_bot_token: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_from: Optional[str] = None
    smtp_tls: bool = True


class MonitoringConfig(BaseModel):
    """Monitoring and observability configuration."""

    log_level: str = "INFO"
    log_format: str = "json"  # json, text
    metrics_enabled: bool = True
    metrics_port: int = 9090
    tracing_enabled: bool = False
    otel_exporter_otlp_endpoint: Optional[str] = None
    health_check_interval_seconds: int = 60


class AgentBehaviorConfig(BaseModel):
    """Agent behavior configuration."""

    max_steps: int = 20
    max_iterations: int = 10
    planning_enabled: bool = True
    reflection_enabled: bool = True
    parallel_tool_calls: bool = True
    request_timeout: int = 60
    max_retries: int = 3
    max_tokens: int = 4096
    temperature: float = 0.1
    fallback_enabled: bool = True
    fallback_providers: List[str] = Field(default_factory=lambda: ["anthropic", "google"])


class ITOpsConfig(BaseModel):
    """IT Operations-specific configuration."""

    ssh_key_path: str = "~/.ssh/id_rsa"
    ssh_timeout: int = 30
    sudo_password: Optional[str] = None
    monitored_servers: List[str] = Field(default_factory=list)
    docker_socket: str = "unix:///var/run/docker.sock"
    kubeconfig_path: str = "~/.kube/config"
    ansible_playbook_path: Optional[str] = None
    terraform_path: Optional[str] = None


class CloudConfig(BaseModel):
    """Cloud provider configuration."""

    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    aws_region: str = "us-east-1"

    azure_client_id: Optional[str] = None
    azure_client_secret: Optional[str] = None
    azure_tenant_id: Optional[str] = None
    azure_subscription_id: Optional[str] = None

    gcp_credentials_path: Optional[str] = None
    gcp_project: Optional[str] = None


class Settings(BaseSettings):
    """Main application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow",
    )

    # Application
    app_name: str = "ITOps AI Agent"
    app_env: Environment = Environment.DEVELOPMENT
    app_debug: bool = False
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_workers: int = 4

    # Security
    security: SecurityConfig = Field(default_factory=SecurityConfig)

    # LLM
    default_llm_provider: LLMProvider = LLMProvider.OPENAI
    default_llm_model: str = "gpt-4o"
    llm_providers: LLMProvidersConfig = Field(default_factory=LLMProvidersConfig)

    # Agent
    agent: AgentBehaviorConfig = Field(default_factory=AgentBehaviorConfig)

    # Approval
    approval: ApprovalConfig = Field(default_factory=ApprovalConfig)

    # Notifications
    notification: NotificationConfig = Field(default_factory=NotificationConfig)

    # Monitoring
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)

    # IT Ops
    itops: ITOpsConfig = Field(default_factory=ITOpsConfig)

    # Cloud
    cloud: CloudConfig = Field(default_factory=CloudConfig)

    # Database
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)

    # Redis
    redis: RedisConfig = Field(default_factory=RedisConfig)

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_workers: int = 4

    # Feature Flags
    feature_autoremediate: bool = True
    feature_predictive_alerts: bool = False
    feature_cost_optimization: bool = True
    feature_security_scanning: bool = True

    @field_validator("app_env", mode="before")
    @classmethod
    def parse_env(cls, v):
        if isinstance(v, str):
            return Environment(v.lower())
        return v

    @field_validator("default_llm_provider", mode="before")
    @classmethod
    def parse_provider(cls, v):
        if isinstance(v, str):
            return LLMProvider(v.lower())
        return v

    @property
    def is_development(self) -> bool:
        return self.app_env == Environment.DEVELOPMENT

    @property
    def is_production(self) -> bool:
        return self.app_env == Environment.PRODUCTION

    @property
    def database_url(self) -> str:
        return self.database.url

    @property
    def redis_url(self) -> str:
        return self.redis.url


def get_settings() -> Settings:
    """Get application settings singleton."""
    return Settings()
