"""Shared async Redis client manager with cooldown recovery after transient outages."""

from __future__ import annotations

import time
from typing import Any


class AsyncRedisManager:
    """Manage a lazy async Redis client that automatically retries after a cooldown."""

    def __init__(self, redis_url: str | None, *, cooldown_seconds: float = 30.0) -> None:
        self.redis_url = redis_url or ""
        self._cooldown_seconds = max(0.1, float(cooldown_seconds))
        self._client: Any | None = None
        self._retry_after: float = 0.0

    async def get_client(self) -> Any | None:
        if not self.redis_url:
            return None
        if self._client is not None:
            return self._client
        if time.monotonic() < self._retry_after:
            return None

        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(self.redis_url, decode_responses=True, socket_connect_timeout=0.5)
            await client.ping()
            self._client = client
            self._retry_after = 0.0
            return self._client
        except Exception:
            self.mark_failure()
            return None

    def mark_failure(self) -> None:
        """Drop the active client and defer reconnect attempts until cooldown expires."""
        self._client = None
        self._retry_after = time.monotonic() + self._cooldown_seconds

    def reset(self) -> None:
        """Reset cached client and cooldown timer (primarily for isolated tests)."""
        self._client = None
        self._retry_after = 0.0
