"""Azure OpenAI LLM provider implementation."""

import json
from typing import Any, AsyncGenerator, Dict, List

import httpx

from src.llm.providers.base import BaseLLMProvider, LLMProviderError
from src.models.enums import LLMProvider
from src.models.schemas import LLMMessage, LLMRequest, LLMResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)


class AzureOpenAIProvider(BaseLLMProvider):
    """Azure OpenAI API provider."""

    def __init__(self, **kwargs):
        super().__init__(provider=LLMProvider.AZURE_OPENAI, **kwargs)
        self.api_version = kwargs.get("api_version", "2024-02-01")

    @property
    def provider_name(self) -> str:
        return "azure_openai"

    async def _initialize_client(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "api-key": self.api_key,
                "Content-Type": "application/json",
            },
            timeout=self.timeout,
        )

    async def _send_request(self, request: LLMRequest) -> Dict[str, Any]:
        payload = {
            "messages": self._format_messages(request.messages),
            "temperature": request.temperature or 0.1,
            "max_tokens": request.max_tokens,
        }

        if request.tools:
            payload["tools"] = self._format_tools(request.tools)
            payload["tool_choice"] = "auto"

        model = request.model or self.model
        url = f"/openai/deployments/{model}/chat/completions?api-version={self.api_version}"
        
        response = await self._client.post(url, json=payload)
        
        if response.status_code != 200:
            error_data = response.json().get("error", {})
            raise LLMProviderError(
                f"Azure OpenAI error: {error_data.get('message', response.text)}",
                provider="azure_openai",
                details={
                    "status_code": response.status_code,
                    "code": error_data.get("code"),
                },
            )

        return response.json()

    async def _send_streaming_request(
        self, request: LLMRequest
    ) -> AsyncGenerator[str, None]:
        payload = {
            "messages": self._format_messages(request.messages),
            "temperature": request.temperature or 0.1,
            "stream": True,
        }

        model = request.model or self.model
        url = f"/openai/deployments/{model}/chat/completions?api-version={self.api_version}"

        async with self._client.post(url, json=payload) as response:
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
            provider=LLMProvider.AZURE_OPENAI,
            finish_reason=choice.get("finish_reason"),
        )

    def _parse_stream_chunk(self, chunk: str) -> str | None:
        try:
            data = json.loads(chunk)
            return data["choices"][0].get("delta", {}).get("content")
        except (json.JSONDecodeError, KeyError):
            return None

    def _format_messages(self, messages: List[LLMMessage]) -> List[Dict[str, Any]]:
        return [{"role": m.role, "content": m.content} for m in messages]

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
