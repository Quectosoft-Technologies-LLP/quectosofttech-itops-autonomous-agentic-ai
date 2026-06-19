"""Anthropic Claude LLM provider implementation."""

import json
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from src.llm.providers.base import BaseLLMProvider, LLMProviderError
from src.models.enums import LLMProvider
from src.models.schemas import LLMMessage, LLMRequest, LLMResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude API provider."""

    def __init__(self, **kwargs):
        super().__init__(provider=LLMProvider.ANTHROPIC, **kwargs)
        self.base_url = self.base_url or "https://api.anthropic.com"

    @property
    def provider_name(self) -> str:
        return "anthropic"

    async def _initialize_client(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            timeout=self.timeout,
        )

    async def _send_request(self, request: LLMRequest) -> Dict[str, Any]:
        messages = self._format_messages(request.messages)
        
        # Separate system message from conversation
        system_message = ""
        conversation_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_message = msg["content"]
            else:
                conversation_messages.append(msg)

        payload: Dict[str, Any] = {
            "model": request.model or self.model,
            "messages": conversation_messages,
            "max_tokens": request.max_tokens or 4096,
            "temperature": request.temperature or 0.1,
        }

        if system_message:
            payload["system"] = system_message

        if request.tools:
            payload["tools"] = self._format_tools(request.tools)
            # Anthropic doesn't use tool_choice auto, it defaults to auto when tools present

        response = await self._client.post("/v1/messages", json=payload)
        
        if response.status_code != 200:
            error_data = response.json().get("error", {})
            raise LLMProviderError(
                f"Anthropic API error: {error_data.get('message', response.text)}",
                provider="anthropic",
                details={"status_code": response.status_code, "type": error_data.get("type")},
            )

        return response.json()

    async def _send_streaming_request(
        self, request: LLMRequest
    ) -> AsyncGenerator[str, None]:
        messages = self._format_messages(request.messages)
        conversation_messages = [m for m in messages if m["role"] != "system"]
        system_message = next((m["content"] for m in messages if m["role"] == "system"), "")

        payload = {
            "model": request.model or self.model,
            "messages": conversation_messages,
            "max_tokens": request.max_tokens or 4096,
            "stream": True,
        }
        if system_message:
            payload["system"] = system_message

        async with self._client.post("/v1/messages", json=payload) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    yield line[6:]

    def _parse_response(self, raw_response: Dict[str, Any]) -> LLMResponse:
        content_blocks = raw_response.get("content", [])
        text_content = ""
        tool_calls = []

        for block in content_blocks:
            if block["type"] == "text":
                text_content += block["text"]
            elif block["type"] == "tool_use":
                tool_calls.append(
                    ToolCall(
                        tool_name=block.get("name", ""),
                        parameters=block.get("input", {}),
                    )
                )

        usage = raw_response.get("usage", {})
        
        return LLMResponse(
            content=text_content,
            tool_calls=tool_calls,
            usage={
                "prompt_tokens": usage.get("input_tokens", 0),
                "completion_tokens": usage.get("output_tokens", 0),
                "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
            },
            model=raw_response.get("model", self.model),
            provider=LLMProvider.ANTHROPIC,
            finish_reason=raw_response.get("stop_reason"),
        )

    def _parse_stream_chunk(self, chunk: str) -> Optional[str]:
        try:
            data = json.loads(chunk)
            if data.get("type") == "content_block_delta":
                return data.get("delta", {}).get("text")
        except json.JSONDecodeError:
            pass
        return None

    def _format_messages(self, messages: List[LLMMessage]) -> List[Dict[str, Any]]:
        """Format messages for Anthropic API.
        
        Anthropic uses 'user' and 'assistant' only, with a separate 'system' parameter.
        Tool results use 'tool_result' content blocks.
        """
        formatted = []
        for msg in messages:
            if msg.role == "tool":
                # Anthropic expects tool results as user messages with tool_result content
                formatted.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": msg.tool_call_id or "unknown",
                            "content": msg.content,
                        }
                    ],
                })
            else:
                formatted.append({"role": msg.role, "content": msg.content})
        return formatted

    def _format_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert OpenAI-style tools to Anthropic format."""
        anthropic_tools = []
        for tool in tools:
            if tool["type"] == "function":
                func = tool["function"]
                anthropic_tools.append({
                    "name": func["name"],
                    "description": func.get("description", ""),
                    "input_schema": func.get("parameters", {"type": "object", "properties": {}}),
                })
        return anthropic_tools

    def _extract_tool_calls(self, raw_response: Dict[str, Any]) -> List[ToolCall]:
        # Already extracted in _parse_response
        return []
