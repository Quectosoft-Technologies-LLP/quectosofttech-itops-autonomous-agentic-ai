"""Google Gemini LLM provider implementation."""

import json
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from src.llm.providers.base import BaseLLMProvider, LLMProviderError
from src.models.enums import LLMProvider
from src.models.schemas import LLMMessage, LLMRequest, LLMResponse, ToolCall
from src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleProvider(BaseLLMProvider):
    """Google Gemini API provider."""

    def __init__(self, **kwargs):
        super().__init__(provider=LLMProvider.GOOGLE, **kwargs)
        self.project = kwargs.get("vertex_project")
        self.location = kwargs.get("vertex_location", "us-central1")
        self.base_url = self.base_url or "https://generativelanguage.googleapis.com"

    @property
    def provider_name(self) -> str:
        return "google"

    async def _initialize_client(self) -> None:
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Content-Type": "application/json"},
            timeout=self.timeout,
        )

    async def _send_request(self, request: LLMRequest) -> Dict[str, Any]:
        model = request.model or self.model
        contents = self._format_messages(request.messages)
        
        # Separate system instruction if present
        system_instruction = None
        filtered_contents = []
        for content in contents:
            if content.get("role") == "system":
                system_instruction = {"parts": [{"text": content["parts"][0]["text"]}]}
            else:
                filtered_contents.append(content)

        payload: Dict[str, Any] = {
            "contents": filtered_contents,
            "generationConfig": {
                "temperature": request.temperature or 0.1,
                "maxOutputTokens": request.max_tokens or 4096,
            },
        }

        if system_instruction:
            payload["systemInstruction"] = system_instruction

        if request.tools:
            payload["tools"] = [{"functionDeclarations": self._format_tools(request.tools)}]

        url = f"/v1/models/{model}:generateContent?key={self.api_key}"
        response = await self._client.post(url, json=payload)
        
        if response.status_code != 200:
            error_data = response.json().get("error", {})
            raise LLMProviderError(
                f"Google API error: {error_data.get('message', response.text)}",
                provider="google",
                details={"status_code": response.status_code, "code": error_data.get("code")},
            )

        return response.json()

    async def _send_streaming_request(
        self, request: LLMRequest
    ) -> AsyncGenerator[str, None]:
        model = request.model or self.model
        contents = self._format_messages(request.messages)
        
        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature or 0.1,
                "maxOutputTokens": request.max_tokens or 4096,
            },
        }

        url = f"/v1/models/{model}:streamGenerateContent?key={self.api_key}"
        async with self._client.post(url, json=payload) as response:
            async for line in response.aiter_lines():
                if line.strip():
                    yield line

    def _parse_response(self, raw_response: Dict[str, Any]) -> LLMResponse:
        candidates = raw_response.get("candidates", [])
        if not candidates:
            return LLMResponse(
                content="",
                model=self.model,
                provider=LLMProvider.GOOGLE,
            )

        content = candidates[0].get("content", {})
        parts = content.get("parts", [])
        
        text_content = ""
        tool_calls = []

        for part in parts:
            if "text" in part:
                text_content += part["text"]
            elif "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(
                    ToolCall(
                        tool_name=fc.get("name", ""),
                        parameters=fc.get("args", {}),
                    )
                )

        usage = raw_response.get("usageMetadata", {})
        
        return LLMResponse(
            content=text_content,
            tool_calls=tool_calls,
            usage={
                "prompt_tokens": usage.get("promptTokenCount", 0),
                "completion_tokens": usage.get("candidatesTokenCount", 0),
                "total_tokens": usage.get("totalTokenCount", 0),
            },
            model=self.model,
            provider=LLMProvider.GOOGLE,
            finish_reason=candidates[0].get("finishReason"),
        )

    def _parse_stream_chunk(self, chunk: str) -> Optional[str]:
        try:
            data = json.loads(chunk)
            candidates = data.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                for part in parts:
                    if "text" in part:
                        return part["text"]
        except json.JSONDecodeError:
            pass
        return None

    def _format_messages(self, messages: List[LLMMessage]) -> List[Dict[str, Any]]:
        """Format messages for Gemini API.
        
        Gemini uses 'user' and 'model' roles, with 'parts' containing 'text'.
        System messages are handled separately.
        """
        formatted = []
        for msg in messages:
            role = msg.role
            if role == "assistant":
                role = "model"
            elif role == "system":
                # System messages kept as-is for separate handling
                formatted.append({"role": "system", "parts": [{"text": msg.content}]})
                continue
            
            formatted.append({"role": role, "parts": [{"text": msg.content}]})
        return formatted

    def _format_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert OpenAI-style tools to Gemini function declarations."""
        declarations = []
        for tool in tools:
            if tool["type"] == "function":
                func = tool["function"]
                declarations.append({
                    "name": func["name"],
                    "description": func.get("description", ""),
                    "parameters": func.get("parameters", {"type": "object", "properties": {}}),
                })
        return declarations

    def _extract_tool_calls(self, raw_response: Dict[str, Any]) -> List[ToolCall]:
        # Already extracted in _parse_response
        return []
