"""Factory for configured StorageBackend."""

from __future__ import annotations

from app.core.config import Settings
from app.providers.storage.base import StorageBackend
from app.providers.storage.local import LocalSignedStorageBackend
from app.providers.storage.s3 import S3StorageBackend


def get_storage_backend(settings: Settings) -> StorageBackend:
    if settings.storage_backend == "s3":
        return S3StorageBackend(settings)
    return LocalSignedStorageBackend(settings)
