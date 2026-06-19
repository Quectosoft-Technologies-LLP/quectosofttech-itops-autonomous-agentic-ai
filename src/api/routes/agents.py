"""Agent execution API routes."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from src.agents.it_ops import ITOpsAgent
from src.agents.orchestrator import AgentOrchestrator
from src.api.middleware.auth import get_current_user
from src.models.enums import TaskStatus
from src.models.schemas import AgentRequest, AgentResponse

router = APIRouter(prefix="/agents", tags=["agents"])

# Shared agent instance
_agent: Optional[ITOpsAgent] = None
_orchestrator: Optional[AgentOrchestrator] = None


def get_agent() -> ITOpsAgent:
    global _agent
    if _agent is None:
        _agent = ITOpsAgent()
    return _agent


def get_orchestrator() -> AgentOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AgentOrchestrator()
    return _orchestrator


@router.post("/execute", response_model=AgentResponse)
async def execute_task(
    request: AgentRequest,
    agent: ITOpsAgent = Depends(get_agent),
    user: dict = Depends(get_current_user),
) -> AgentResponse:
    """Execute a single IT operations task."""
    try:
        response = await agent.execute(request)
        return response
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.post("/execute/stream")
async def execute_task_stream(
    request: AgentRequest,
    agent: ITOpsAgent = Depends(get_agent),
    user: dict = Depends(get_current_user),
):
    """Execute a task with streaming updates."""
    from fastapi.responses import StreamingResponse
    import json
    
    async def event_generator():
        async for event in agent.stream_execute(request):
            yield f"data: {json.dumps(event)}\n\n"
        yield "data: [DONE]\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
    )


@router.post("/workflow", response_model=Dict[str, AgentResponse])
async def execute_workflow(
    task_id: str,
    subtasks: List[Dict[str, Any]],
    context: Optional[Dict[str, Any]] = None,
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
    user: dict = Depends(get_current_user),
) -> Dict[str, AgentResponse]:
    """Execute a multi-step workflow with dependent subtasks."""
    from src.agents.orchestrator import SubTask
    
    subtask_objects = [
        SubTask(
            task_id=st["task_id"],
            description=st["description"],
            dependencies=st.get("dependencies", []),
            agent_config=st.get("agent_config", {}),
        )
        for st in subtasks
    ]
    
    try:
        results = await orchestrator.execute_workflow(task_id, subtask_objects, context)
        return results
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/tasks/active")
async def get_active_tasks(
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
    user: dict = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """Get currently active tasks."""
    return orchestrator.get_active_tasks()


@router.post("/tasks/{task_id}/stop")
async def stop_task(
    task_id: str,
    agent: ITOpsAgent = Depends(get_agent),
    user: dict = Depends(get_current_user),
) -> Dict[str, str]:
    """Stop a running task."""
    await agent.stop()
    return {"status": "stopped", "task_id": task_id}
