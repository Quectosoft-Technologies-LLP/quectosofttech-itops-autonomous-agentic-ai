"""Local/self-hosted LLM provider (Ollama, vLLM, LM Studio, etc.)."""

import json
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from src.llm.providers.base import BaseLLMProvider, LLMProviderError
from src.models.enums import LLMProvider
from src.models.schemas import LLMMessage, LLMRequest, LLMResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)


class LocalProvider(BaseLLMProvider):
    """Local LLM provider for Ollama, vLLM, LM Studio, etc.
    
    Uses OpenAI-compatible API format which most local servers support.
    """

    def __init__(self, **kwargs):
        super().__init__(provider=LLMProvider.LOCAL, **kwargs)
        self.base_url = self.base_url or "http://localhost:11434/v1"

    @property
    def provider_name(self) -> str:
        return "local"

    async def _initialize_client(self) -> None:
        headers = {
            "Content-Type": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=headers,
            timeout=self.timeout,
        )

    async def _send_request(self, request: LLMRequest) -> Dict[str, Any]:
        payload = {
            "model": request.model or self.model,
            "messages": self._format_messages(request.messages),
            "temperature": request.temperature or 0.1,
            "max_tokens": request.max_tokens,
        }

        if request.tools:
            payload["tools"] = self._format_tools(request.tools)
            payload["tool_choice"] = "auto"

        response = await self._client.post("/chat/completions", json=payload)
        
        if response.status_code != 200:
            raise LLMProviderError(
                f"Local LLM error: {response.text}",
                provider="local",
                details={"status_code": response.status_code, "url": str(self._client.base_url)},
            )

        return response.json()

    async def _send_streaming_request(
        self, request: LLMRequest
    ) -> AsyncGenerator[str, None]:
        payload = {
            "model": request.model or self.model,
            "messages": self._format_messages(request.messages),
            "temperature": request.temperature or 0.1,
            "stream": True,
        }

        async with self._client.post("/chat/completions", json=payload) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    chunk = line[6:]
                    if chunk == "[DONE]":
                        break
                    yield chunk

    def _parse_response(self, raw_response: Dict[str, Any]) -> LLMResponse:
        choice = raw_response["choices"][0]
        message = choice["message"]
        usage = raw_response.get("usage", {})
        
        return LLMResponse(
            content=message.get("content", ""),
            tool_calls=self._extract_tool_calls(raw_response),
            usage={
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            },
            model=raw_response.get("model", self.model),
            provider=LLMProvider.LOCAL,
            finish_reason=choice.get("finish_reason"),
        )

    def _parse_stream_chunk(self, chunk: str) -> Optional[str]:
        try:
            data = json.loads(chunk)
            return data["choices"][0].get("delta", {}).get("content")
        except (json.JSONDecodeError, KeyError):
            return None

    def _format_messages(self, messages: List[LLMMessage]) -> List[Dict[str, Any]]:
        formatted = []
        for msg in messages:
            formatted_msg = {"role": msg.role, "content": msg.content}
            if msg.tool_calls:
                formatted_msg["tool_calls"] = msg.tool_calls
            if msg.tool_call_id:
                formatted_msg["tool_call_id"] = msg.tool_call_id
            formatted.append(formatted_msg)
        return formatted

    def _format_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return tools

    def _extract_tool_calls(self, raw_response: Dict[str, Any]) -> List[ToolCall]:
        choice = raw_response["choices"][0]
        message = choice.get("message", {})
        tool_calls = []

        for tc in message.get("tool_calls", []):
            function = tc.get("function", {})
            try:
                arguments = json.loads(function.get("arguments", "{}"))
            except json.JSONDecodeError:
                arguments = {}

            tool_calls.append(
                ToolCall(
                    tool_name=function.get("name", ""),
                    parameters=arguments,
                )
            )

        return tool_calls
