"""Two-stage scan orchestration (FAST <3s + idempotent background DEEP pass)."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from drape_ml.multi_garment import SalientMultiGarmentDetector
from drape_ml.quality_gate import assess_input_quality
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.db.models import Garment, Outfit, Scan, User
from app.db.session import get_async_session_factory
from app.providers.llm.factory import get_llm_provider
from app.providers.storage.base import StorageBackend
from app.providers.storage.factory import get_storage_backend
from app.schemas.garment import DeepGarmentResult, FastGarmentResult
from app.schemas.scan import ScanImageUrls, ScanResponse
from app.services.image_service import sanitize_and_strip_image
from app.services.ml_pipeline import MLPipelineOrchestrator
from app.services.outfit_engine import OutfitEngine, outfit_model_to_schema
from app.services.wardrobe_service import ensure_default_wardrobe, find_similar_wardrobe_garments, load_feedback_profile

logger = logging.getLogger(__name__)


def build_scan_response(
    scan: Scan,
    storage: StorageBackend,
    settings: Settings,
    idempotent_replay: bool = False,
) -> ScanResponse:
    ttl = settings.signed_url_ttl_seconds
    mask_key = scan.garment.segmentation_mask_url if scan.garment else None
    urls = ScanImageUrls(
        primary=storage.get_signed_url(scan.primary_image_key, expires_in=ttl),
        macro=storage.get_signed_url(scan.macro_image_key, expires_in=ttl) if scan.macro_image_key else None,
        label=storage.get_signed_url(scan.label_image_key, expires_in=ttl) if scan.label_image_key else None,
        segmentation_mask=storage.get_signed_url(mask_key, expires_in=ttl) if mask_key else None,
    )

    fast_schema = FastGarmentResult(**scan.fast_result) if scan.fast_result else None
    deep_schema: DeepGarmentResult | None = None
    if scan.deep_result:
        deep_payload = dict(scan.deep_result)
        if mask_key:
            deep_payload["segmentation_mask_url"] = urls.segmentation_mask
        deep_schema = DeepGarmentResult(**deep_payload)

    sorted_outfits = sorted(scan.outfits or [], key=lambda o: o.score, reverse=True)
    return ScanResponse(
        scan_id=scan.id,
        garment_id=scan.garment.id if scan.garment else None,
        status=scan.status,  # type: ignore[arg-type]
        idempotent_replay=idempotent_replay,
        exif_stripped=True,
        image_urls=urls,
        context=scan.context or {},
        timings_ms=scan.timings_ms or {},
        fast_result=fast_schema,
        deep_result=deep_schema,
        outfits=[outfit_model_to_schema(o) for o in sorted_outfits],
        error_message=scan.error_message,
        created_at=scan.created_at,
        updated_at=scan.updated_at,
    )


async def create_scan_and_run_fast_pass(
    *,
    session: AsyncSession,
    user: User,
    settings: Settings,
    storage: StorageBackend,
    primary_raw: bytes,
    macro_raw: bytes | None,
    label_raw: bytes | None,
    context: dict[str, Any],
    idempotency_key: str | None,
    save_to_wardrobe: bool = False,
) -> tuple[Scan, bool]:
    # 1. Check idempotency key replay
    if idempotency_key:
        existing_stmt = (
            select(Scan)
            .options(selectinload(Scan.garment), selectinload(Scan.outfits))
            .where(Scan.user_id == user.id, Scan.idempotency_key == idempotency_key)
        )
        existing = (await session.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            return existing, True

    t0 = time.perf_counter()

    # 2. Validate & strip EXIF/GPS from all images before touching storage
    t_img_start = time.perf_counter()
    primary = sanitize_and_strip_image(primary_raw, settings.max_upload_image_bytes, field_name="primary_image")
    macro = (
        sanitize_and_strip_image(macro_raw, settings.max_upload_image_bytes, field_name="macro_image")
        if macro_raw is not None
        else None
    )
    label = (
        sanitize_and_strip_image(label_raw, settings.max_upload_image_bytes, field_name="label_image")
        if label_raw is not None
        else None
    )
    img_ms = round((time.perf_counter() - t_img_start) * 1000, 1)

    if settings.input_quality_gate_mode != "off":
        iq_report = assess_input_quality(primary.data)
        if settings.input_quality_gate_mode == "reject" and not iq_report.passed:
            msg = " ".join(iq_report.recommendations) or "Uploaded photo failed quality check; please retake."
            raise DrapeAIError("IMAGE_QUALITY_REJECTED", msg, status.HTTP_422_UNPROCESSABLE_CONTENT)
        context = {**context, "input_quality": iq_report.model_dump()}

    if settings.multi_garment_detection_enabled:
        multi_res = SalientMultiGarmentDetector().detect(primary.data)
        context = {
            **context,
            "is_multi_garment": multi_res.is_multi_garment,
            "detected_garments": multi_res.to_metadata_list(),
        }

    scan_id = str(uuid.uuid4())
    prefix = f"users/{user.id}/scans/{scan_id}"

    # 3. Store stripped private images
    t_store_start = time.perf_counter()
    primary_key = f"{prefix}/primary.{primary.extension}"
    storage.put_bytes(primary_key, primary.data, content_type=primary.mime_type)

    macro_key: str | None = None
    if macro is not None:
        macro_key = f"{prefix}/macro.{macro.extension}"
        storage.put_bytes(macro_key, macro.data, content_type=macro.mime_type)

    label_key: str | None = None
    if label is not None:
        label_key = f"{prefix}/label.{label.extension}"
        storage.put_bytes(label_key, label.data, content_type=label.mime_type)
    store_ms = round((time.perf_counter() - t_store_start) * 1000, 1)

    # 4. Run FAST pass (<3s target)
    t_fast_start = time.perf_counter()
    llm_provider = get_llm_provider(settings)
    orchestrator = MLPipelineOrchestrator(llm_provider=llm_provider, storage=storage, settings=settings)
    fast_result = await orchestrator.run_fast_pass(primary.data, primary.mime_type, context=context)
    fast_ms = round((time.perf_counter() - t_fast_start) * 1000, 1)
    total_fast_ms = round((time.perf_counter() - t0) * 1000, 1)

    # 5. Persist Scan + preliminary Garment
    wardrobe = await ensure_default_wardrobe(session, user.id)
    scan = Scan(
        id=scan_id,
        user_id=user.id,
        idempotency_key=idempotency_key,
        image_hash=primary.sha256,
        status="fast_complete",
        primary_image_key=primary_key,
        macro_image_key=macro_key,
        label_image_key=label_key,
        context={**context, "primary_mime_type": primary.mime_type},
        fast_result=fast_result.model_dump(),
        timings_ms={
            "validation_and_strip": img_ms,
            "storage_upload": store_ms,
            "fast_pass": fast_ms,
            "total_fast_response": total_fast_ms,
        },
    )
    session.add(scan)

    garment = Garment(
        user_id=user.id,
        wardrobe_id=wardrobe.id if save_to_wardrobe else None,
        is_in_wardrobe=save_to_wardrobe,
        notes=str(context.get("notes")) if context.get("notes") else None,
        scan_id=scan_id,
        image_urls={"primary_key": primary_key, "macro_key": macro_key, "label_key": label_key},
        garment_type=fast_result.garment_type,
        cultural_category=fast_result.cultural_category,
        colors=[c.model_dump() for c in fast_result.colors],
        pattern=fast_result.pattern,
        style=fast_result.style,
        formality=fast_result.formality,
        season=fast_result.season,
        fabric_pred={"primary_fabric": fast_result.rough_fabric, "is_estimated": True},
        fabric_confidence=fast_result.confidence,
        quality_scores={"is_estimated": True},
        quality_confidence=0.0,
        care_guidance={},
    )
    session.add(garment)
    await session.commit()

    stmt = (
        select(Scan)
        .options(selectinload(Scan.garment), selectinload(Scan.outfits))
        .where(Scan.id == scan_id)
    )
    persisted = (await session.execute(stmt)).scalar_one()

    logger.info(
        "Scan FAST pass completed",
        extra={
            "extra_fields": {
                "scan_id": scan_id,
                "user_id": user.id,
                "fast_pass_ms": fast_ms,
                "total_fast_ms": total_fast_ms,
                "provider": fast_result.provider,
            }
        },
    )
    return persisted, False


async def run_deep_scan_job(
    scan_id: str,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    settings: Settings | None = None,
) -> None:
    """Idempotent DEEP pass runner used by both Celery worker and local_async fallback."""
    cfg = settings or get_settings()
    factory = session_factory or get_async_session_factory()
    storage = get_storage_backend(cfg)

    async with factory() as session:
        stmt = (
            select(Scan)
            .options(selectinload(Scan.garment), selectinload(Scan.outfits))
            .where(Scan.id == scan_id)
        )
        scan = (await session.execute(stmt)).scalar_one_or_none()
        if scan is None:
            logger.warning("DEEP scan skipped; scan not found: %s", scan_id)
            return
        if scan.status == "completed":
            logger.info("DEEP scan idempotent skip; already completed: %s", scan_id)
            return

        scan.status = "deep_running"
        await session.commit()

        t_deep_start = time.perf_counter()
        try:
            primary_bytes = storage.get_bytes(scan.primary_image_key)
            macro_bytes = storage.get_bytes(scan.macro_image_key) if scan.macro_image_key else None
            label_bytes = storage.get_bytes(scan.label_image_key) if scan.label_image_key else None
            mime_type = str((scan.context or {}).get("primary_mime_type") or "image/jpeg")

            fast_result = FastGarmentResult(**(scan.fast_result or {}))
            garment = scan.garment
            if garment is None:
                garment = Garment(
                    user_id=scan.user_id,
                    scan_id=scan.id,
                    garment_type=fast_result.garment_type,
                    cultural_category=fast_result.cultural_category,
                )
                session.add(garment)
                await session.flush()

            llm_provider = get_llm_provider(cfg)
            orchestrator = MLPipelineOrchestrator(llm_provider=llm_provider, storage=storage, settings=cfg)
            deep_result, embedding, label_data, mask_key = await orchestrator.run_deep_pass(
                user_id=scan.user_id,
                scan_id=scan.id,
                garment_id=garment.id,
                primary_bytes=primary_bytes,
                mime_type=mime_type,
                macro_bytes=macro_bytes,
                label_bytes=label_bytes,
                fast_result=fast_result,
                context=scan.context,
                signed_url_ttl=cfg.signed_url_ttl_seconds,
            )

            # Update Garment record
            garment.garment_type = deep_result.garment_type
            garment.cultural_category = deep_result.cultural_category
            garment.colors = [c.model_dump() for c in deep_result.colors]
            garment.pattern = deep_result.pattern
            garment.style = deep_result.style
            garment.formality = deep_result.formality
            garment.season = deep_result.season
            garment.fabric_pred = deep_result.fabric.model_dump()
            garment.fabric_confidence = deep_result.fabric.confidence
            garment.label_data = label_data
            garment.quality_scores = deep_result.quality.model_dump()
            garment.quality_confidence = deep_result.quality.confidence
            garment.care_guidance = deep_result.care_guidance.model_dump()
            garment.segmentation_mask_url = mask_key
            garment.embedding = embedding

            # Fetch owned wardrobe garments via vector similarity & user feedback preferences
            similar_pairs = await find_similar_wardrobe_garments(
                session=session, user_id=scan.user_id, anchor=garment, limit=25
            )
            wardrobe_garments = [g for g, _sim in similar_pairs]
            feedback_profile = await load_feedback_profile(session, scan.user_id)

            # Replace any stale partial outfits on retry to guarantee idempotency
            for existing_outfit in list(scan.outfits or []):
                await session.delete(existing_outfit)
            await session.flush()

            outfit_dicts = OutfitEngine(settings=cfg).generate_outfits(
                deep_result=deep_result,
                source_embedding=embedding,
                wardrobe_garments=wardrobe_garments,
                context=scan.context,
                feedback_profile=feedback_profile,
            )
            for od in outfit_dicts:
                session.add(
                    Outfit(
                        user_id=scan.user_id,
                        source_garment_id=garment.id,
                        scan_id=scan.id,
                        title=od["title"],
                        garment_ids=od["garment_ids"],
                        items=od["items"],
                        score=od["score"],
                        explanation=od["explanation"],
                        context=od["context"],
                    )
                )

            deep_ms = round((time.perf_counter() - t_deep_start) * 1000, 1)
            timings = dict(scan.timings_ms or {})
            timings["deep_pass"] = deep_ms
            scan.timings_ms = timings

            # Persist deep_result without ephemeral signed URL (signed URLs are generated per response)
            stored_deep = deep_result.model_dump()
            stored_deep["segmentation_mask_url"] = None
            scan.deep_result = stored_deep
            scan.status = "completed"
            scan.error_message = None
            await session.commit()

            logger.info(
                "Scan DEEP pass completed",
                extra={"extra_fields": {"scan_id": scan.id, "deep_pass_ms": deep_ms, "outfits": len(outfit_dicts)}},
            )
        except Exception as exc:
            await session.rollback()
            async with factory() as err_session:
                err_scan = (await err_session.execute(select(Scan).where(Scan.id == scan_id))).scalar_one_or_none()
                if err_scan:
                    err_scan.status = "failed"
                    err_scan.error_message = str(exc)
                    await err_session.commit()
            logger.exception("Scan DEEP pass failed for %s", scan_id)
            raise


async def get_user_scan_or_404(session: AsyncSession, scan_id: str, user_id: str) -> Scan:
    stmt = (
        select(Scan)
        .options(selectinload(Scan.garment), selectinload(Scan.outfits))
        .where(Scan.id == scan_id, Scan.user_id == user_id)
    )
    scan = (await session.execute(stmt)).scalar_one_or_none()
    if scan is None:
        raise DrapeAIError("SCAN_NOT_FOUND", "Scan not found.", status.HTTP_404_NOT_FOUND)
    return scan
