"""Signed private media download route for local development storage."""

from __future__ import annotations

from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_storage
from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.core.security import verify_object_signature
from app.providers.storage.base import StorageBackend

router = APIRouter(prefix="/media", tags=["media"])

ALLOWED_MEDIA_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@router.get("/signed/{object_key:path}")
async def get_signed_media(
    object_key: str,
    expires: int = Query(...),
    sig: str = Query(...),
    storage: StorageBackend = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> Response:
    normalized = object_key.replace("\\", "/")
    if not normalized or "\x00" in normalized or ".." in PurePosixPath(normalized).parts:
        raise DrapeAIError("INVALID_OBJECT_KEY", "Invalid storage object key.", status.HTTP_400_BAD_REQUEST)

    if not verify_object_signature(object_key, expires, sig, settings.local_signed_url_secret):
        raise DrapeAIError("INVALID_OR_EXPIRED_URL", "Signed media URL is invalid or expired.", status.HTTP_403_FORBIDDEN)

    ext = PurePosixPath(normalized).suffix.lower()
    media_type = ALLOWED_MEDIA_MIME_TYPES.get(ext)
    if media_type is None:
        raise DrapeAIError("UNSUPPORTED_MEDIA_TYPE", "Unsupported media type.", status.HTTP_403_FORBIDDEN)

    try:
        data = storage.get_bytes(object_key)
    except (FileNotFoundError, KeyError) as exc:
        raise DrapeAIError("OBJECT_NOT_FOUND", "Stored media object not found.", status.HTTP_404_NOT_FOUND) from exc

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=60",
            "Content-Disposition": "inline",
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )
