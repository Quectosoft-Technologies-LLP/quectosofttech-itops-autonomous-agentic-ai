"""Base class for LLM providers."""

import time
from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Dict, List, Optional, TypeVar, Generic

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.models.enums import LLMProvider as LLMProviderEnum
from src.models.schemas import LLMMessage, LLMRequest, LLMResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class LLMProviderError(Exception):
    """Base exception for LLM provider errors."""

    def __init__(self, message: str, provider: str = "unknown", details: Optional[Dict] = None):
        super().__init__(message)
        self.provider = provider
        self.details = details or {}


class LLMRateLimitError(LLMProviderError):
    """Raised when rate limit is hit."""
    pass


class LLMAuthenticationError(LLMProviderError):
    """Raised when authentication fails."""
    pass


class LLMContextLengthError(LLMProviderError):
    """Raised when context length is exceeded."""
    pass


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(
        self,
        provider: LLMProviderEnum,
        model: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = 60,
        max_retries: int = 3,
        **kwargs: Any,
    ):
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.max_retries = max_retries
        self.extra_params = kwargs
        self._client = None

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name."""
        pass

    @abstractmethod
    async def _initialize_client(self) -> None:
        """Initialize the HTTP client for this provider."""
        pass

    @abstractmethod
    async def _send_request(self, request: LLMRequest) -> Dict[str, Any]:
        """Send a request to the LLM API and return raw response."""
        pass

    @abstractmethod
    async def _send_streaming_request(
        self, request: LLMRequest
    ) -> AsyncGenerator[str, None]:
        """Send a streaming request to the LLM API."""
        pass

    @abstractmethod
    def _parse_response(self, raw_response: Dict[str, Any]) -> LLMResponse:
        """Parse the raw API response into an LLMResponse."""
        pass

    @abstractmethod
    def _parse_stream_chunk(self, chunk: str) -> Optional[str]:
        """Parse a streaming chunk and return content if available."""
        pass

    @abstractmethod
    def _format_messages(self, messages: List[LLMMessage]) -> List[Dict[str, Any]]:
        """Format messages for this provider's API."""
        pass

    @abstractmethod
    def _format_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Format tool definitions for this provider's API."""
        pass

    @abstractmethod
    def _extract_tool_calls(self, raw_response: Dict[str, Any]) -> List[ToolCall]:
        """Extract tool calls from the raw response."""
        pass

    def _get_retry_decorator(self):
        """Get retry decorator with provider-specific settings."""
        return retry(
            retry=retry_if_exception_type(
                (LLMProviderError, ConnectionError, TimeoutError)
            ),
            stop=stop_after_attempt(self.max_retries),
            wait=wait_exponential(multiplier=1, min=2, max=30),
            reraise=True,
        )

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request and return the response."""
        if not self._client:
            await self._initialize_client()

        start_time = time.monotonic()
        
        try:
            # Format request for this provider
            formatted_messages = self._format_messages(request.messages)
            request.messages = [
                LLMMessage(role=m["role"], content=m.get("content", ""))
                for m in formatted_messages
            ]
            
            raw_response = await self._send_request(request)
            response = self._parse_response(raw_response)
            response.latency_ms = (time.monotonic() - start_time) * 1000
            response.provider = self.provider
            
            logger.info(
                "llm_request_completed",
                provider=self.provider_name,
                model=response.model,
                latency_ms=response.latency_ms,
                tokens_used=response.usage.get("total_tokens", 0),
            )
            
            return response
            
        except Exception as e:
            logger.error(
                "llm_request_failed",
                provider=self.provider_name,
                error=str(e),
                latency_ms=(time.monotonic() - start_time) * 1000,
            )
            raise self._classify_error(e)

    async def stream(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """Send a streaming request and yield content chunks."""
        if not self._client:
            await self._initialize_client()

        async for chunk in self._send_streaming_request(request):
            content = self._parse_stream_chunk(chunk)
            if content:
                yield content

    def _classify_error(self, error: Exception) -> LLMProviderError:
        """Classify an exception into a provider-specific error."""
        error_str = str(error).lower()
        
        if "rate limit" in error_str or "429" in error_str:
            return LLMRateLimitError(str(error), self.provider_name)
        elif "auth" in error_str or "401" in error_str or "403" in error_str:
            return LLMAuthenticationError(str(error), self.provider_name)
        elif "context length" in error_str or "too long" in error_str or "413" in error_str:
            return LLMContextLengthError(str(error), self.provider_name)
        else:
            return LLMProviderError(str(error), self.provider_name)

    async def health_check(self) -> bool:
        """Check if the provider is healthy and accessible."""
        try:
            test_request = LLMRequest(
                messages=[LLMMessage(role="user", content="Hi")],
                max_tokens=5,
            )
            response = await self.complete(test_request)
            return response.content is not None
        except Exception as e:
            logger.warning(
                "llm_health_check_failed",
                provider=self.provider_name,
                error=str(e),
            )
            return False

    async def close(self) -> None:
        """Close the provider client and release resources."""
        if self._client:
            await self._client.aclose()
            self._client = None

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(provider={self.provider_name}, model={self.model})"
