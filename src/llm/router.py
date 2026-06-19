"""LLM Router with fallback and load balancing capabilities."""

import asyncio
import time
from typing import Any, Dict, List, Optional, Type

from src.config import get_settings
from src.llm.providers.anthropic import AnthropicProvider
from src.llm.providers.azure import AzureOpenAIProvider
from src.llm.providers.base import (
    BaseLLMProvider,
    LLMContextLengthError,
    LLMProviderError,
    LLMRateLimitError,
)
from src.llm.providers.google import GoogleProvider
from src.llm.providers.local import LocalProvider
from src.llm.providers.openai import OpenAIProvider
from src.models.enums import LLMProvider as LLMProviderEnum
from src.models.schemas import LLMRequest, LLMResponse
from src.utils.logging import get_logger

logger = get_logger(__name__)

PROVIDER_MAP: Dict[LLMProviderEnum, Type[BaseLLMProvider]] = {
    LLMProviderEnum.OPENAI: OpenAIProvider,
    LLMProviderEnum.ANTHROPIC: AnthropicProvider,
    LLMProviderEnum.GOOGLE: GoogleProvider,
    LLMProviderEnum.AZURE_OPENAI: AzureOpenAIProvider,
    LLMProviderEnum.LOCAL: LocalProvider,
}


class LLMRouter:
    """Routes LLM requests with automatic fallback and health tracking."""

    def __init__(self):
        self.settings = get_settings()
        self._providers: Dict[str, BaseLLMProvider] = {}
        self._provider_health: Dict[str, Dict[str, Any]] = {}
        self._request_counts: Dict[str, int] = {}
        self._lock = asyncio.Lock()

    def _create_provider(self, provider_enum: LLMProviderEnum, **overrides) -> BaseLLMProvider:
        """Create a provider instance from configuration."""
        provider_class = PROVIDER_MAP.get(provider_enum)
        if not provider_class:
            raise ValueError(f"Unknown provider: {provider_enum}")

        config = self.settings.llm_providers
        
        kwargs = {
            "model": overrides.get("model", self.settings.default_llm_model),
            "timeout": self.settings.agent.request_timeout,
            "max_retries": self.settings.agent.max_retries,
        }

        if provider_enum == LLMProviderEnum.OPENAI:
            kwargs.update({
                "api_key": config.openai_api_key,
                "base_url": config.openai_base_url,
                "organization_id": config.openai_org_id,
            })
        elif provider_enum == LLMProviderEnum.ANTHROPIC:
            kwargs.update({
                "api_key": config.anthropic_api_key,
                "base_url": config.anthropic_base_url,
            })
        elif provider_enum == LLMProviderEnum.GOOGLE:
            kwargs.update({
                "api_key": config.google_api_key,
                "vertex_project": config.google_vertex_project,
                "vertex_location": config.google_vertex_location,
            })
        elif provider_enum == LLMProviderEnum.AZURE_OPENAI:
            kwargs.update({
                "api_key": config.azure_openai_api_key,
                "base_url": config.azure_openai_endpoint,
                "api_version": config.azure_openai_api_version,
            })
        elif provider_enum == LLMProviderEnum.LOCAL:
            kwargs.update({
                "api_key": config.local_llm_api_key,
                "base_url": config.local_llm_base_url,
            })

        kwargs.update(overrides)
        return provider_class(**kwargs)

    def _get_provider_key(self, provider_enum: LLMProviderEnum, model: str) -> str:
        return f"{provider_enum.value}:{model}"

    async def get_provider(
        self,
        provider_enum: Optional[LLMProviderEnum] = None,
        model: Optional[str] = None,
    ) -> BaseLLMProvider:
        """Get or create a provider instance."""
        provider_enum = provider_enum or self.settings.default_llm_provider
        model = model or self.settings.default_llm_model
        key = self._get_provider_key(provider_enum, model)

        if key not in self._providers:
            self._providers[key] = self._create_provider(provider_enum, model=model)
            self._provider_health[key] = {
                "healthy": True,
                "last_check": time.time(),
                "consecutive_failures": 0,
                "total_requests": 0,
                "failed_requests": 0,
            }

        return self._providers[key]

    async def complete(
        self,
        request: LLMRequest,
        provider: Optional[LLMProviderEnum] = None,
        model: Optional[str] = None,
    ) -> LLMResponse:
        """Send a completion request with automatic fallback."""
        settings = self.settings
        
        # Try primary provider
        primary = provider or settings.default_llm_provider
        providers_to_try = [primary]
        
        # Add fallback providers if enabled
        if settings.agent.fallback_enabled:
            for fallback_name in settings.agent.fallback_providers:
                try:
                    fallback_enum = LLMProviderEnum(fallback_name)
                    if fallback_enum not in providers_to_try:
                        providers_to_try.append(fallback_enum)
                except ValueError:
                    logger.warning(f"Unknown fallback provider: {fallback_name}")

        last_error = None
        
        for provider_enum in providers_to_try:
            key = self._get_provider_key(provider_enum, model or settings.default_llm_model)
            
            try:
                provider_instance = await self.get_provider(provider_enum, model)
                
                # Check health before using
                health = self._provider_health.get(key, {})
                if not health.get("healthy", True):
                    # Try health check
                    is_healthy = await provider_instance.health_check()
                    health["healthy"] = is_healthy
                    if not is_healthy:
                        logger.warning(f"Provider {key} unhealthy, skipping")
                        continue

                response = await provider_instance.complete(request)
                
                # Update health on success
                async with self._lock:
                    health["consecutive_failures"] = 0
                    health["total_requests"] = health.get("total_requests", 0) + 1
                    health["last_success"] = time.time()
                
                return response

            except LLMRateLimitError as e:
                logger.warning(f"Rate limit from {key}: {e}")
                last_error = e
                continue
            except LLMContextLengthError as e:
                logger.warning(f"Context length exceeded for {key}: {e}")
                # Don't retry on context length - reduce and try same provider
                raise
            except LLMProviderError as e:
                logger.error(f"Provider error from {key}: {e}")
                last_error = e
                
                # Update health on failure
                async with self._lock:
                    health["consecutive_failures"] = health.get("consecutive_failures", 0) + 1
                    health["failed_requests"] = health.get("failed_requests", 0) + 1
                    
                    # Mark unhealthy after 3 consecutive failures
                    if health["consecutive_failures"] >= 3:
                        health["healthy"] = False
                
                continue

        # All providers exhausted
        raise LLMProviderError(
            f"All LLM providers exhausted. Last error: {last_error}",
            provider="router",
        )

    async def health_check_all(self) -> Dict[str, bool]:
        """Check health of all configured providers."""
        results = {}
        
        for provider_enum in LLMProviderEnum:
            try:
                provider = await self.get_provider(provider_enum)
                is_healthy = await provider.health_check()
                key = self._get_provider_key(provider_enum, provider.model)
                results[key] = is_healthy
                
                async with self._lock:
                    if key in self._provider_health:
                        self._provider_health[key]["healthy"] = is_healthy
                        self._provider_health[key]["last_check"] = time.time()
                        
            except Exception as e:
                logger.warning(f"Health check failed for {provider_enum}: {e}")
                results[f"{provider_enum.value}:default"] = False
                
        return results

    async def close_all(self) -> None:
        """Close all provider connections."""
        for provider in self._providers.values():
            await provider.close()
        self._providers.clear()

    def get_provider_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all providers."""
        return {k: dict(v) for k, v in self._provider_health.items()}
