"""Image validation, EXIF/GPS stripping, and private signed URL security tests."""

from __future__ import annotations

import io

import pytest
from httpx import AsyncClient
from PIL import Image

from app.core.exceptions import DrapeAIError
from app.services.image_service import sanitize_and_strip_image
from tests.conftest import create_user_and_consent, make_jpeg_with_gps_exif


def test_exif_and_gps_are_completely_stripped() -> None:
    raw_with_gps = make_jpeg_with_gps_exif()
    with Image.open(io.BytesIO(raw_with_gps)) as orig:
        orig_exif = orig.getexif()
        assert 0x010F in orig_exif  # Camera Make present before stripping
        assert 0x8825 in orig_exif  # GPS IFD present before stripping

    sanitized = sanitize_and_strip_image(raw_with_gps, max_bytes=5_000_000)
    assert sanitized.mime_type == "image/jpeg"
    with Image.open(io.BytesIO(sanitized.data)) as clean:
        clean_exif = clean.getexif()
        assert len(clean_exif) == 0
        assert "exif" not in clean.info


def test_rejects_spoofed_non_image_payload() -> None:
    with pytest.raises(DrapeAIError) as exc:
        sanitize_and_strip_image(b"<script>alert(1)</script>", max_bytes=1_000_000)
    assert exc.value.code == "INVALID_IMAGE"


def test_rejects_oversized_image() -> None:
    raw = make_jpeg_with_gps_exif()
    with pytest.raises(DrapeAIError) as exc:
        sanitize_and_strip_image(raw, max_bytes=100)
    assert exc.value.status_code == 413


async def test_signed_media_url_rejects_tampered_signature(client: AsyncClient) -> None:
    auth = await create_user_and_consent(client)
    headers = {"Authorization": f"Bearer {auth['token']}"}
    raw = make_jpeg_with_gps_exif()

    resp = await client.post(
        "/v1/scans",
        headers=headers,
        files={"primary_image": ("garment.jpg", raw, "image/jpeg")},
    )
    assert resp.status_code == 201
    signed_url = resp.json()["image_urls"]["primary"]

    # Valid signed URL works
    ok_resp = await client.get(signed_url)
    assert ok_resp.status_code == 200

    # Stored object downloaded via signed URL has zero EXIF/GPS
    with Image.open(io.BytesIO(ok_resp.content)) as downloaded:
        assert len(downloaded.getexif()) == 0

    # Tampering signature is rejected with 403
    tampered_url = signed_url[:-4] + "0000"
    bad_resp = await client.get(tampered_url)
    assert bad_resp.status_code == 403
