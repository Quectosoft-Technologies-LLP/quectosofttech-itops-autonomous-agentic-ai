"""Token management utilities for LLM requests."""

import asyncio
from dataclasses import dataclass
from typing import Dict, List, Optional

from src.models.schemas import LLMMessage
from src.utils.logging import get_logger

logger = get_logger(__name__)

# Approximate token counts (very rough heuristic)
# More accurate for production: use tiktoken or provider-specific tokenizers
CHARS_PER_TOKEN = 4


@dataclass
class TokenCount:
    """Token count information."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class TokenManager:
    """Manages token counting and budget enforcement."""

    def __init__(
        self,
        max_tokens_per_request: int = 8192,
        max_tokens_per_minute: int = 100000,
        warning_threshold: float = 0.8,
    ):
        self.max_tokens_per_request = max_tokens_per_request
        self.max_tokens_per_minute = max_tokens_per_minute
        self.warning_threshold = warning_threshold
        self._minute_tokens = 0
        self._minute_start = 0.0
        self._lock = asyncio.Lock()

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for text."""
        # Simple heuristic: ~4 characters per token for English text
        # For production, use tiktoken or provider-specific tokenizers
        return max(1, len(text) // CHARS_PER_TOKEN)

    def estimate_message_tokens(self, messages: List[LLMMessage]) -> int:
        """Estimate tokens for a list of messages."""
        total = 0
        for msg in messages:
            # Base tokens per message (role, formatting)
            total += 4
            total += self.estimate_tokens(msg.content)
            # Tool calls
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    total += self.estimate_tokens(str(tc))
        # Add completion overhead
        total += 3
        return total

    async def check_budget(self, estimated_tokens: int) -> bool:
        """Check if request is within token budget."""
        async with self._lock:
            now = asyncio.get_event_loop().time()
            
            # Reset minute counter
            if now - self._minute_start > 60:
                self._minute_tokens = 0
                self._minute_start = now

            projected = self._minute_tokens + estimated_tokens
            
            if projected > self.max_tokens_per_minute:
                logger.warning(
                    "Token rate limit would be exceeded",
                    projected=projected,
                    limit=self.max_tokens_per_minute,
                )
                return False

            if estimated_tokens > self.max_tokens_per_request:
                logger.warning(
                    "Token per-request limit exceeded",
                    requested=estimated_tokens,
                    limit=self.max_tokens_per_request,
                )
                return False

            self._minute_tokens += estimated_tokens
            return True

    def get_context_fit(
        self,
        messages: List[LLMMessage],
        max_context_tokens: int,
    ) -> tuple[List[LLMMessage], int]:
        """Truncate messages to fit within context window.
        
        Returns fitted messages and estimated token count.
        """
        estimated = self.estimate_message_tokens(messages)
        
        if estimated <= max_context_tokens:
            return messages, estimated

        # Truncate: keep system message, remove oldest user/assistant messages
        system_messages = [m for m in messages if m.role == "system"]
        other_messages = [m for m in messages if m.role != "system"]
        
        # Always keep at least the last few messages
        min_messages = 2
        
        while estimated > max_context_tokens and len(other_messages) > min_messages:
            other_messages.pop(0)  # Remove oldest
            estimated = self.estimate_message_tokens(system_messages + other_messages)

        fitted = system_messages + other_messages
        
        logger.warning(
            "Messages truncated to fit context window",
            original_count=len(messages),
            fitted_count=len(fitted),
            estimated_tokens=estimated,
        )
        
        return fitted, estimated

    async def record_usage(self, tokens_used: int) -> Dict[str, any]:
        """Record token usage and return status."""
        async with self._lock:
            now = asyncio.get_event_loop().time()
            
            if now - self._minute_start > 60:
                self._minute_tokens = 0
                self._minute_start = now

            self._minute_tokens += tokens_used
            
            utilization = self._minute_tokens / self.max_tokens_per_minute
            
            return {
                "minute_tokens_used": self._minute_tokens,
                "minute_limit": self.max_tokens_per_minute,
                "utilization": utilization,
                "warning": utilization > self.warning_threshold,
            }
