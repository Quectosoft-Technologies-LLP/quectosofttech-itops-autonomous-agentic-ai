"""IT Operations Agent with ReAct reasoning loop."""

import asyncio
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

from src.agents.memory import AgentMemory
from src.config import get_settings
from src.core.guardrails import GuardrailsEngine
from src.human_in_loop.approval import ApprovalManager
from src.llm.router import LLMRouter
from src.llm.tokenizer import TokenManager
from src.models.enums import ApprovalStatus, LLMProvider, RiskLevel, TaskStatus
from src.models.schemas import (
    AgentRequest,
    AgentResponse,
    LLMMessage,
    LLMRequest,
    ThoughtStep,
    ToolCall,
    ToolResult as ToolResultSchema,
)
from src.tools.base import ToolRegistry
from src.tools.registry import get_registry
from src.utils.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are an expert IT Operations AI Agent. Your role is to autonomously manage, monitor, and maintain IT infrastructure.

CORE CAPABILITIES:
- System monitoring (CPU, memory, disk, network)
- Process and service management
- Log analysis and troubleshooting
- File system operations
- Network diagnostics
- Security monitoring

OPERATIONAL PRINCIPLES:
1. Plan before acting - think through the steps needed
2. Execute tools systematically, one at a time
3. Observe results and adapt your approach
4. Always verify the outcome of destructive operations
5. Prioritize system stability and uptime
6. Document your reasoning and actions clearly

DECISION FRAMEWORK:
- For READ-ONLY operations (monitoring, diagnostics): Proceed directly
- For MODERATE operations (restarting services, clearing logs): Assess risk first
- For DESTRUCTIVE operations (killing processes, deleting files): Always get explicit approval
- When confidence is below 90%: Request human review
- In emergencies (system down, security breach): Act first, notify immediately

You have access to tools. Use them wisely. After each tool execution, analyze the result and decide the next step.
If a task is complete, summarize what was done and any recommendations.
"""

PLANNING_PROMPT = """Based on the task, create a step-by-step plan. Be specific about which tools to use and in what order.
Consider dependencies between steps and potential failure points.

Format your plan as:
1. First step
2. Second step
...

Then begin executing immediately."""

REFLECTION_PROMPT = """Review your progress on this task:
- What have you accomplished so far?
- Are there any errors or unexpected results?
- Should you adjust your approach?
- What remains to be done?

Provide a brief reflection and continue with the next step."""


class ITOpsAgent:
    """Autonomous IT Operations Agent with ReAct reasoning."""

    def __init__(
        self,
        llm_router: Optional[LLMRouter] = None,
        tool_registry: Optional[ToolRegistry] = None,
        approval_manager: Optional[ApprovalManager] = None,
        guardrails: Optional[GuardrailsEngine] = None,
        memory: Optional[AgentMemory] = None,
        token_manager: Optional[TokenManager] = None,
    ):
        self.settings = get_settings()
        self.llm_router = llm_router or LLMRouter()
        self.tools = tool_registry or get_registry()
        self.approval_manager = approval_manager or ApprovalManager()
        self.guardrails = guardrails or GuardrailsEngine()
        self.memory = memory or AgentMemory()
        self.token_manager = token_manager or TokenManager()

        self._running = False
        self._current_task: Optional[str] = None

    async def execute(self, request: AgentRequest) -> AgentResponse:
        """Execute a task with the full ReAct loop."""
        start_time = time.monotonic()
        self._current_task = request.task_id
        self._running = True

        logger.info(
            "agent_task_started",
            task_id=request.task_id,
            query=request.query[:100],
        )

        try:
            # Initialize memory for this task
            await self.memory.clear()
            await self.memory.add(
                content=f"Task: {request.query}",
                entry_type="task",
                importance=1.0,
            )

            # Build LLM request
            messages = self._build_messages(request)
            tool_schemas = self.tools.get_tool_schemas()

            # Check token budget
            estimated_tokens = self.token_manager.estimate_message_tokens(
                [LLMMessage(role=m["role"], content=m["content"]) for m in messages]
            )
            if not await self.token_manager.check_budget(estimated_tokens):
                return AgentResponse(
                    task_id=request.task_id,
                    status=TaskStatus.FAILED,
                    error="Token budget exceeded. Please try a more specific query.",
                    execution_time_seconds=time.monotonic() - start_time,
                )

            thought_steps: List[ThoughtStep] = []
            step_count = 0
            total_tokens = 0

            # Main ReAct loop
            while step_count < request.max_steps and self._running:
                step_count += 1

                # Step 1: Think/Plan
                llm_request = LLMRequest(
                    messages=[
                        LLMMessage(role=m["role"], content=m["content"])
                        for m in messages
                    ],
                    model=request.model or self.settings.default_llm_model,
                    temperature=self.settings.agent.temperature,
                    max_tokens=self.settings.agent.max_tokens,
                    tools=tool_schemas,
                )

                # Get LLM response
                try:
                    llm_response = await self.llm_router.complete(
                        llm_request,
                        provider=request.provider or self.settings.default_llm_provider,
                    )
                except Exception as e:
                    logger.error("llm_error", error=str(e))
                    return AgentResponse(
                        task_id=request.task_id,
                        status=TaskStatus.FAILED,
                        error=f"LLM error: {e}",
                        thought_steps=thought_steps,
                        tool_calls_made=sum(len(s.tool_calls) for s in thought_steps),
                        execution_time_seconds=time.monotonic() - start_time,
                    )

                total_tokens += llm_response.usage.get("total_tokens", 0)

                # Parse response
                content = llm_response.content
                tool_calls = llm_response.tool_calls

                # Create thought step
                thought_step = ThoughtStep(
                    step_number=step_count,
                    thought=content,
                    confidence=0.9,  # Could be extracted from LLM response
                )

                # If no tool calls, task might be complete
                if not tool_calls:
                    thought_steps.append(thought_step)
                    
                    # Check if task is complete
                    if self._is_task_complete(content):
                        break
                    
                    # Otherwise, add response to messages and continue
                    messages.append({"role": "assistant", "content": content})
                    messages.append({
                        "role": "user",
                        "content": "Please continue with the next step or use a tool to accomplish the task.",
                    })
                    continue

                # Step 2: Execute tools
                thought_step.tool_calls = tool_calls
                tool_results = []

                for tool_call in tool_calls:
                    # Check guardrails
                    guardrail_result = await self.guardrails.check_tool_call(tool_call)
                    if not guardrail_result.allowed:
                        tool_results.append(
                            ToolResultSchema(
                                tool_call_id=tool_call.id,
                                tool_name=tool_call.tool_name,
                                success=False,
                                error=f"Guardrail blocked: {guardrail_result.reason}",
                            )
                        )
                        continue

                    # Check if approval needed
                    needs_approval = self._needs_approval(tool_call, request)
                    
                    if needs_approval:
                        approval_result = await self.approval_manager.request_approval(
                            task_id=request.task_id,
                            tool_call=tool_call,
                            agent_reasoning=content,
                        )

                        if approval_result.status not in (
                            ApprovalStatus.APPROVED,
                            ApprovalStatus.AUTO_APPROVED,
                        ):
                            tool_results.append(
                                ToolResultSchema(
                                    tool_call_id=tool_call.id,
                                    tool_name=tool_call.tool_name,
                                    success=False,
                                    error=f"Approval {approval_result.status}: {approval_result.reviewer_comment or 'No reason given'}",
                                )
                            )
                            continue

                    # Execute tool
                    result = await self._execute_tool(tool_call)
                    tool_results.append(result)

                thought_step.tool_results = tool_results
                thought_steps.append(thought_step)

                # Step 3: Reflect and update
                await self.memory.add_thought_step(thought_step)

                # Update messages with the exchange
                messages.append({
                    "role": "assistant",
                    "content": content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.tool_name,
                                "arguments": str(tc.parameters),
                            },
                        }
                        for tc in tool_calls
                    ],
                })

                for tc, tr in zip(tool_calls, tool_results):
                    result_content = f"Result: {tr.result}" if tr.success else f"Error: {tr.error}"
                    messages.append({
                        "role": "tool",
                        "content": result_content,
                        "tool_call_id": tc.id,
                    })

                # Step 4: Check if we should continue or if task is done
                if all(tr.success for tr in tool_results) and not any(
                    tc.tool_name for tc in tool_calls
                ):
                    break

            # Compile final response
            execution_time = time.monotonic() - start_time
            final_status = TaskStatus.COMPLETED
            final_content = thought_steps[-1].thought if thought_steps else content

            # Check for failures
            has_failures = any(
                not tr.success
                for step in thought_steps
                for tr in step.tool_results
            )
            if has_failures and not any(tr.success for step in thought_steps for tr in step.tool_results):
                final_status = TaskStatus.FAILED

            logger.info(
                "agent_task_completed",
                task_id=request.task_id,
                status=final_status.value,
                steps=step_count,
                execution_time=execution_time,
            )

            return AgentResponse(
                task_id=request.task_id,
                status=final_status,
                result=final_content,
                thought_steps=thought_steps,
                tool_calls_made=sum(len(s.tool_calls) for s in thought_steps),
                total_tokens_used=total_tokens,
                execution_time_seconds=execution_time,
                completed_at=datetime.utcnow(),
            )

        except Exception as e:
            logger.error("agent_task_failed", task_id=request.task_id, error=str(e))
            return AgentResponse(
                task_id=request.task_id,
                status=TaskStatus.FAILED,
                error=str(e),
                thought_steps=thought_steps if "thought_steps" in locals() else [],
                execution_time_seconds=time.monotonic() - start_time,
            )
        finally:
            self._running = False
            self._current_task = None

    async def stream_execute(self, request: AgentRequest) -> AsyncGenerator[Dict[str, Any], None]:
        """Execute a task with streaming updates."""
        start_time = time.monotonic()
        
        yield {
            "type": "status",
            "task_id": request.task_id,
            "status": TaskStatus.RUNNING.value,
            "message": "Task started",
        }

        try:
            await self.memory.clear()
            messages = self._build_messages(request)
            tool_schemas = self.tools.get_tool_schemas()

            step_count = 0
            total_tokens = 0

            while step_count < request.max_steps and self._running:
                step_count += 1
                
                yield {
                    "type": "thinking",
                    "step": step_count,
                    "message": f"Processing step {step_count}...",
                }

                llm_request = LLMRequest(
                    messages=[LLMMessage(role=m["role"], content=m["content"]) for m in messages],
                    model=request.model or self.settings.default_llm_model,
                    tools=tool_schemas,
                )

                try:
                    llm_response = await self.llm_router.complete(
                        llm_request,
                        provider=request.provider or self.settings.default_llm_provider,
                    )
                except Exception as e:
                    yield {"type": "error", "error": str(e)}
                    return

                total_tokens += llm_response.usage.get("total_tokens", 0)
                content = llm_response.content
                tool_calls = llm_response.tool_calls

                yield {
                    "type": "thought",
                    "step": step_count,
                    "content": content,
                }

                if not tool_calls:
                    if self._is_task_complete(content):
                        break
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content": "Continue with the task."})
                    continue

                for tool_call in tool_calls:
                    yield {
                        "type": "tool_call",
                        "tool": tool_call.tool_name,
                        "parameters": tool_call.parameters,
                    }

                    # Execute tool
                    result = await self._execute_tool(tool_call)
                    
                    yield {
                        "type": "tool_result",
                        "tool": tool_call.tool_name,
                        "success": result.success,
                        "result": result.result if result.success else result.error,
                    }

                # Update messages
                messages.append({"role": "assistant", "content": content})
                for tc, result in zip(tool_calls, []):
                    result_text = f"Success: {result.result}" if result.success else f"Error: {result.error}"
                    messages.append({"role": "tool", "content": result_text})

            yield {
                "type": "complete",
                "task_id": request.task_id,
                "status": TaskStatus.COMPLETED.value,
                "result": content,
                "steps": step_count,
                "tokens": total_tokens,
                "execution_time": time.monotonic() - start_time,
            }

        except Exception as e:
            yield {"type": "error", "error": str(e)}

    def _build_messages(self, request: AgentRequest) -> List[Dict[str, str]]:
        """Build the message history for the LLM."""
        messages = []

        # System prompt
        system = request.system_prompt or SYSTEM_PROMPT
        messages.append({"role": "system", "content": system})

        # Add planning prompt if enabled
        if self.settings.agent.planning_enabled:
            messages.append({"role": "system", "content": PLANNING_PROMPT})

        # Context from request
        if request.context:
            context_str = "\n".join(f"{k}: {v}" for k, v in request.context.items())
            messages.append({"role": "system", "content": f"Context:\n{context_str}"})

        # User query
        messages.append({"role": "user", "content": request.query})

        return messages

    async def _execute_tool(self, tool_call: ToolCall) -> ToolResultSchema:
        """Execute a single tool call."""
        tool = self.tools.get(tool_call.tool_name)
        
        if not tool:
            return ToolResultSchema(
                tool_call_id=tool_call.id,
                tool_name=tool_call.tool_name,
                success=False,
                error=f"Tool '{tool_call.tool_name}' not found",
            )

        try:
            result = await tool.execute(**tool_call.parameters)
            
            return ToolResultSchema(
                tool_call_id=tool_call.id,
                tool_name=tool_call.tool_name,
                success=result.success,
                result=result.data,
                error=result.error,
                execution_time_ms=result.execution_time_ms,
                logs=result.logs,
            )

        except Exception as e:
            logger.error(
                "tool_execution_error",
                tool=tool_call.tool_name,
                error=str(e),
            )
            return ToolResultSchema(
                tool_call_id=tool_call.id,
                tool_name=tool_call.tool_name,
                success=False,
                error=str(e),
            )

    def _needs_approval(self, tool_call: ToolCall, request: AgentRequest) -> bool:
        """Determine if a tool call needs human approval."""
        # Check if auto_approve is overridden in request
        if request.auto_approve is not None:
            return not request.auto_approve

        settings = self.settings

        # Check approval threshold
        if tool_call.confidence >= settings.approval.threshold:
            return False

        # Check risk level
        if tool_call.risk_level.value in settings.approval.require_approval_for_risk:
            return True

        # Check tool name patterns
        tool_name = tool_call.tool_name.lower()
        for pattern in settings.approval.always_require_tools:
            if pattern.lower() in tool_name:
                return True

        return False

    def _is_task_complete(self, content: str) -> bool:
        """Check if the agent's response indicates task completion."""
        completion_indicators = [
            "task complete",
            "task is complete",
            "completed successfully",
            "all done",
            "finished",
            "no further action",
            "nothing more to do",
        ]
        content_lower = content.lower()
        return any(indicator in content_lower for indicator in completion_indicators)

    async def stop(self) -> None:
        """Stop the current execution."""
        self._running = False
        logger.info("agent_stopped", task_id=self._current_task)

    @property
    def is_running(self) -> bool:
        return self._running
