"""Agent memory management with working and long-term memory."""

import asyncio
import json
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from src.models.schemas import ThoughtStep, ToolResult
from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class MemoryEntry:
    """A single memory entry."""

    content: str
    entry_type: str  # thought, action, observation, reflection
    timestamp: float
    metadata: Dict[str, Any]
    importance: float = 1.0  # 0-1, higher = more important


class AgentMemory:
    """Manages agent memory with working and episodic components."""

    def __init__(
        self,
        max_working_memory: int = 10,
        max_context_tokens: int = 6000,
        summarization_threshold: int = 8,
    ):
        self.max_working_memory = max_working_memory
        self.max_context_tokens = max_context_tokens
        self.summarization_threshold = summarization_threshold
        
        self.working_memory: List[MemoryEntry] = []
        self.episodic_memory: List[MemoryEntry] = []
        self.summaries: List[str] = []
        self._token_count = 0
        self._lock = asyncio.Lock()

    async def add(
        self,
        content: str,
        entry_type: str = "observation",
        importance: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Add an entry to working memory."""
        entry = MemoryEntry(
            content=content,
            entry_type=entry_type,
            timestamp=time.time(),
            metadata=metadata or {},
            importance=importance,
        )

        async with self._lock:
            self.working_memory.append(entry)
            self._token_count += len(content.split())  # rough estimate

            # Summarize if working memory is getting full
            if len(self.working_memory) >= self.summarization_threshold:
                await self._summarize_oldest()

            # Trim if exceeds max
            while len(self.working_memory) > self.max_working_memory:
                oldest = self.working_memory.pop(0)
                self.episodic_memory.append(oldest)
                self._token_count -= len(oldest.content.split())

    async def add_thought_step(self, step: ThoughtStep) -> None:
        """Add a thought step to memory."""
        # Add the thought
        await self.add(
            content=f"Step {step.step_number}: {step.thought}",
            entry_type="thought",
            importance=step.confidence,
            metadata={"step_number": step.step_number, "confidence": step.confidence},
        )

        # Add tool results as observations
        for result in step.tool_results:
            if result.success:
                await self.add(
                    content=f"Tool '{result.tool_name}' result: {str(result.result)[:500]}",
                    entry_type="observation",
                    metadata={"tool_name": result.tool_name, "success": True},
                )
            else:
                await self.add(
                    content=f"Tool '{result.tool_name}' failed: {result.error}",
                    entry_type="observation",
                    importance=1.5,  # Errors are more important
                    metadata={"tool_name": result.tool_name, "success": False},
                )

    async def get_context(self) -> str:
        """Get memory context as a formatted string for the LLM."""
        async with self._lock:
            parts = []

            # Add summaries first
            if self.summaries:
                parts.append("=== Previous Context (Summarized) ===")
                parts.extend(self.summaries)

            # Add working memory
            if self.working_memory:
                parts.append("=== Recent Actions and Observations ===")
                for entry in self.working_memory:
                    parts.append(f"[{entry.entry_type}] {entry.content}")

            return "\n".join(parts)

    async def get_relevant_memories(
        self,
        query: str,
        limit: int = 5,
    ) -> List[MemoryEntry]:
        """Retrieve relevant memories from episodic memory (simple keyword matching)."""
        query_terms = query.lower().split()
        scored = []

        for entry in self.episodic_memory:
            score = 0
            entry_text = entry.content.lower()
            for term in query_terms:
                if term in entry_text:
                    score += 1
            score *= entry.importance
            scored.append((score, entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [entry for _, entry in scored[:limit]]

    async def _summarize_oldest(self) -> None:
        """Summarize oldest entries to free up working memory."""
        to_summarize = self.working_memory[:3]
        self.working_memory = self.working_memory[3:]

        summary = f"Steps {to_summarize[0].metadata.get('step_number', '?')} to " \
                  f"{to_summarize[-1].metadata.get('step_number', '?')}: " \
                  f"Executed {len([e for e in to_summarize if e.entry_type == 'observation'])} tools. " \
                  f"Key findings: {'; '.join(e.content[:100] for e in to_summarize if e.importance > 0.8)}"

        self.summaries.append(summary)

        for entry in to_summarize:
            self.episodic_memory.append(entry)
            self._token_count -= len(entry.content.split())

    async def clear(self) -> None:
        """Clear all memory."""
        async with self._lock:
            self.working_memory.clear()
            self.episodic_memory.clear()
            self.summaries.clear()
            self._token_count = 0

    def get_stats(self) -> Dict[str, Any]:
        return {
            "working_memory_size": len(self.working_memory),
            "episodic_memory_size": len(self.episodic_memory),
            "summaries_count": len(self.summaries),
            "estimated_tokens": self._token_count,
        }
