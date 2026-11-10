"""Private-by-default object storage interface."""

from __future__ import annotations

from abc import ABC, abstractmethod


class StorageBackend(ABC):
    @abstractmethod
    def put_bytes(self, object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Store private object bytes and return the object key."""

    @abstractmethod
    def get_bytes(self, object_key: str) -> bytes:
        """Read private object bytes by object key."""

    @abstractmethod
    def get_signed_url(self, object_key: str, expires_in: int = 900) -> str:
        """Generate a short-lived signed URL for private object download."""

    @abstractmethod
    def delete_object(self, object_key: str) -> bool:
        """Delete a single object; return True if deleted."""

    @abstractmethod
    def delete_prefix(self, prefix: str) -> int:
        """Delete all objects matching prefix; return count deleted."""
