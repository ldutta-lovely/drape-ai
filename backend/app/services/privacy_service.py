"""DPDP Act & GDPR consent, data export, and full account purge services."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DrapeAIError
from app.db.models import Garment, Outfit, OutfitFeedback, Profile, Scan, User, UserConsent
from app.providers.storage.base import StorageBackend
from app.schemas.consent import (
    ConsentRequest,
    DataExportResponse,
    DeleteAccountResponse,
)


async def get_latest_consent(session: AsyncSession, user_id: str) -> UserConsent | None:
    stmt = (
        select(UserConsent)
        .where(UserConsent.user_id == user_id, UserConsent.revoked_at.is_(None))
        .order_by(UserConsent.consented_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def record_consent(session: AsyncSession, user_id: str, payload: ConsentRequest) -> UserConsent:
    if not payload.essential_processing:
        raise DrapeAIError(
            code="CONSENT_REQUIRED",
            message="Essential processing consent is required to analyze garment images.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    # Mark any previous active consent superseded/revoked before writing new version
    prev_stmt = select(UserConsent).where(UserConsent.user_id == user_id, UserConsent.revoked_at.is_(None))
    for existing in (await session.execute(prev_stmt)).scalars():
        existing.revoked_at = datetime.now(timezone.utc)

    consent = UserConsent(
        user_id=user_id,
        policy_version=payload.policy_version,
        essential_processing=payload.essential_processing,
        ml_training_opt_in=payload.ml_training_opt_in,
        analytics_opt_in=payload.analytics_opt_in,
    )
    session.add(consent)
    await session.commit()
    await session.refresh(consent)
    return consent


async def require_essential_consent(session: AsyncSession, user_id: str) -> UserConsent:
    consent = await get_latest_consent(session, user_id)
    if consent is None or not consent.essential_processing:
        raise DrapeAIError(
            code="CONSENT_REQUIRED",
            message="Please accept essential garment processing consent before uploading a scan.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return consent


async def export_user_data(session: AsyncSession, user: User) -> DataExportResponse:
    profile = (await session.execute(select(Profile).where(Profile.user_id == user.id))).scalar_one_or_none()
    consents = (
        await session.execute(
            select(UserConsent).where(UserConsent.user_id == user.id).order_by(UserConsent.consented_at.desc())
        )
    ).scalars().all()
    scans = (
        await session.execute(select(Scan).where(Scan.user_id == user.id).order_by(Scan.created_at.desc()))
    ).scalars().all()
    garments = (
        await session.execute(select(Garment).where(Garment.user_id == user.id).order_by(Garment.created_at.desc()))
    ).scalars().all()
    outfits = (
        await session.execute(select(Outfit).where(Outfit.user_id == user.id).order_by(Outfit.created_at.desc()))
    ).scalars().all()
    feedback = (
        await session.execute(
            select(OutfitFeedback).where(OutfitFeedback.user_id == user.id).order_by(OutfitFeedback.created_at.desc())
        )
    ).scalars().all()

    return DataExportResponse(
        exported_at=datetime.now(timezone.utc),
        user={
            "id": user.id,
            "external_auth_id": user.external_auth_id,
            "auth_provider": user.auth_provider,
            "email": user.email,
            "created_at": user.created_at.isoformat(),
        },
        profile=(
            {
                "display_name": profile.display_name,
                "region": profile.region,
                "climate_zone": profile.climate_zone,
                "style_prefs": profile.style_prefs,
                "undertone": profile.undertone,
                "body_shape": profile.body_shape,
            }
            if profile
            else None
        ),
        consents=[
            {
                "id": c.id,
                "policy_version": c.policy_version,
                "essential_processing": c.essential_processing,
                "ml_training_opt_in": c.ml_training_opt_in,
                "analytics_opt_in": c.analytics_opt_in,
                "consented_at": c.consented_at.isoformat(),
                "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
            }
            for c in consents
        ],
        scans=[
            {
                "id": s.id,
                "status": s.status,
                "image_hash": s.image_hash,
                "context": s.context,
                "fast_result": s.fast_result,
                "deep_result": s.deep_result,
                "timings_ms": s.timings_ms,
                "created_at": s.created_at.isoformat(),
            }
            for s in scans
        ],
        garments=[
            {
                "id": g.id,
                "garment_type": g.garment_type,
                "cultural_category": g.cultural_category,
                "colors": g.colors,
                "pattern": g.pattern,
                "style": g.style,
                "formality": g.formality,
                "season": g.season,
                "fabric_pred": g.fabric_pred,
                "fabric_confidence": g.fabric_confidence,
                "quality_scores": g.quality_scores,
                "quality_confidence": g.quality_confidence,
                "care_guidance": g.care_guidance,
                "created_at": g.created_at.isoformat(),
            }
            for g in garments
        ],
        outfits=[
            {
                "id": o.id,
                "title": o.title,
                "score": o.score,
                "items": o.items,
                "explanation": o.explanation,
                "created_at": o.created_at.isoformat(),
            }
            for o in outfits
        ],
        feedback=[
            {
                "id": f.id,
                "outfit_id": f.outfit_id,
                "action": f.action,
                "notes": f.notes,
                "created_at": f.created_at.isoformat(),
            }
            for f in feedback
        ],
    )


async def delete_user_account(
    session: AsyncSession, user: User, storage: StorageBackend
) -> DeleteAccountResponse:
    user_id = user.id
    purged_objects = storage.delete_prefix(f"users/{user_id}/")
    await session.delete(user)
    await session.commit()
    return DeleteAccountResponse(
        deleted=True,
        user_id=user_id,
        purged_storage_objects=purged_objects,
        purged_at=datetime.now(timezone.utc),
    )
