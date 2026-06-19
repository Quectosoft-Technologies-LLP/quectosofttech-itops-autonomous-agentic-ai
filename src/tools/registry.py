"""Tool registry setup and initialization."""

from src.tools.base import ToolRegistry
from src.tools.system.monitoring import (
    CheckSystemHealth,
    GetCPUUsage,
    GetDiskUsage,
    GetMemoryUsage,
    GetProcessList,
    GetServiceStatus,
    GetSystemLogs,
)
from src.tools.system.process import (
    KillProcess,
    RestartService,
    RunCommand,
    StartService,
    StopService,
)
from src.tools.system.files import (
    CheckDiskSpace,
    CheckFileExists,
    FindFiles,
    GetFileSize,
    ListDirectory,
    ReadFile,
    TailLogFile,
    WriteFile,
)
from src.tools.system.network import (
    CheckPort,
    CheckSSLCertificate,
    CurlRequest,
    DNSLookup,
    GetNetworkConnections,
    PingHost,
)

# Singleton registry instance
_registry: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    """Get the global tool registry instance."""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
        register_all_tools(_registry)
    return _registry


def register_all_tools(registry: ToolRegistry) -> None:
    """Register all available tools."""
    # System Monitoring
    registry.register(CheckSystemHealth())
    registry.register(GetDiskUsage())
    registry.register(GetMemoryUsage())
    registry.register(GetCPUUsage())
    registry.register(GetProcessList())
    registry.register(GetServiceStatus())
    registry.register(GetSystemLogs())

    # Process Management
    registry.register(RestartService())
    registry.register(StartService())
    registry.register(StopService())
    registry.register(KillProcess())
    registry.register(RunCommand())

    # File Operations
    registry.register(ReadFile())
    registry.register(WriteFile())
    registry.register(ListDirectory())
    registry.register(CheckFileExists())
    registry.register(GetFileSize())
    registry.register(TailLogFile())
    registry.register(FindFiles())
    registry.register(CheckDiskSpace())

    # Network Diagnostics
    registry.register(PingHost())
    registry.register(CheckPort())
    registry.register(DNSLookup())
    registry.register(GetNetworkConnections())
    registry.register(CurlRequest())
    registry.register(CheckSSLCertificate())

    logger.info(f"Registered {len(registry)} tools")


from src.utils.logging import get_logger

logger = get_logger(__name__)
