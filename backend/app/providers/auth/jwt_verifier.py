"""JWT verification for Supabase Auth, Firebase Auth, and dev-only tokens."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import jwt
from fastapi import status
from jwt import PyJWKClient

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.providers.auth.base import AuthClaims, AuthVerifier

FIREBASE_JWKS_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
)


@lru_cache(maxsize=8)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def issue_dev_jwt(email: str, display_name: str, settings: Settings) -> str:
    if not settings.is_dev_auth_enabled:
        raise DrapeAIError(
            code="DEV_AUTH_DISABLED",
            message="Development token issuance is disabled outside development/test environments.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": f"dev:{email.lower()}",
        "email": email.lower(),
        "name": display_name,
        "provider": "dev",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=24)).timestamp()),
    }
    return jwt.encode(payload, settings.dev_jwt_secret, algorithm="HS256")


class UnifiedJWTVerifier(AuthVerifier):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def verify_token(self, token: str) -> AuthClaims:
        if not token:
            raise DrapeAIError("UNAUTHORIZED", "Missing bearer token.", status.HTTP_401_UNAUTHORIZED)

        provider = self.settings.auth_provider
        if provider == "dev":
            if not self.settings.is_dev_auth_enabled:
                raise DrapeAIError("UNAUTHORIZED", "Dev auth is disabled.", status.HTTP_401_UNAUTHORIZED)
            return self._verify_dev(token)
        if provider == "supabase":
            return self._verify_supabase(token)
        if provider == "firebase":
            return self._verify_firebase(token)
        raise DrapeAIError("AUTH_CONFIG_ERROR", f"Unsupported auth provider: {provider}", status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _verify_dev(self, token: str) -> AuthClaims:
        try:
            decoded = jwt.decode(token, self.settings.dev_jwt_secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise DrapeAIError("UNAUTHORIZED", f"Invalid dev token: {exc}", status.HTTP_401_UNAUTHORIZED) from exc
        sub = str(decoded.get("sub") or "")
        if not sub:
            raise DrapeAIError("UNAUTHORIZED", "Token missing subject claim.", status.HTTP_401_UNAUTHORIZED)
        return AuthClaims(
            external_auth_id=sub,
            auth_provider="dev",
            email=decoded.get("email"),
            display_name=decoded.get("name"),
        )

    def _verify_supabase(self, token: str) -> AuthClaims:
        try:
            options = {"verify_aud": False}
            kwargs: dict[str, Any] = {"options": options}
            if self.settings.supabase_issuer:
                kwargs["issuer"] = self.settings.supabase_issuer

            if self.settings.supabase_jwks_url:
                signing_key = _get_jwks_client(self.settings.supabase_jwks_url).get_signing_key_from_jwt(token)
                decoded = jwt.decode(token, signing_key.key, algorithms=["RS256", "ES256"], **kwargs)
            elif self.settings.supabase_jwt_secret:
                decoded = jwt.decode(token, self.settings.supabase_jwt_secret, algorithms=["HS256"], **kwargs)
            else:
                raise DrapeAIError("AUTH_CONFIG_ERROR", "Supabase JWT secret or JWKS URL not configured.", status.HTTP_500_INTERNAL_SERVER_ERROR)
        except DrapeAIError:
            raise
        except jwt.PyJWTError as exc:
            raise DrapeAIError("UNAUTHORIZED", f"Invalid Supabase token: {exc}", status.HTTP_401_UNAUTHORIZED) from exc

        sub = str(decoded.get("sub") or "")
        if not sub:
            raise DrapeAIError("UNAUTHORIZED", "Supabase token missing sub claim.", status.HTTP_401_UNAUTHORIZED)
        meta = decoded.get("user_metadata") or {}
        return AuthClaims(
            external_auth_id=f"supabase:{sub}",
            auth_provider="supabase",
            email=decoded.get("email"),
            display_name=meta.get("full_name") or meta.get("name"),
        )

    def _verify_firebase(self, token: str) -> AuthClaims:
        project_id = self.settings.firebase_project_id
        if not project_id:
            raise DrapeAIError("AUTH_CONFIG_ERROR", "FIREBASE_PROJECT_ID not configured.", status.HTTP_500_INTERNAL_SERVER_ERROR)
        try:
            signing_key = _get_jwks_client(FIREBASE_JWKS_URL).get_signing_key_from_jwt(token)
            decoded = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=project_id,
                issuer=f"https://securetoken.google.com/{project_id}",
            )
        except jwt.PyJWTError as exc:
            raise DrapeAIError("UNAUTHORIZED", f"Invalid Firebase token: {exc}", status.HTTP_401_UNAUTHORIZED) from exc

        sub = str(decoded.get("sub") or decoded.get("user_id") or "")
        if not sub:
            raise DrapeAIError("UNAUTHORIZED", "Firebase token missing sub claim.", status.HTTP_401_UNAUTHORIZED)
        return AuthClaims(
            external_auth_id=f"firebase:{sub}",
            auth_provider="firebase",
            email=decoded.get("email"),
            display_name=decoded.get("name"),
        )
