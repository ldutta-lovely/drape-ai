"""Local private filesystem storage with HMAC-signed expiring download URLs."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from fastapi import status

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.core.security import sign_object_url
from app.providers.storage.base import StorageBackend


class LocalSignedStorageBackend(StorageBackend):
    def __init__(self, settings: Settings) -> None:
        self.base_dir = Path(settings.local_storage_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.api_prefix = settings.api_v1_prefix
        self.secret = settings.local_signed_url_secret

    def _safe_path(self, object_key: str) -> Path:
        clean_key = object_key.lstrip("/").replace("\\", "/")
        if not clean_key or "\x00" in clean_key or ".." in Path(clean_key).parts:
            raise DrapeAIError("INVALID_OBJECT_KEY", "Invalid storage object key.", status.HTTP_400_BAD_REQUEST)
        target = (self.base_dir / clean_key).resolve()
        try:
            target.relative_to(self.base_dir)
        except ValueError as exc:
            raise DrapeAIError("INVALID_OBJECT_KEY", "Storage key escapes base directory.", status.HTTP_400_BAD_REQUEST) from exc
        return target

    def put_bytes(self, object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        path = self._safe_path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return object_key

    def get_bytes(self, object_key: str) -> bytes:
        path = self._safe_path(object_key)
        if not path.is_file():
            raise DrapeAIError("OBJECT_NOT_FOUND", "Stored media object not found.", status.HTTP_404_NOT_FOUND)
        return path.read_bytes()

    def get_signed_url(self, object_key: str, expires_in: int = 900) -> str:
        expires_at = int(time.time()) + expires_in
        sig = sign_object_url(object_key, expires_at, self.secret)
        return f"{self.api_prefix}/media/signed/{object_key}?expires={expires_at}&sig={sig}"

    def delete_object(self, object_key: str) -> bool:
        path = self._safe_path(object_key)
        if path.is_file():
            path.unlink()
            return True
        return False

    def delete_prefix(self, prefix: str) -> int:
        clean_prefix = prefix.strip("/").replace("\\", "/")
        if not clean_prefix:
            return 0
        target = self._safe_path(clean_prefix)
        if not target.exists():
            return 0
        if target.is_file():
            target.unlink()
            return 1
        files = [p for p in target.rglob("*") if p.is_file()]
        count = len(files)
        shutil.rmtree(target, ignore_errors=True)
        return count
