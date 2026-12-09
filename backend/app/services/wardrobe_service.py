"""Digital wardrobe management, pgvector similarity search, and feedback-aware outfit generation."""

from __future__ import annotations

from typing import Any

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.db.models import Garment, Outfit, OutfitFeedback, Wardrobe
from app.providers.storage.base import StorageBackend
from app.schemas.garment import ColorItem
from app.schemas.outfit import OutfitListResponse
from app.schemas.wardrobe import WardrobeGarmentResponse, WardrobeGarmentUpdateRequest, WardrobeResponse
from app.services.outfit_engine import (
    FeedbackPreferenceProfile,
    OutfitEngine,
    build_feedback_profile,
    cosine_similarity,
    outfit_model_to_schema,
)


async def ensure_default_wardrobe(session: AsyncSession, user_id: str) -> Wardrobe:
    stmt = select(Wardrobe).where(Wardrobe.user_id == user_id, Wardrobe.is_default.is_(True)).limit(1)
    wardrobe = (await session.execute(stmt)).scalar_one_or_none()
    if wardrobe is None:
        wardrobe = Wardrobe(user_id=user_id, name="My Wardrobe", is_default=True)
        session.add(wardrobe)
        await session.flush()
    return wardrobe


def garment_to_wardrobe_schema(
    garment: Garment,
    storage: StorageBackend,
    settings: Settings,
) -> WardrobeGarmentResponse:
    ttl = settings.signed_url_ttl_seconds
    raw_urls = garment.image_urls or {}
    signed_urls: dict[str, str | None] = {
        "primary": storage.get_signed_url(raw_urls["primary_key"], expires_in=ttl)
        if raw_urls.get("primary_key")
        else None,
        "macro": storage.get_signed_url(raw_urls["macro_key"], expires_in=ttl)
        if raw_urls.get("macro_key")
        else None,
        "label": storage.get_signed_url(raw_urls["label_key"], expires_in=ttl)
        if raw_urls.get("label_key")
        else None,
        "segmentation_mask": storage.get_signed_url(garment.segmentation_mask_url, expires_in=ttl)
        if garment.segmentation_mask_url
        else None,
    }
    fab = garment.fabric_pred or {}
    qual = garment.quality_scores or {}
    colors = [ColorItem(**c) for c in (garment.colors or [])]
    return WardrobeGarmentResponse(
        id=garment.id,
        wardrobe_id=garment.wardrobe_id,
        scan_id=garment.scan_id,
        is_in_wardrobe=garment.is_in_wardrobe,
        garment_type=garment.garment_type,
        cultural_category=garment.cultural_category,
        colors=colors,
        pattern=garment.pattern,
        style=garment.style,
        formality=garment.formality,
        season=garment.season,
        primary_fabric=str(fab.get("primary_fabric") or "cotton"),
        fabric_confidence=float(garment.fabric_confidence or 0.0),
        quality_overall_score=float(qual.get("overall_score") or 0.0),
        quality_confidence=float(garment.quality_confidence or 0.0),
        care_guidance=garment.care_guidance or {},
        image_urls=signed_urls,
        notes=garment.notes,
        is_estimated=not bool(fab.get("user_corrected")),
        created_at=garment.created_at,
    )


async def list_user_wardrobes(session: AsyncSession, user_id: str) -> list[WardrobeResponse]:
    _ = await ensure_default_wardrobe(session, user_id)
    await session.commit()

    stmt = select(Wardrobe).where(Wardrobe.user_id == user_id).order_by(Wardrobe.created_at.asc())
    wardrobes = list((await session.execute(stmt)).scalars().all())

    counts_stmt = (
        select(Garment.wardrobe_id, func.count())
        .where(Garment.user_id == user_id, Garment.is_in_wardrobe.is_(True))
        .group_by(Garment.wardrobe_id)
    )
    count_map = {wid: int(cnt) for wid, cnt in (await session.execute(counts_stmt)).all()}

    return [
        WardrobeResponse(
            id=w.id,
            name=w.name,
            is_default=w.is_default,
            garment_count=count_map.get(w.id, 0),
            created_at=w.created_at,
        )
        for w in wardrobes
    ]


async def list_wardrobe_garments(
    *,
    session: AsyncSession,
    user_id: str,
    storage: StorageBackend,
    settings: Settings,
    garment_type: str | None = None,
    cultural_category: str | None = None,
    season: str | None = None,
    formality: str | None = None,
    fabric: str | None = None,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[WardrobeGarmentResponse], int]:
    stmt = (
        select(Garment)
        .where(Garment.user_id == user_id, Garment.is_in_wardrobe.is_(True))
        .order_by(Garment.created_at.desc())
    )
    if garment_type:
        stmt = stmt.where(Garment.garment_type == garment_type)
    if cultural_category:
        stmt = stmt.where(Garment.cultural_category == cultural_category)
    if season:
        stmt = stmt.where(Garment.season == season)
    if formality:
        stmt = stmt.where(Garment.formality == formality)

    all_rows = list((await session.execute(stmt)).scalars().all())

    # Apply JSON/text filtering cleanly across dialects
    filtered: list[Garment] = []
    q_lower = query.lower().strip() if query else ""
    fab_lower = fabric.lower().strip() if fabric else ""
    for g in all_rows:
        g_fab = str((g.fabric_pred or {}).get("primary_fabric") or "").lower()
        if fab_lower and g_fab != fab_lower:
            continue
        if q_lower:
            haystack = " ".join(
                [
                    g.garment_type,
                    g.pattern,
                    g.style,
                    g_fab,
                    g.notes or "",
                    " ".join(str(c.get("name", "")) for c in (g.colors or [])),
                ]
            ).lower()
            if q_lower not in haystack:
                continue
        filtered.append(g)

    total = len(filtered)
    sliced = filtered[offset : offset + limit]
    return [garment_to_wardrobe_schema(g, storage, settings) for g in sliced], total


async def save_garment_to_wardrobe(
    *,
    session: AsyncSession,
    user_id: str,
    garment_id: str,
    storage: StorageBackend,
    settings: Settings,
    wardrobe_id: str | None = None,
    notes: str | None = None,
) -> WardrobeGarmentResponse:
    stmt = select(Garment).where(Garment.id == garment_id, Garment.user_id == user_id)
    garment = (await session.execute(stmt)).scalar_one_or_none()
    if garment is None:
        raise DrapeAIError("GARMENT_NOT_FOUND", "Garment not found.", status.HTTP_404_NOT_FOUND)

    if wardrobe_id:
        w_stmt = select(Wardrobe).where(Wardrobe.id == wardrobe_id, Wardrobe.user_id == user_id)
        wardrobe = (await session.execute(w_stmt)).scalar_one_or_none()
        if wardrobe is None:
            raise DrapeAIError("WARDROBE_NOT_FOUND", "Wardrobe not found.", status.HTTP_404_NOT_FOUND)
    else:
        wardrobe = await ensure_default_wardrobe(session, user_id)

    garment.wardrobe_id = wardrobe.id
    garment.is_in_wardrobe = True
    if notes is not None:
        garment.notes = notes
    await session.commit()
    await session.refresh(garment)
    return garment_to_wardrobe_schema(garment, storage, settings)


async def remove_garment_from_wardrobe(session: AsyncSession, user_id: str, garment_id: str) -> None:
    stmt = select(Garment).where(Garment.id == garment_id, Garment.user_id == user_id, Garment.is_in_wardrobe.is_(True))
    garment = (await session.execute(stmt)).scalar_one_or_none()
    if garment is None:
        raise DrapeAIError("GARMENT_NOT_FOUND", "Garment not found in wardrobe.", status.HTTP_404_NOT_FOUND)
    garment.is_in_wardrobe = False
    await session.commit()


def _normalize_taxonomy_tag(value: str) -> str:
    return value.strip().lower().replace(" ", "_")


async def update_wardrobe_garment(
    *,
    session: AsyncSession,
    user_id: str,
    garment_id: str,
    payload: WardrobeGarmentUpdateRequest,
    storage: StorageBackend,
    settings: Settings,
) -> WardrobeGarmentResponse:
    """Apply user-verified corrections to garment/fabric tags for improved styling & future training."""
    stmt = select(Garment).where(Garment.id == garment_id, Garment.user_id == user_id)
    garment = (await session.execute(stmt)).scalar_one_or_none()
    if garment is None:
        raise DrapeAIError("GARMENT_NOT_FOUND", "Garment not found.", status.HTTP_404_NOT_FOUND)

    corrected = False
    for attr in ("garment_type", "cultural_category", "pattern", "style", "formality", "season"):
        val = getattr(payload, attr)
        if val is not None:
            setattr(garment, attr, _normalize_taxonomy_tag(val))
            corrected = True

    if payload.primary_fabric is not None:
        garment.fabric_pred = {
            **(garment.fabric_pred or {}),
            "primary_fabric": _normalize_taxonomy_tag(payload.primary_fabric),
            "user_corrected": True,
        }
        garment.fabric_confidence = 1.0
        corrected = True
    elif corrected:
        garment.fabric_pred = {**(garment.fabric_pred or {}), "user_corrected": True}

    if payload.notes is not None:
        garment.notes = payload.notes.strip() or None

    await session.commit()
    await session.refresh(garment)
    return garment_to_wardrobe_schema(garment, storage, settings)


async def load_feedback_profile(session: AsyncSession, user_id: str) -> FeedbackPreferenceProfile:
    stmt = (
        select(OutfitFeedback, Outfit)
        .join(Outfit, OutfitFeedback.outfit_id == Outfit.id)
        .where(OutfitFeedback.user_id == user_id)
        .order_by(OutfitFeedback.created_at.desc())
        .limit(200)
    )
    rows = list((await session.execute(stmt)).all())
    return build_feedback_profile([(fb, out) for fb, out in rows])


async def find_similar_wardrobe_garments(
    *,
    session: AsyncSession,
    user_id: str,
    anchor: Garment,
    limit: int = 25,
) -> list[tuple[Garment, float]]:
    """Use pgvector cosine_distance on PostgreSQL, with Python cosine fallback on SQLite."""
    dialect_name = ""
    try:
        bind = session.get_bind()
        dialect_name = bind.dialect.name
    except Exception:
        dialect_name = ""

    if dialect_name == "postgresql" and anchor.embedding:
        distance_expr = Garment.embedding.cosine_distance(anchor.embedding)  # type: ignore[attr-defined]
        stmt = (
            select(Garment, (1.0 - distance_expr).label("similarity"))
            .where(
                Garment.user_id == user_id,
                Garment.is_in_wardrobe.is_(True),
                Garment.id != anchor.id,
                Garment.embedding.is_not(None),
            )
            .order_by(distance_expr.asc())
            .limit(limit)
        )
        pg_rows = (await session.execute(stmt)).all()
        return [(g, max(0.0, min(1.0, float(sim)))) for g, sim in pg_rows]

    stmt = select(Garment).where(
        Garment.user_id == user_id,
        Garment.is_in_wardrobe.is_(True),
        Garment.id != anchor.id,
    )
    others = list((await session.execute(stmt)).scalars().all())
    scored: list[tuple[Garment, float]] = []
    for g in others:
        sim = cosine_similarity(anchor.embedding or [], g.embedding or []) if (anchor.embedding and g.embedding) else 0.75
        scored.append((g, sim))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:limit]


async def generate_outfits_from_wardrobe(
    *,
    session: AsyncSession,
    user_id: str,
    anchor_garment_id: str | None = None,
    context: dict[str, Any] | None = None,
    limit: int = 5,
) -> OutfitListResponse:
    owned_stmt = (
        select(Garment)
        .where(Garment.user_id == user_id, Garment.is_in_wardrobe.is_(True))
        .order_by(Garment.created_at.desc())
    )
    owned = list((await session.execute(owned_stmt)).scalars().all())
    if len(owned) < 2:
        raise DrapeAIError(
            "INSUFFICIENT_WARDROBE_GARMENTS",
            "Save at least 2 garments to your wardrobe to generate outfits from what you own.",
            status.HTTP_400_BAD_REQUEST,
        )

    if anchor_garment_id:
        anchor = next((g for g in owned if g.id == anchor_garment_id), None)
        if anchor is None:
            raise DrapeAIError("GARMENT_NOT_FOUND", "Anchor garment not found in your wardrobe.", status.HTTP_404_NOT_FOUND)
        anchors = [anchor]
    else:
        anchors = owned[:3]

    feedback_profile = await load_feedback_profile(session, user_id)
    engine = OutfitEngine()
    all_candidates: list[tuple[Garment, dict[str, Any]]] = []
    seen_pairs: set[tuple[str, ...]] = set()

    for anchor in anchors:
        similar = await find_similar_wardrobe_garments(session=session, user_id=user_id, anchor=anchor, limit=25)
        generated = engine.generate_wardrobe_outfits(
            anchor_garment=anchor,
            candidate_garments=similar,
            context=context,
            feedback_profile=feedback_profile,
            limit=limit,
        )
        for cand in generated:
            pair_key = tuple(sorted(cand["garment_ids"]))
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            all_candidates.append((anchor, cand))

    all_candidates.sort(key=lambda pair: pair[1]["score"], reverse=True)
    top_candidates = all_candidates[:limit]

    persisted: list[Outfit] = []
    for anchor, cand in top_candidates:
        outfit = Outfit(
            user_id=user_id,
            source_garment_id=anchor.id,
            scan_id=None,
            title=cand["title"],
            garment_ids=cand["garment_ids"],
            items=cand["items"],
            score=cand["score"],
            explanation=cand["explanation"],
            context=cand["context"],
        )
        session.add(outfit)
        persisted.append(outfit)

    await session.commit()
    for o in persisted:
        await session.refresh(o)

    return OutfitListResponse(
        items=[outfit_model_to_schema(o) for o in persisted],
        total=len(persisted),
        feedback_applied=feedback_profile.total_events > 0,
    )


async def build_custom_wardrobe_outfit(
    *,
    session: AsyncSession,
    user_id: str,
    garment_ids: list[str],
    title: str | None = None,
    context: dict[str, Any] | None = None,
) -> Outfit:
    unique_ids = list(dict.fromkeys(garment_ids))
    if len(unique_ids) < 2:
        raise DrapeAIError("INVALID_OUTFIT_SELECTION", "Select at least 2 distinct garments.", status.HTTP_400_BAD_REQUEST)

    stmt = select(Garment).where(
        Garment.user_id == user_id,
        Garment.is_in_wardrobe.is_(True),
        Garment.id.in_(unique_ids),
    )
    found = {g.id: g for g in (await session.execute(stmt)).scalars().all()}
    if len(found) != len(unique_ids):
        raise DrapeAIError(
            "GARMENT_NOT_FOUND",
            "One or more selected garments were not found in your wardrobe.",
            status.HTTP_404_NOT_FOUND,
        )

    ordered_garments = [found[gid] for gid in unique_ids]
    feedback_profile = await load_feedback_profile(session, user_id)
    built = OutfitEngine().build_custom_outfit(
        garments=ordered_garments,
        title=title,
        context=context,
        feedback_profile=feedback_profile,
    )
    outfit = Outfit(
        user_id=user_id,
        source_garment_id=ordered_garments[0].id,
        scan_id=None,
        title=built["title"],
        garment_ids=built["garment_ids"],
        items=built["items"],
        score=built["score"],
        explanation=built["explanation"],
        context=built["context"],
    )
    session.add(outfit)
    await session.commit()
    await session.refresh(outfit)
    return outfit
