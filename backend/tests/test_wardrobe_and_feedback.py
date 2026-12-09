"""Phase 2 digital wardrobe, outfits-from-what-I-own, outfit builder, and feedback re-ranking tests."""

from __future__ import annotations

import asyncio

from httpx import AsyncClient

from tests.conftest import create_user_and_consent, make_jpeg_with_gps_exif


async def _scan_and_wait(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    color: tuple[int, int, int],
    size: tuple[int, int],
    notes: str,
    save_to_wardrobe: bool = False,
) -> dict:
    resp = await client.post(
        "/v1/scans",
        headers=headers,
        files={"primary_image": ("garment.jpg", make_jpeg_with_gps_exif(color=color, size=size), "image/jpeg")},
        data={"occasion": "smart_casual", "season": "summer", "notes": notes, "save_to_wardrobe": str(save_to_wardrobe).lower()},
    )
    assert resp.status_code == 201
    scan_id = resp.json()["scan_id"]
    for _ in range(40):
        poll = await client.get(f"/v1/scans/{scan_id}", headers=headers)
        if poll.json()["status"] == "completed":
            return poll.json()
        await asyncio.sleep(0.05)
    raise AssertionError("Scan did not complete in time")


async def test_wardrobe_crud_filters_and_isolation(client: AsyncClient) -> None:
    auth = await create_user_and_consent(client, email="wardrobe@drapeai.app")
    headers = {"Authorization": f"Bearer {auth['token']}"}

    # Scan without saving to wardrobe first
    scan1 = await _scan_and_wait(client, headers, color=(32, 54, 108), size=(240, 360), notes="indigo khadi kurta")
    garment1_id = scan1["garment_id"]
    assert garment1_id

    list_empty = await client.get("/v1/wardrobes/garments", headers=headers)
    assert list_empty.status_code == 200
    assert list_empty.json()["total"] == 0

    # Save scanned garment to wardrobe
    save_resp = await client.post(
        "/v1/wardrobes/garments",
        headers=headers,
        json={"garment_id": garment1_id, "notes": "Favorite handloom kurta"},
    )
    assert save_resp.status_code == 201
    assert save_resp.json()["is_in_wardrobe"] is True
    assert save_resp.json()["primary_fabric"] == "khadi"
    assert save_resp.json()["image_urls"]["primary"] is not None

    # Scan second garment directly with save_to_wardrobe=true
    scan2 = await _scan_and_wait(
        client,
        headers,
        color=(220, 215, 205),
        size=(260, 260),
        notes="ivory denim jeans",
        save_to_wardrobe=True,
    )
    garment2_id = scan2["garment_id"]
    assert garment2_id

    # Filter by cultural_category and query
    south_asian = await client.get("/v1/wardrobes/garments?cultural_category=south_asian", headers=headers)
    assert south_asian.json()["total"] == 1
    assert south_asian.json()["items"][0]["id"] == garment1_id

    search_q = await client.get("/v1/wardrobes/garments?q=khadi", headers=headers)
    assert search_q.json()["total"] == 1

    # Wardrobes summary reflects 2 garments
    w_resp = await client.get("/v1/wardrobes", headers=headers)
    assert w_resp.status_code == 200
    assert w_resp.json()[0]["garment_count"] == 2

    # Remove garment 2 and verify count drops
    del_resp = await client.delete(f"/v1/wardrobes/garments/{garment2_id}", headers=headers)
    assert del_resp.status_code == 204
    after_del = await client.get("/v1/wardrobes/garments", headers=headers)
    assert after_del.json()["total"] == 1

    # User tag correction flips prediction to verified and updates taxonomy fields
    patch_resp = await client.patch(
        f"/v1/wardrobes/garments/{garment1_id}",
        headers=headers,
        json={
            "primary_fabric": "Chanderi Silk",
            "garment_type": "kurta",
            "season": "festive",
            "notes": "Confirmed weave from handloom label",
        },
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["primary_fabric"] == "chanderi_silk"
    assert patched["season"] == "festive"
    assert patched["is_estimated"] is False
    assert patched["fabric_confidence"] == 1.0
    assert patched["notes"] == "Confirmed weave from handloom label"

    # Cross-user isolation (save & patch)
    other = await create_user_and_consent(client, email="other2@drapeai.app")
    other_headers = {"Authorization": f"Bearer {other['token']}"}
    forbidden = await client.post(
        "/v1/wardrobes/garments",
        headers=other_headers,
        json={"garment_id": garment1_id},
    )
    assert forbidden.status_code == 404
    forbidden_patch = await client.patch(
        f"/v1/wardrobes/garments/{garment1_id}",
        headers=other_headers,
        json={"primary_fabric": "cotton"},
    )
    assert forbidden_patch.status_code == 404


async def test_outfits_from_wardrobe_builder_and_feedback_reranking(client: AsyncClient) -> None:
    auth = await create_user_and_consent(client, email="rerank@drapeai.app")
    headers = {"Authorization": f"Bearer {auth['token']}"}

    # Add 1 upper (kurta) and 2 bottoms (jeans + trousers) to owned wardrobe
    kurta = await _scan_and_wait(
        client, headers, color=(34, 58, 112), size=(240, 360), notes="indigo khadi kurta", save_to_wardrobe=True
    )
    jeans = await _scan_and_wait(
        client, headers, color=(40, 65, 118), size=(240, 320), notes="classic blue jeans", save_to_wardrobe=True
    )
    # Use a distinct green/olive tone for linen chinos/trousers
    chinos = await _scan_and_wait(
        client, headers, color=(120, 140, 95), size=(240, 240), notes="olive linen trousers", save_to_wardrobe=True
    )
    # Ensure chinos has garment_type="trousers" or compatible outerwear; shirt/trousers both pair with kurta/jeans!
    assert kurta["garment_id"] and jeans["garment_id"] and chinos["garment_id"]

    # Generate outfits from owned wardrobe anchored on kurta
    gen1 = await client.post(
        "/v1/outfits/from-wardrobe",
        headers=headers,
        json={"anchor_garment_id": kurta["garment_id"], "occasion": "smart_casual", "season": "summer", "limit": 5},
    )
    assert gen1.status_code == 200
    body1 = gen1.json()
    assert body1["total"] >= 2
    assert body1["feedback_applied"] is False
    for outfit in body1["items"]:
        assert all(item["source"] == "wardrobe" and item["garment_id"] for item in outfit["items"])

    top_outfit = body1["items"][0]
    second_outfit = body1["items"][1]

    # Dislike the top-ranked outfit and wear + save + like the second-ranked outfit
    fb_dislike = await client.post(
        f"/v1/outfits/{top_outfit['id']}/feedback",
        headers=headers,
        json={"action": "dislike", "notes": "Too repetitive"},
    )
    assert fb_dislike.status_code == 201

    for act in ("wear", "save", "like"):
        fb_pos = await client.post(
            f"/v1/outfits/{second_outfit['id']}/feedback",
            headers=headers,
            json={"action": act},
        )
        assert fb_pos.status_code == 201

    # Re-generate outfits from wardrobe -> feedback loop flips ranking order
    gen2 = await client.post(
        "/v1/outfits/from-wardrobe",
        headers=headers,
        json={"anchor_garment_id": kurta["garment_id"], "occasion": "smart_casual", "season": "summer", "limit": 5},
    )
    assert gen2.status_code == 200
    body2 = gen2.json()
    assert body2["feedback_applied"] is True
    new_top = body2["items"][0]
    new_second = body2["items"][1]
    assert set(new_top["items"][0]["garment_id"] for _ in [0]) == {second_outfit["items"][0]["garment_id"]}
    assert new_top["score"] > new_second["score"]
    assert "feedback_adjustment" in new_top["context"]

    # Custom Outfit Builder endpoint
    build_resp = await client.post(
        "/v1/outfits/build",
        headers=headers,
        json={
            "garment_ids": [kurta["garment_id"], jeans["garment_id"]],
            "title": "Weekend Indigo Pairing",
            "occasion": "casual",
            "season": "summer",
        },
    )
    assert build_resp.status_code == 201
    built = build_resp.json()
    assert built["title"] == "Weekend Indigo Pairing"
    assert built["explanation"]["color"]
    assert built["explanation"]["silhouette_proportion"]
