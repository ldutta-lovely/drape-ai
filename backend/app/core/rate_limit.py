"""Sliding-window rate limiter and request body size guard."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict, deque
from typing import Any

from fastapi import Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import DrapeAIError


class MaxBodySizeMiddleware:
    """ASGI middleware enforcing a hard upper bound on incoming request body bytes."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    resp = JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content={
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": f"Request body exceeds limit of {self.max_bytes} bytes.",
                            }
                        },
                    )
                    await resp(scope, receive, send)
                    return
            except ValueError:
                pass

        received_bytes = 0

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_bytes:
                    raise DrapeAIError(
                        code="PAYLOAD_TOO_LARGE",
                        message=f"Request body exceeds limit of {self.max_bytes} bytes.",
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    )
            return message

        await self.app(scope, limited_receive, send)


class SlidingWindowRateLimiter:
    """Rate limiter supporting Redis sorted sets with safe in-memory fallback."""

    def __init__(self, redis_url: str | None = None) -> None:
        self.redis_url = redis_url
        self._memory_windows: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._redis_client: Any = None
        self._redis_disabled = False

    async def _get_redis(self) -> Any:
        if self._redis_disabled or not self.redis_url:
            return None
        if self._redis_client is None:
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(self.redis_url, decode_responses=True, socket_connect_timeout=0.5)
                await client.ping()
                self._redis_client = client
            except Exception:
                self._redis_disabled = True
                return None
        return self._redis_client

    async def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.time()
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                cutoff = now - window_seconds
                pipe = redis_client.pipeline()
                pipe.zremrangebyscore(key, 0, cutoff)
                pipe.zadd(key, {f"{now}:{uuid.uuid4().hex[:8]}": now})
                pipe.zcard(key)
                pipe.expire(key, window_seconds)
                results = await pipe.execute()
                count = int(results[2])
                if count > limit:
                    raise DrapeAIError(
                        code="RATE_LIMIT_EXCEEDED",
                        message=f"Rate limit exceeded ({limit} requests per {window_seconds}s).",
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    )
                return
            except DrapeAIError:
                raise
            except Exception:
                self._redis_disabled = True

        async with self._lock:
            dq = self._memory_windows[key]
            cutoff = now - window_seconds
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                raise DrapeAIError(
                    code="RATE_LIMIT_EXCEEDED",
                    message=f"Rate limit exceeded ({limit} requests per {window_seconds}s).",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            dq.append(now)

    def reset(self) -> None:
        self._memory_windows.clear()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns X-Request-ID and binds it into structured logging context."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        import uuid

        from app.core.logging import request_id_ctx

        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:16]}"
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)
