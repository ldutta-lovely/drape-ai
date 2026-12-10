"""Distributed (Redis-backed with in-memory fallback & cooldown recovery) auth state store."""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import time
from typing import Any

from fastapi import status

from app.core.exceptions import DrapeAIError
from app.core.redis_client import AsyncRedisManager


def hash_token(token: str) -> str:
    """Return a stable SHA-256 hex digest for a bearer token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthStateStore:
    """Manage token revocations, deleted-account windows, and single-use WebSocket tickets."""

    def __init__(
        self,
        redis_url: str,
        *,
        redis_cooldown_seconds: float = 30.0,
        fail_closed: bool = False,
    ) -> None:
        self._redis_url = redis_url
        self._fail_closed = fail_closed
        self._redis_mgr = AsyncRedisManager(redis_url, cooldown_seconds=redis_cooldown_seconds)
        self._lock = asyncio.Lock()
        self._revoked_tokens: dict[str, float] = {}
        self._revoked_users: dict[str, tuple[int, float]] = {}
        self._ws_tickets: dict[str, tuple[str, str, float]] = {}
        self._stream_counts: dict[str, int] = {}

    async def _get_redis(self) -> Any | None:
        client = await self._redis_mgr.get_client()
        if client is None and self._fail_closed:
            raise DrapeAIError(
                "AUTH_BACKEND_UNAVAILABLE",
                "Distributed auth state store is unavailable.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return client

    def _handle_redis_failure(self) -> None:
        self._redis_mgr.mark_failure()
        if self._fail_closed:
            raise DrapeAIError(
                "AUTH_BACKEND_UNAVAILABLE",
                "Distributed auth state store operation failed.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )

    def _prune_memory(self, now: float) -> None:
        self._revoked_tokens = {k: exp for k, exp in self._revoked_tokens.items() if exp > now}
        self._revoked_users = {k: (ts, exp) for k, (ts, exp) in self._revoked_users.items() if exp > now}
        self._ws_tickets = {k: val for k, val in self._ws_tickets.items() if val[2] > now}

    async def revoke_token(self, token: str, ttl_seconds: int = 86400) -> None:
        """Record a token digest on the revocation list until its natural expiry."""
        ttl = max(1, int(ttl_seconds))
        key = f"auth:revoked_tok:{hash_token(token)}"
        redis = await self._get_redis()
        if redis is not None:
            try:
                await redis.set(key, "1", ex=ttl)
                return
            except Exception:
                self._handle_redis_failure()

        now = time.time()
        async with self._lock:
            self._prune_memory(now)
            self._revoked_tokens[key] = now + ttl

    async def is_token_revoked(self, token: str) -> bool:
        """Return True if the exact bearer token has been revoked."""
        key = f"auth:revoked_tok:{hash_token(token)}"
        redis = await self._get_redis()
        if redis is not None:
            try:
                return bool(await redis.exists(key))
            except Exception:
                self._handle_redis_failure()

        now = time.time()
        async with self._lock:
            self._prune_memory(now)
            exp = self._revoked_tokens.get(key)
            return exp is not None and exp > now

    async def revoke_user(
        self,
        external_auth_id: str,
        revoked_at: int | None = None,
        ttl_seconds: int = 86400 * 30,
    ) -> None:
        """Invalidate all tokens for an account issued strictly before `revoked_at` (or lacking `iat`)."""
        cutoff = int(time.time()) if revoked_at is None else int(revoked_at)
        ttl = max(1, int(ttl_seconds))
        key = f"auth:revoked_user:{external_auth_id}"
        redis = await self._get_redis()
        if redis is not None:
            try:
                await redis.set(key, str(cutoff), ex=ttl)
                return
            except Exception:
                self._handle_redis_failure()

        now = time.time()
        async with self._lock:
            self._prune_memory(now)
            prev = self._revoked_users.get(key)
            effective_cutoff = max(cutoff, prev[0]) if prev else cutoff
            self._revoked_users[key] = (effective_cutoff, now + ttl)

    async def is_user_revoked(self, external_auth_id: str, issued_at: int | None) -> bool:
        """Return True if the subject has an active deletion/revocation cutoff newer than `issued_at`."""
        key = f"auth:revoked_user:{external_auth_id}"
        cutoff: int | None = None
        redis = await self._get_redis()
        if redis is not None:
            try:
                raw = await redis.get(key)
                if raw is not None:
                    cutoff = int(raw)
            except Exception:
                cutoff = None
                self._handle_redis_failure()

        if cutoff is None:
            now = time.time()
            async with self._lock:
                self._prune_memory(now)
                entry = self._revoked_users.get(key)
                if entry is not None:
                    cutoff = entry[0]

        if cutoff is None:
            return False
        return issued_at is None or issued_at < cutoff

    async def issue_ws_ticket(self, user_id: str, scan_id: str, ttl_seconds: int = 30) -> str:
        """Issue a short-lived, single-use WebSocket ticket bound to a user and scan ID."""
        ttl = max(5, int(ttl_seconds))
        ticket = secrets.token_urlsafe(32)
        key = f"auth:ws_ticket:{hash_token(ticket)}"
        payload = json.dumps({"user_id": user_id, "scan_id": scan_id})
        redis = await self._get_redis()
        if redis is not None:
            try:
                await redis.set(key, payload, ex=ttl)
                return ticket
            except Exception:
                self._handle_redis_failure()

        now = time.time()
        async with self._lock:
            self._prune_memory(now)
            self._ws_tickets[key] = (user_id, scan_id, now + ttl)
        return ticket

    async def consume_ws_ticket(self, ticket: str, expected_scan_id: str) -> str | None:
        """Atomically consume a WebSocket ticket and return its bound user_id if valid."""
        if not ticket:
            return None
        key = f"auth:ws_ticket:{hash_token(ticket)}"
        redis = await self._get_redis()
        if redis is not None:
            try:
                raw = await redis.getdel(key)
                if not raw:
                    return None
                data = json.loads(raw)
                if data.get("scan_id") != expected_scan_id:
                    return None
                return str(data["user_id"])
            except Exception:
                self._handle_redis_failure()

        now = time.time()
        async with self._lock:
            self._prune_memory(now)
            entry = self._ws_tickets.pop(key, None)
            if entry is None:
                return None
            user_id, scan_id, exp = entry
            if exp <= now or scan_id != expected_scan_id:
                return None
            return user_id

    async def acquire_stream_slot(self, user_id: str, max_concurrent: int = 6) -> None:
        """Enforce a per-user cap on concurrent SSE/WebSocket scan streams."""
        key = f"auth:streams:{user_id}"
        redis = await self._redis_mgr.get_client()
        if redis is not None:
            try:
                count = int(await redis.incr(key))
                await redis.expire(key, 60)
                if count > max_concurrent:
                    await redis.decr(key)
                    raise DrapeAIError(
                        "TOO_MANY_STREAMS",
                        "Too many concurrent scan streams open; close unused connections first.",
                        status.HTTP_429_TOO_MANY_REQUESTS,
                    )
                return
            except DrapeAIError:
                raise
            except Exception:
                self._redis_mgr.mark_failure()

        async with self._lock:
            current = self._stream_counts.get(user_id, 0)
            if current >= max_concurrent:
                raise DrapeAIError(
                    "TOO_MANY_STREAMS",
                    "Too many concurrent scan streams open; close unused connections first.",
                    status.HTTP_429_TOO_MANY_REQUESTS,
                )
            self._stream_counts[user_id] = current + 1

    async def release_stream_slot(self, user_id: str) -> None:
        """Release a previously acquired SSE/WebSocket scan stream slot."""
        key = f"auth:streams:{user_id}"
        redis = await self._redis_mgr.get_client()
        if redis is not None:
            try:
                remaining = int(await redis.decr(key))
                if remaining <= 0:
                    await redis.delete(key)
                return
            except Exception:
                self._redis_mgr.mark_failure()

        async with self._lock:
            current = self._stream_counts.get(user_id, 0)
            if current <= 1:
                self._stream_counts.pop(user_id, None)
            else:
                self._stream_counts[user_id] = current - 1

    def reset(self) -> None:
        """Clear in-memory auth state and Redis cooldown (used in isolated tests)."""
        self._revoked_tokens.clear()
        self._revoked_users.clear()
        self._ws_tickets.clear()
        self._stream_counts.clear()
        self._redis_mgr.reset()
