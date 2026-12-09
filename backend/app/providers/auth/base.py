"""Auth provider interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthClaims:
    external_auth_id: str
    auth_provider: str
    email: str | None = None
    display_name: str | None = None
    issued_at: int | None = None
    expires_at: int | None = None
    jti: str | None = None


class AuthVerifier(ABC):
    @abstractmethod
    def verify_token(self, token: str) -> AuthClaims:
        """Validate bearer JWT and return normalized identity claims."""
