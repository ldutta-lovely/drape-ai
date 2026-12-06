"""Backend tests for visual care-symbol fusion and multi-garment scan context."""

from __future__ import annotations

import io
from pathlib import Path

from drape_ml.care_symbols import render_iso_care_symbol
from PIL import Image, ImageDraw

from app.core.config import Settings
from app.db.models import User
from app.db.session import get_async_session_factory
from app.providers.llm.mock import MockLLMProvider
from app.providers.storage.local import LocalSignedStorageBackend
from app.services.ml_pipeline import MLPipelineOrchestrator
from app.services.scan_service import create_scan_and_run_fast_pass
from tests.conftest import create_user_and_consent


def _icon_care_label_jpeg() -> bytes:
    canvas = Image.new("L", (260, 96), 250)
    canvas.paste(render_iso_care_symbol("do_not_bleach", size=60), (20, 18))
    canvas.paste(render_iso_care_symbol("do_not_iron", size=60), (105, 18))
    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def _multi_garment_jpeg() -> bytes:
    img = Image.new("RGB", (240, 360), (242, 240, 236))
    draw = ImageDraw.Draw(img)
    draw.rectangle([62, 30, 178, 185], fill=(32, 54, 108))
    draw.rectangle([66, 186, 174, 330], fill=(210, 178, 122))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


async def test_backend_multi_garment_scan_context_and_care_symbol_fusion(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    auth = await create_user_and_consent(client, email="multigarment@drapeai.app")
    from sqlalchemy import select

    cfg = Settings(
        local_storage_dir=str(tmp_path / "storage"),
        storage_backend="local",
        llm_provider="mock",
        ocr_backend="auto",
        embedder_backend="stub",
        segmenter_backend="salient",
        multi_garment_detection_enabled=True,
        care_symbol_detection_enabled=True,
        input_quality_gate_mode="warn",
    )
    storage = LocalSignedStorageBackend(cfg)

    async with get_async_session_factory()() as db_session:
        user = (await db_session.execute(select(User).where(User.id == auth["user_id"]))).scalar_one()
        scan, _ = await create_scan_and_run_fast_pass(
            session=db_session,
            user=user,
            settings=cfg,
            storage=storage,
            primary_raw=_multi_garment_jpeg(),
            macro_raw=None,
            label_raw=_icon_care_label_jpeg(),
            context={},
            idempotency_key=None,
        )
        assert scan.context["is_multi_garment"] is True
        assert len(scan.context["detected_garments"]) == 2
        slots = [r["slot"] for r in scan.context["detected_garments"]]
        assert slots == ["upper", "bottom"]

    # Also verify deep pass merges visual care-label symbols into care_guidance.special_warnings
    orch = MLPipelineOrchestrator(llm_provider=MockLLMProvider(), storage=storage, settings=cfg)
    primary = _multi_garment_jpeg()
    fast = await orch.run_fast_pass(primary, "image/jpeg")
    deep, _emb, label_data, _mask = await orch.run_deep_pass(
        user_id="u-sym",
        scan_id="s-sym",
        garment_id="g-sym",
        primary_bytes=primary,
        mime_type="image/jpeg",
        macro_bytes=None,
        label_bytes=_icon_care_label_jpeg(),
        fast_result=fast,
    )
    assert label_data is not None
    assert "do_not_bleach" in label_data["care_symbols_detected"]
    assert "do_not_iron" in label_data["care_symbols_detected"]
    assert any("do_not_bleach" in w for w in deep.care_guidance.special_warnings)
