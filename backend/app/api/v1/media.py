"""Signed private media download route for local development storage."""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import get_storage
from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.core.security import verify_object_signature
from app.providers.storage.base import StorageBackend

router = APIRouter(prefix="/media", tags=["media"])


@router.get("/signed/{object_key:path}")
async def get_signed_media(
    object_key: str,
    expires: int = Query(...),
    sig: str = Query(...),
    storage: StorageBackend = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> Response:
    if not verify_object_signature(object_key, expires, sig, settings.local_signed_url_secret):
        raise DrapeAIError("INVALID_OR_EXPIRED_URL", "Signed media URL is invalid or expired.", status.HTTP_403_FORBIDDEN)

    data = storage.get_bytes(object_key)
    guessed, _ = mimetypes.guess_type(object_key)
    return Response(
        content=data,
        media_type=guessed or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=60"},
    )
