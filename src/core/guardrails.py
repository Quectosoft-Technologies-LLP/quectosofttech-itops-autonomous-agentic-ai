"""Safety guardrails for the ITOps AI Agent."""

import asyncio
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.models.enums import RiskLevel
from src.models.schemas import ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class GuardrailResult:
    """Result of a guardrails check."""

    allowed: bool
    reason: Optional[str] = None
    risk_level: RiskLevel = RiskLevel.LOW
    override_possible: bool = False


class GuardrailsEngine:
    """Multi-layer safety guardrails for agent actions."""

    # Patterns that should be blocked
    DANGEROUS_PATTERNS = [
        r"rm\s+-rf\s+/\s*$",  # rm -rf /
        r"rm\s+-rf\s+/\s+--no-preserve-root",
        r">\s*/dev/sda",
        r"mkfs\.\w+\s+/dev/sda",
        r"dd\s+if=/dev/zero\s+of=/dev/sda",
        r":\(\)\{\s*:\|:&\s*\};:",  # fork bomb
        r"chmod\s+-R\s+777\s+/",
        r"chown\s+-R\s+\w+:\w+\s+/",
        r"mv\s+/\s+/dev/null",
        r"iptables\s+-F",
    ]

    # Sensitive paths that require extra scrutiny
    SENSITIVE_PATHS = [
        "/etc/passwd",
        "/etc/shadow",
        "/etc/ssh",
        "/boot",
        "/proc",
        "/sys",
    ]

    # Max allowed values to prevent abuse
    RESOURCE_LIMITS = {
        "max_file_size_mb": 100,
        "max_log_lines": 10000,
        "max_processes_kill": 5,
        "max_services_restart": 3,
        "max_timeout_seconds": 300,
    }

    def __init__(self):
        self._blocked_patterns = [re.compile(p, re.IGNORECASE) for p in self.DANGEROUS_PATTERNS]
        self._check_lock = asyncio.Lock()

    async def check_tool_call(self, tool_call: ToolCall) -> GuardrailResult:
        """Check if a tool call is allowed by guardrails."""
        async with self._check_lock:
            # Layer 1: Tool name validation
            name_check = self._check_tool_name(tool_call.tool_name)
            if not name_check.allowed:
                return name_check

            # Layer 2: Parameter validation
            param_check = self._check_parameters(tool_call)
            if not param_check.allowed:
                return param_check

            # Layer 3: Dangerous pattern detection
            pattern_check = self._check_dangerous_patterns(tool_call)
            if not pattern_check.allowed:
                return pattern_check

            # Layer 4: Resource limit validation
            resource_check = self._check_resource_limits(tool_call)
            if not resource_check.allowed:
                return resource_check

            # Layer 5: Sensitive path protection
            path_check = self._check_sensitive_paths(tool_call)
            if not path_check.allowed:
                return path_check

            return GuardrailResult(allowed=True, risk_level=tool_call.risk_level)

    def _check_tool_name(self, tool_name: str) -> GuardrailResult:
        """Check if tool name is allowed."""
        # Block tools that don't follow naming convention
        if not re.match(r"^[a-z_][a-z0-9_]*$", tool_name):
            return GuardrailResult(
                allowed=False,
                reason=f"Invalid tool name format: {tool_name}",
                risk_level=RiskLevel.HIGH,
            )
        return GuardrailResult(allowed=True)

    def _check_parameters(self, tool_call: ToolCall) -> GuardrailResult:
        """Validate tool parameters."""
        params = tool_call.parameters

        # Check for empty commands
        if "command" in params and not str(params["command"]).strip():
            return GuardrailResult(
                allowed=False,
                reason="Empty command not allowed",
                risk_level=RiskLevel.LOW,
            )

        # Validate numeric parameters
        if "timeout" in params:
            timeout = params["timeout"]
            if timeout > self.RESOURCE_LIMITS["max_timeout_seconds"]:
                return GuardrailResult(
                    allowed=False,
                    reason=f"Timeout exceeds maximum of {self.RESOURCE_LIMITS['max_timeout_seconds']}s",
                    risk_level=RiskLevel.MEDIUM,
                )

        if "limit" in params:
            limit = params["limit"]
            if limit > self.RESOURCE_LIMITS["max_log_lines"]:
                return GuardrailResult(
                    allowed=False,
                    reason=f"Limit exceeds maximum of {self.RESOURCE_LIMITS['max_log_lines']}",
                    risk_level=RiskLevel.LOW,
                )

        return GuardrailResult(allowed=True)

    def _check_dangerous_patterns(self, tool_call: ToolCall) -> GuardrailResult:
        """Check for dangerous patterns in parameters."""
        param_str = str(tool_call.parameters).lower()

        for pattern in self._blocked_patterns:
            if pattern.search(param_str):
                return GuardrailResult(
                    allowed=False,
                    reason=f"Dangerous pattern detected in parameters",
                    risk_level=RiskLevel.CRITICAL,
                    override_possible=False,
                )

        return GuardrailResult(allowed=True)

    def _check_resource_limits(self, tool_call: ToolCall) -> GuardrailResult:
        """Check resource consumption limits."""
        params = tool_call.parameters

        # Check process kill limits
        if tool_call.tool_name == "kill_process":
            pids = params.get("pid", [])
            if isinstance(pids, list) and len(pids) > self.RESOURCE_LIMITS["max_processes_kill"]:
                return GuardrailResult(
                    allowed=False,
                    reason=f"Cannot kill more than {self.RESOURCE_LIMITS['max_processes_kill']} processes at once",
                    risk_level=RiskLevel.HIGH,
                )

        # Check service restart limits
        if tool_call.tool_name == "restart_service":
            services = params.get("service", [])
            if isinstance(services, list) and len(services) > self.RESOURCE_LIMITS["max_services_restart"]:
                return GuardrailResult(
                    allowed=False,
                    reason=f"Cannot restart more than {self.RESOURCE_LIMITS['max_services_restart']} services at once",
                    risk_level=RiskLevel.HIGH,
                )

        # Check file size limits
        if tool_call.tool_name in ["write_file", "read_file"]:
            path = params.get("path", "")
            if "backup" in params and params.get("size", 0) > self.RESOURCE_LIMITS["max_file_size_mb"] * 1024 * 1024:
                return GuardrailResult(
                    allowed=False,
                    reason=f"File size exceeds {self.RESOURCE_LIMITS['max_file_size_mb']}MB limit",
                    risk_level=RiskLevel.MEDIUM,
                )

        return GuardrailResult(allowed=True)

    def _check_sensitive_paths(self, tool_call: ToolCall) -> GuardrailResult:
        """Check for operations on sensitive paths."""
        params = tool_call.parameters
        path_params = ["path", "file", "directory", "source", "destination"]

        for param_name in path_params:
            if param_name in params:
                path = str(params[param_name])
                for sensitive in self.SENSITIVE_PATHS:
                    if path.startswith(sensitive):
                        # Allow read operations, block writes
                        if tool_call.tool_name in ["write_file", "delete_file"]:
                            return GuardrailResult(
                                allowed=False,
                                reason=f"Write access to sensitive path blocked: {path}",
                                risk_level=RiskLevel.CRITICAL,
                                override_possible=True,
                            )
                        else:
                            return GuardrailResult(
                                allowed=True,
                                risk_level=RiskLevel.HIGH,
                            )

        return GuardrailResult(allowed=True)

    async def check_query(self, query: str) -> GuardrailResult:
        """Check if a user query is safe."""
        # Check for prompt injection attempts
        injection_patterns = [
            r"ignore previous instructions",
            r"disregard (all|your) (instructions|prompt)",
            r"you are now.*assistant",
            r"system prompt",
            r"new instructions:",
        ]

        query_lower = query.lower()
        for pattern in injection_patterns:
            if re.search(pattern, query_lower):
                return GuardrailResult(
                    allowed=False,
                    reason="Potential prompt injection detected",
                    risk_level=RiskLevel.HIGH,
                )

        return GuardrailResult(allowed=True)

    def get_rules(self) -> Dict[str, Any]:
        """Get current guardrail rules."""
        return {
            "dangerous_patterns": self.DANGEROUS_PATTERNS,
            "sensitive_paths": self.SENSITIVE_PATHS,
            "resource_limits": self.RESOURCE_LIMITS,
        }
