"""Cryptographic signing and hashing helpers."""

from __future__ import annotations

import hashlib
import hmac
import time


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sign_object_url(object_key: str, expires_at: int, secret: str) -> str:
    message = f"{object_key}:{expires_at}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_object_signature(object_key: str, expires_at: int, signature: str, secret: str) -> bool:
    if expires_at < int(time.time()):
        return False
    expected = sign_object_url(object_key, expires_at, secret)
    return hmac.compare_digest(expected, signature)
