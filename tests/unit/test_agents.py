"""Tests for agent functionality."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.agents.it_ops import ITOpsAgent
from src.agents.memory import AgentMemory
from src.models.enums import ApprovalStatus, LLMProvider, RiskLevel, TaskStatus
from src.models.schemas import AgentRequest, LLMResponse, ToolCall


class TestAgentMemory:
    """Test agent memory management."""

    @pytest.mark.asyncio
    async def test_add_memory(self):
        memory = AgentMemory()
        await memory.add("Test observation", "observation", importance=0.8)
        
        assert len(memory.working_memory) == 1
        assert memory.working_memory[0].content == "Test observation"
        assert memory.working_memory[0].importance == 0.8

    @pytest.mark.asyncio
    async def test_memory_limit(self):
        memory = AgentMemory(max_working_memory=3)
        
        for i in range(5):
            await memory.add(f"Observation {i}", "observation")
        
        assert len(memory.working_memory) <= 3
        assert len(memory.episodic_memory) >= 2

    @pytest.mark.asyncio
    async def test_get_context(self):
        memory = AgentMemory()
        await memory.add("Task: Check disk space", "task")
        await memory.add("Disk is 90% full", "observation", importance=1.0)
        
        context = await memory.get_context()
        assert "Check disk space" in context
        assert "90% full" in context

    @pytest.mark.asyncio
    async def test_clear_memory(self):
        memory = AgentMemory()
        await memory.add("Test", "observation")
        await memory.clear()
        
        assert len(memory.working_memory) == 0
        assert len(memory.episodic_memory) == 0


class TestITOpsAgent:
    """Test IT Operations Agent."""

    @pytest.fixture
    def agent(self):
        return ITOpsAgent()

    @pytest.mark.asyncio
    async def test_execute_simple_task(self, agent):
        with patch.object(agent.llm_router, "complete") as mock_complete:
            mock_complete.return_value = LLMResponse(
                content="Task complete. The disk usage is at 45%.",
                tool_calls=[],
                usage={"total_tokens": 20},
                model="gpt-4o",
                provider=LLMProvider.OPENAI,
            )
            
            request = AgentRequest(
                task_id="test-1",
                query="Check disk space",
                max_steps=3,
            )
            
            response = await agent.execute(request)
            
            assert response.task_id == "test-1"
            assert response.status == TaskStatus.COMPLETED
            assert response.result is not None

    @pytest.mark.asyncio
    async def test_execute_with_tool_call(self, agent):
        tool_call = ToolCall(
            tool_name="check_system_health",
            parameters={},
        )
        
        with patch.object(agent.llm_router, "complete") as mock_complete:
            mock_complete.return_value = LLMResponse(
                content="I'll check the system health for you.",
                tool_calls=[tool_call],
                usage={"total_tokens": 25},
                model="gpt-4o",
                provider=LLMProvider.OPENAI,
            )
            
            request = AgentRequest(
                task_id="test-2",
                query="Check system health",
                max_steps=3,
            )
            
            response = await agent.execute(request)
            
            assert response.status in (TaskStatus.COMPLETED, TaskStatus.RUNNING)
            assert len(response.thought_steps) > 0

    @pytest.mark.asyncio
    async def test_needs_approval_high_risk(self, agent):
        tool_call = ToolCall(
            tool_name="restart_service",
            parameters={"service": "nginx"},
            risk_level=RiskLevel.HIGH,
            confidence=0.5,
        )
        
        request = AgentRequest(task_id="test", query="test")
        needs = agent._needs_approval(tool_call, request)
        
        assert needs is True

    @pytest.mark.asyncio
    async def test_needs_approval_low_risk(self, agent):
        tool_call = ToolCall(
            tool_name="check_disk_space",
            parameters={},
            risk_level=RiskLevel.LOW,
            confidence=0.95,
        )
        
        request = AgentRequest(task_id="test", query="test")
        needs = agent._needs_approval(tool_call, request)
        
        assert needs is False

    @pytest.mark.asyncio
    async def test_task_completion_detection(self, agent):
        assert agent._is_task_complete("The task is complete.") is True
        assert agent._is_task_complete("All done!") is True
        assert agent._is_task_complete("I will now check the logs.") is False
