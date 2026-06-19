"""Redis cache implementation."""

import json
import pickle
from typing import Any, Optional

import redis.asyncio as redis

from src.config import get_settings
from src.utils.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class CacheManager:
    """Redis cache manager for the application."""

    def __init__(self):
        self._redis: Optional[redis.Redis] = None
        self._settings = settings

    async def connect(self) -> None:
        """Connect to Redis."""
        self._redis = redis.from_url(
            self._settings.redis_url,
            max_connections=self._settings.redis.pool_size,
            socket_timeout=self._settings.redis.socket_timeout,
            socket_connect_timeout=self._settings.redis.socket_connect_timeout,
            retry_on_timeout=self._settings.redis.retry_on_timeout,
        )
        logger.info("cache_connected")

    async def disconnect(self) -> None:
        """Disconnect from Redis."""
        if self._redis:
            await self._redis.close()
            logger.info("cache_disconnected")

    async def get(self, key: str) -> Optional[Any]:
        """Get a value from cache."""
        if not self._redis:
            return None
        
        try:
            data = await self._redis.get(key)
            if data:
                return pickle.loads(data)
            return None
        except Exception as e:
            logger.warning("cache_get_error", key=key, error=str(e))
            return None

    async def set(
        self,
        key: str,
        value: Any,
        ttl: int = 3600,
    ) -> None:
        """Set a value in cache with TTL."""
        if not self._redis:
            return
        
        try:
            serialized = pickle.dumps(value)
            await self._redis.setex(key, ttl, serialized)
        except Exception as e:
            logger.warning("cache_set_error", key=key, error=str(e))

    async def delete(self, key: str) -> None:
        """Delete a key from cache."""
        if not self._redis:
            return
        
        try:
            await self._redis.delete(key)
        except Exception as e:
            logger.warning("cache_delete_error", key=key, error=str(e))

    async def exists(self, key: str) -> bool:
        """Check if a key exists in cache."""
        if not self._redis:
            return False
        
        try:
            return await self._redis.exists(key) > 0
        except Exception:
            return False

    async def increment(self, key: str, amount: int = 1) -> int:
        """Increment a counter."""
        if not self._redis:
            return 0
        
        try:
            return await self._redis.incrby(key, amount)
        except Exception as e:
            logger.warning("cache_increment_error", key=key, error=str(e))
            return 0

    async def expire(self, key: str, ttl: int) -> None:
        """Set expiry on a key."""
        if not self._redis:
            return
        
        try:
            await self._redis.expire(key, ttl)
        except Exception as e:
            logger.warning("cache_expire_error", key=key, error=str(e))


# Global cache instance
cache = CacheManager()
