"""Sliding-window rate limiter and request body size guard."""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from collections import defaultdict, deque
from typing import Any

from fastapi import Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import DrapeAIError
from app.core.redis_client import AsyncRedisManager

_VALID_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class _BodyLimitExceeded(Exception):
    """Internal signal raised when streamed body bytes exceed max_bytes."""


def _payload_too_large_response(max_bytes: int) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        content={
            "error": {
                "code": "PAYLOAD_TOO_LARGE",
                "message": f"Request body exceeds limit of {max_bytes} bytes.",
            }
        },
    )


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
                    resp = _payload_too_large_response(self.max_bytes)
                    await resp(scope, receive, send)
                    return
            except ValueError:
                pass

        received_bytes = 0
        overflowed = False
        response_started = False
        overflow_sent = False

        async def _send_overflow() -> None:
            nonlocal overflow_sent, response_started
            if overflow_sent or response_started:
                return
            overflow_sent = True
            response_started = True
            resp = _payload_too_large_response(self.max_bytes)
            await resp(scope, receive, send)

        async def wrapped_send(message: Message) -> None:
            nonlocal response_started
            if overflowed:
                # Downstream framework error wrappers (e.g., FastAPI body parser) turn stream
                # aborts into HTTP 400; replace that response cleanly with HTTP 413.
                if message["type"] == "http.response.start":
                    await _send_overflow()
                return
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        async def limited_receive() -> Message:
            nonlocal received_bytes, overflowed
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_bytes:
                    overflowed = True
                    raise _BodyLimitExceeded()
            return message

        try:
            await self.app(scope, limited_receive, wrapped_send)
        except _BodyLimitExceeded:
            await _send_overflow()
        else:
            if overflowed and not overflow_sent:
                await _send_overflow()


class SlidingWindowRateLimiter:
    """Rate limiter supporting Redis sorted sets with safe in-memory fallback and cooldown recovery."""

    _LUA_SLIDING_WINDOW = """
    redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, tonumber(ARGV[1]))
    local count = redis.call('ZCARD', KEYS[1])
    if count >= tonumber(ARGV[4]) then
        return 0
    end
    redis.call('ZADD', KEYS[1], tonumber(ARGV[2]), ARGV[3])
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[5]))
    return 1
    """

    def __init__(self, redis_url: str | None = None, *, redis_cooldown_seconds: float = 30.0) -> None:
        self.redis_url = redis_url
        self._memory_windows: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._redis_mgr = AsyncRedisManager(redis_url, cooldown_seconds=redis_cooldown_seconds)

    async def _get_redis(self) -> Any:
        return await self._redis_mgr.get_client()

    async def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.time()
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                cutoff = now - window_seconds
                allowed = int(
                    await redis_client.eval(
                        self._LUA_SLIDING_WINDOW,
                        1,
                        key,
                        str(cutoff),
                        str(now),
                        f"{now}:{uuid.uuid4().hex[:8]}",
                        str(limit),
                        str(window_seconds),
                    )
                )
                if not allowed:
                    raise DrapeAIError(
                        code="RATE_LIMIT_EXCEEDED",
                        message=f"Rate limit exceeded ({limit} requests per {window_seconds}s).",
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    )
                return
            except DrapeAIError:
                raise
            except Exception:
                self._redis_mgr.mark_failure()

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
        self._redis_mgr.reset()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns sanitized X-Request-ID and binds it into structured logging context."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        from app.core.logging import request_id_ctx

        raw_id = (request.headers.get("X-Request-ID") or "").strip()
        req_id = raw_id if _VALID_REQUEST_ID_RE.fullmatch(raw_id) else f"req_{uuid.uuid4().hex[:16]}"
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Applies baseline defensive HTTP security headers and no-store cache control on sensitive routes."""

    def __init__(self, app: Any, *, environment: str, api_prefix: str = "/v1") -> None:
        super().__init__(app)
        self._is_prod = environment in {"staging", "production"}
        prefix = api_prefix.rstrip("/")
        self._no_store_prefixes = (f"{prefix}/auth/", f"{prefix}/users/me/export")
        self._docs_paths = {f"{prefix}/docs", f"{prefix}/redoc", f"{prefix}/docs/oauth2-redirect"}

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        if request.url.path not in self._docs_paths:
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if self._is_prod:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if any(request.url.path.startswith(p) for p in self._no_store_prefixes):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        return response
