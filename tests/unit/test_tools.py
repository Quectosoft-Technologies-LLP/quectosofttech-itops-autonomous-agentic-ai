"""Tests for tool functionality."""

import pytest

from src.tools.base import ToolRegistry, ToolResult
from src.tools.registry import get_registry, register_all_tools
from src.tools.system.monitoring import CheckSystemHealth, GetMemoryUsage
from src.tools.system.network import PingHost


class TestToolRegistry:
    """Test tool registry."""

    def test_register_tool(self):
        registry = ToolRegistry()
        tool = CheckSystemHealth()
        registry.register(tool)
        
        assert tool.name in registry
        assert registry.get(tool.name) == tool

    def test_register_multiple(self):
        registry = ToolRegistry()
        tools = [CheckSystemHealth(), GetMemoryUsage(), PingHost()]
        registry.register_many(tools)
        
        assert len(registry) == 3

    def test_get_schemas(self):
        registry = ToolRegistry()
        tool = CheckSystemHealth()
        registry.register(tool)
        
        schemas = registry.get_tool_schemas()
        assert len(schemas) == 1
        assert schemas[0]["type"] == "function"
        assert schemas[0]["function"]["name"] == "check_system_health"


class TestMonitoringTools:
    """Test monitoring tools."""

    @pytest.mark.asyncio
    async def test_check_system_health(self):
        tool = CheckSystemHealth()
        result = await tool.run()
        
        assert result.success is True
        assert "cpu" in result.data
        assert "memory" in result.data
        assert "disk" in result.data
        assert "status" in result.data

    @pytest.mark.asyncio
    async def test_get_memory_usage(self):
        tool = GetMemoryUsage()
        result = await tool.run()
        
        assert result.success is True
        assert "virtual" in result.data
        assert result.data["virtual"]["total_gb"] > 0

    @pytest.mark.asyncio
    async def test_check_system_health_detailed(self):
        tool = CheckSystemHealth()
        result = await tool.run(detailed=True)
        
        assert result.success is True
        assert "disk_partitions" in result.data
        assert "top_processes" in result.data


class TestNetworkTools:
    """Test network tools."""

    @pytest.mark.asyncio
    async def test_ping_localhost(self):
        tool = PingHost()
        result = await tool.run(host="127.0.0.1", count=2)
        
        assert result.success is True
        assert result.data["host"] == "127.0.0.1"

    @pytest.mark.asyncio
    async def test_ping_invalid_host(self):
        tool = PingHost()
        result = await tool.run(host="256.256.256.256", count=1, timeout=2)
        
        # May succeed or fail depending on network, but should return data
        assert "host" in result.data


class TestToolExecution:
    """Test tool execution framework."""

    @pytest.mark.asyncio
    async def test_tool_result_success(self):
        result = ToolResult(
            success=True,
            data={"key": "value"},
            logs=["Operation completed"],
        )
        
        data = result.to_dict()
        assert data["success"] is True
        assert data["data"]["key"] == "value"

    @pytest.mark.asyncio
    async def test_tool_result_failure(self):
        result = ToolResult(
            success=False,
            error="Permission denied",
        )
        
        assert result.success is False
        assert result.error == "Permission denied"
