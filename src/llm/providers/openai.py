"""OpenAI LLM provider implementation."""

import json
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from src.llm.providers.base import BaseLLMProvider, LLMProviderError
from src.models.enums import LLMProvider
from src.models.schemas import LLMMessage, LLMRequest, LLMResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)


class OpenAIProvider(BaseLLMProvider):
    """OpenAI API provider (also compatible with OpenAI-compatible endpoints)."""

    def __init__(self, **kwargs):
        super().__init__(provider=LLMProvider.OPENAI, **kwargs)
        self.base_url = self.base_url or "https://api.openai.com/v1"

    @property
    def provider_name(self) -> str:
        return "openai"

    async def _initialize_client(self) -> None:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.extra_params.get("organization_id"):
            headers["OpenAI-Organization"] = self.extra_params["organization_id"]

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

        if request.response_format:
            payload["response_format"] = request.response_format

        response = await self._client.post("/chat/completions", json=payload)
        
        if response.status_code != 200:
            error_data = response.json().get("error", {})
            raise LLMProviderError(
                f"OpenAI API error: {error_data.get('message', response.text)}",
                provider="openai",
                details={"status_code": response.status_code, "type": error_data.get("type")},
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
        
        tool_calls = self._extract_tool_calls(raw_response)
        
        return LLMResponse(
            content=message.get("content", ""),
            tool_calls=tool_calls,
            usage={
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            },
            model=raw_response.get("model", self.model),
            provider=LLMProvider.OPENAI,
            finish_reason=choice.get("finish_reason"),
        )

    def _parse_stream_chunk(self, chunk: str) -> Optional[str]:
        try:
            data = json.loads(chunk)
            delta = data["choices"][0].get("delta", {})
            return delta.get("content")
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
        return tools  # OpenAI format is the standard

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
                    reason=arguments.get("reason"),
                )
            )

        return tool_calls
