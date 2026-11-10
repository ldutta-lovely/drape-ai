"""End-to-end two-stage scan flow tests (FAST pass + DEEP SSE/polling + isolation)."""

from __future__ import annotations

import asyncio
import json

from httpx import AsyncClient

from tests.conftest import create_user_and_consent, make_jpeg_with_gps_exif


async def test_scan_blocked_without_essential_consent(client: AsyncClient) -> None:
    tok_resp = await client.post("/v1/auth/dev-token", json={"email": "noconsent@drapeai.app", "display_name": "No"})
    headers = {"Authorization": f"Bearer {tok_resp.json()['access_token']}"}
    resp = await client.post(
        "/v1/scans",
        headers=headers,
        files={"primary_image": ("kurta.jpg", make_jpeg_with_gps_exif(), "image/jpeg")},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "CONSENT_REQUIRED"


async def test_two_stage_scan_fast_and_deep_sse_e2e(client: AsyncClient) -> None:
    auth = await create_user_and_consent(client, email="kavya@drapeai.app")
    headers = {"Authorization": f"Bearer {auth['token']}"}

    primary_img = make_jpeg_with_gps_exif(color=(165, 32, 42), size=(360, 240))
    macro_img = make_jpeg_with_gps_exif(color=(172, 40, 48), size=(200, 200))
    label_img = make_jpeg_with_gps_exif(color=(242, 240, 236), size=(180, 120))

    create_resp = await client.post(
        "/v1/scans",
        headers={**headers, "Idempotency-Key": "scan-idem-001"},
        files={
            "primary_image": ("saree.jpg", primary_img, "image/jpeg"),
            "macro_image": ("macro.jpg", macro_img, "image/jpeg"),
            "label_image": ("label.jpg", label_img, "image/jpeg"),
        },
        data={"occasion": "festive", "season": "summer", "weather": "warm 31C", "notes": "banarasi saree"},
    )
    assert create_resp.status_code == 201
    fast_body = create_resp.json()
    scan_id = fast_body["scan_id"]
    assert fast_body["status"] in {"fast_complete", "deep_running", "completed"}
    assert fast_body["exif_stripped"] is True
    assert fast_body["idempotent_replay"] is False
    assert fast_body["timings_ms"]["total_fast_response"] < 3000
    assert fast_body["fast_result"]["garment_type"] == "saree"
    assert fast_body["fast_result"]["cultural_category"] == "south_asian"
    assert fast_body["fast_result"]["is_estimated"] is True

    # Idempotency replay returns the exact same scan_id
    replay_resp = await client.post(
        "/v1/scans",
        headers={**headers, "Idempotency-Key": "scan-idem-001"},
        files={"primary_image": ("saree.jpg", primary_img, "image/jpeg")},
    )
    assert replay_resp.status_code == 201
    assert replay_resp.json()["scan_id"] == scan_id
    assert replay_resp.json()["idempotent_replay"] is True

    # Stream SSE until DEEP pass completes
    completed_payload = None
    async with client.stream("GET", f"/v1/scans/{scan_id}/events", headers=headers) as sse_resp:
        assert sse_resp.status_code == 200
        async for line in sse_resp.aiter_lines():
            if line.startswith("data: "):
                event_data = json.loads(line[len("data: ") :])
                if event_data["status"] == "completed":
                    completed_payload = event_data
                    break

    if completed_payload is None:
        # Fallback poll if completed right before stream opened
        for _ in range(20):
            poll = await client.get(f"/v1/scans/{scan_id}", headers=headers)
            if poll.json()["status"] == "completed":
                completed_payload = poll.json()
                break
            await asyncio.sleep(0.1)

    assert completed_payload is not None
    assert completed_payload["status"] == "completed"
    deep = completed_payload["deep_result"]
    assert deep["fabric"]["ocr_fused"] is True
    assert deep["fabric"]["is_estimated"] is True
    assert deep["quality"]["macro_used"] is True
    assert deep["quality"]["weave_density"]["score"] > 0
    assert deep["quality"]["expected_wash_life"]["score"] > 0
    assert deep["care_guidance"]["washing"]
    assert deep["segmentation_mask_url"] is not None

    outfits = completed_payload["outfits"]
    assert len(outfits) == 3
    first_outfit = outfits[0]
    assert first_outfit["explanation"]["color"]
    assert first_outfit["explanation"]["texture_contrast"]
    assert first_outfit["explanation"]["silhouette_proportion"]

    # Feedback persists cleanly
    fb_resp = await client.post(
        f"/v1/outfits/{first_outfit['id']}/feedback",
        headers=headers,
        json={"action": "save", "notes": "Great for Diwali"},
    )
    assert fb_resp.status_code == 201
    assert fb_resp.json()["action"] == "save"

    # Cross-user privacy check: User B cannot read User A's scan
    other_auth = await create_user_and_consent(client, email="other@drapeai.app")
    other_headers = {"Authorization": f"Bearer {other_auth['token']}"}
    forbidden_read = await client.get(f"/v1/scans/{scan_id}", headers=other_headers)
    assert forbidden_read.status_code == 404
