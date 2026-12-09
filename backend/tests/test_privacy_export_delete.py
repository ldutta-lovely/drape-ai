"""DPDP Act & GDPR consent, data export, and full account deletion tests."""

from __future__ import annotations

import asyncio

from httpx import AsyncClient

from tests.conftest import create_user_and_consent, make_jpeg_with_gps_exif


async def test_data_export_and_account_purge(client: AsyncClient) -> None:
    auth = await create_user_and_consent(client, email="privacy@drapeai.app")
    headers = {"Authorization": f"Bearer {auth['token']}"}

    create_resp = await client.post(
        "/v1/scans",
        headers=headers,
        files={
            "primary_image": ("kurta.jpg", make_jpeg_with_gps_exif(), "image/jpeg"),
            "macro_image": ("macro.jpg", make_jpeg_with_gps_exif(), "image/jpeg"),
        },
        data={"notes": "khadi kurta"},
    )
    assert create_resp.status_code == 201
    scan_id = create_resp.json()["scan_id"]
    signed_primary = create_resp.json()["image_urls"]["primary"]

    # Wait for DEEP pass completion
    for _ in range(30):
        poll = await client.get(f"/v1/scans/{scan_id}", headers=headers)
        if poll.json()["status"] == "completed":
            break
        await asyncio.sleep(0.1)

    export_resp = await client.get("/v1/users/me/export", headers=headers)
    assert export_resp.status_code == 200
    exported = export_resp.json()
    assert exported["user"]["email"] == "privacy@drapeai.app"
    assert len(exported["consents"]) == 1
    assert exported["consents"][0]["ml_training_opt_in"] is False
    assert len(exported["scans"]) == 1
    assert len(exported["garments"]) == 1
    assert len(exported["outfits"]) == 3

    # Delete account -> purges DB + storage objects
    del_resp = await client.delete("/v1/users/me", headers=headers)
    assert del_resp.status_code == 200
    del_body = del_resp.json()
    assert del_body["deleted"] is True
    assert del_body["purged_storage_objects"] >= 2

    # Previously signed image URL no longer exists in storage
    media_resp = await client.get(signed_primary)
    assert media_resp.status_code == 404

    # Old JWT belonging to the deleted account is immediately rejected
    stale_after = await client.get("/v1/users/me/export", headers=headers)
    assert stale_after.status_code == 401

    # Fresh re-authentication creates a clean blank account with zero prior data
    reauth_resp = await client.post("/v1/auth/dev-token", json={"email": "zoya@drapeai.app", "display_name": "Zoya"})
    assert reauth_resp.status_code == 200
    fresh_headers = {"Authorization": f"Bearer {reauth_resp.json()['access_token']}"}
    export_after = await client.get("/v1/users/me/export", headers=fresh_headers)
    assert export_after.status_code == 200
    assert export_after.json()["scans"] == []
    assert export_after.json()["garments"] == []
