"""Multi-agent orchestrator for complex IT operations."""

import asyncio
import time
from typing import Any, Dict, List, Optional

from src.agents.it_ops import ITOpsAgent
from src.config import get_settings
from src.models.enums import TaskStatus
from src.models.schemas import AgentRequest, AgentResponse
from src.utils.logging import get_logger

logger = get_logger(__name__)


class SubTask:
    """A subtask in an orchestrated workflow."""

    def __init__(
        self,
        task_id: str,
        description: str,
        dependencies: Optional[List[str]] = None,
        agent_config: Optional[Dict[str, Any]] = None,
    ):
        self.task_id = task_id
        self.description = description
        self.dependencies = dependencies or []
        self.agent_config = agent_config or {}
        self.status = TaskStatus.PENDING
        self.result: Optional[AgentResponse] = None
        self.started_at: Optional[float] = None
        self.completed_at: Optional[float] = None


class AgentOrchestrator:
    """Orchestrates multiple agents for complex workflows."""

    def __init__(self, max_concurrent: int = 5):
        self.settings = get_settings()
        self.max_concurrent = max_concurrent
        self._agents: Dict[str, ITOpsAgent] = {}
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def execute_workflow(
        self,
        parent_task_id: str,
        subtasks: List[SubTask],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, AgentResponse]:
        """Execute a workflow of dependent subtasks."""
        logger.info(
            "workflow_started",
            parent_task=parent_task_id,
            subtasks=len(subtasks),
        )

        results: Dict[str, AgentResponse] = {}
        completed: set = set()
        failed: set = set()

        # Build dependency graph
        pending = {st.task_id: st for st in subtasks}

        while pending:
            # Find tasks whose dependencies are met
            ready = [
                st for st in pending.values()
                if all(dep in completed for dep in st.dependencies)
                and not any(dep in failed for dep in st.dependencies)
            ]

            if not ready:
                # Check if any pending tasks have failed dependencies
                failed_deps = [
                    st for st in pending.values()
                    if any(dep in failed for dep in st.dependencies)
                ]
                if failed_deps:
                    for st in failed_deps:
                        st.status = TaskStatus.CANCELLED
                        results[st.task_id] = AgentResponse(
                            task_id=st.task_id,
                            status=TaskStatus.CANCELLED,
                            error="Dependency task failed",
                        )
                        failed.add(st.task_id)
                        pending.pop(st.task_id, None)
                
                if not ready:
                    break

            # Execute ready tasks concurrently
            tasks = [self._execute_subtask(st, parent_task_id, context) for st in ready]
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)

            for st, result in zip(ready, batch_results):
                pending.pop(st.task_id, None)
                st.completed_at = time.time()

                if isinstance(result, Exception):
                    st.status = TaskStatus.FAILED
                    results[st.task_id] = AgentResponse(
                        task_id=st.task_id,
                        status=TaskStatus.FAILED,
                        error=str(result),
                    )
                    failed.add(st.task_id)
                else:
                    st.result = result
                    results[st.task_id] = result
                    if result.status == TaskStatus.COMPLETED:
                        st.status = TaskStatus.COMPLETED
                        completed.add(st.task_id)
                    else:
                        st.status = TaskStatus.FAILED
                        failed.add(st.task_id)

        logger.info(
            "workflow_completed",
            parent_task=parent_task_id,
            completed=len(completed),
            failed=len(failed),
        )

        return results

    async def _execute_subtask(
        self,
        subtask: SubTask,
        parent_task_id: str,
        context: Optional[Dict[str, Any]],
    ) -> AgentResponse:
        """Execute a single subtask."""
        async with self._semaphore:
            subtask.status = TaskStatus.RUNNING
            subtask.started_at = time.time()

            agent = ITOpsAgent()
            self._agents[subtask.task_id] = agent

            request = AgentRequest(
                task_id=subtask.task_id,
                query=subtask.description,
                context=context or {},
                **subtask.agent_config,
            )

            try:
                return await agent.execute(request)
            finally:
                del self._agents[subtask.task_id]

    async def parallel_execute(
        self,
        task_id: str,
        queries: List[str],
        shared_context: Optional[Dict[str, Any]] = None,
    ) -> List[AgentResponse]:
        """Execute multiple independent queries in parallel."""
        subtasks = [
            SubTask(
                task_id=f"{task_id}_{i}",
                description=query,
            )
            for i, query in enumerate(queries)
        ]

        results = await self.execute_workflow(task_id, subtasks, shared_context)
        return [results[st.task_id] for st in subtasks]

    async def stop_all(self) -> None:
        """Stop all running agents."""
        for agent in self._agents.values():
            await agent.stop()

    def get_active_tasks(self) -> List[Dict[str, Any]]:
        """Get list of currently active tasks."""
        return [
            {
                "task_id": tid,
                "running": agent.is_running,
            }
            for tid, agent in self._agents.items()
        ]
