"""Backend OCR backend selection and multi-fiber care-label fusion tests."""

from __future__ import annotations

from pathlib import Path

from drape_ml.ocr import PaddleCareLabelOCR
from drape_ml.stubs import StubCareLabelOCR

from app.core.config import Settings
from app.providers.llm.mock import MockLLMProvider
from app.providers.storage.local import LocalSignedStorageBackend
from app.services.ml_pipeline import MLPipelineOrchestrator, _build_ocr_backend
from tests.conftest import make_jpeg_with_gps_exif


def test_ocr_backend_selection() -> None:
    stub = _build_ocr_backend(Settings(ocr_backend="stub"))
    assert isinstance(stub, StubCareLabelOCR)

    paddle_strict = _build_ocr_backend(Settings(ocr_backend="paddle"))
    assert isinstance(paddle_strict, PaddleCareLabelOCR)
    assert paddle_strict.fallback_to_stub is False

    paddle_auto = _build_ocr_backend(Settings(ocr_backend="auto"))
    assert isinstance(paddle_auto, PaddleCareLabelOCR)
    assert paddle_auto.fallback_to_stub is True


async def test_deep_pass_fuses_multi_fiber_paddle_ocr_label(tmp_path: Path) -> None:
    class _FakePaddleEngine:
        def ocr(self, arr, cls=True):  # type: ignore[no-untyped-def]
            return [
                [
                    [[[0, 0], [80, 0], [80, 20], [0, 20]], ("60% cotton 40% polyester", 0.94)],
                    [[[0, 25], [80, 25], [80, 45], [0, 45]], ("Machine Wash Cold", 0.91)],
                    [[[0, 50], [80, 50], [80, 70], [0, 70]], ("Do Not Bleach", 0.90)],
                ]
            ]

    cfg = Settings(local_storage_dir=str(tmp_path / "storage"), ocr_backend="paddle", embedder_backend="stub")
    storage = LocalSignedStorageBackend(cfg)
    ocr = PaddleCareLabelOCR(fallback_to_stub=False, ocr_engine=_FakePaddleEngine())
    orchestrator = MLPipelineOrchestrator(llm_provider=MockLLMProvider(), storage=storage, settings=cfg, ocr=ocr)

    primary = make_jpeg_with_gps_exif(color=(35, 60, 110), size=(240, 320))
    label = make_jpeg_with_gps_exif(color=(245, 245, 245), size=(200, 100))

    fast = await orchestrator.run_fast_pass(primary, "image/jpeg", context={"notes": "shirt"})
    deep, _emb, label_data, _mask_key = await orchestrator.run_deep_pass(
        user_id="user-ocr-1",
        scan_id="scan-ocr-1",
        garment_id="garment-ocr-1",
        primary_bytes=primary,
        mime_type="image/jpeg",
        macro_bytes=None,
        label_bytes=label,
        fast_result=fast,
    )

    assert label_data is not None
    assert label_data["model_name"] == "paddleocr"
    assert label_data["fiber_composition"] == {"cotton": 60, "polyester": 40}
    assert deep.fabric.ocr_fused is True
    assert deep.fabric.primary_fabric == "cotton"
    assert [b.material for b in deep.fabric.blend] == ["cotton", "polyester"]
    assert [b.percentage for b in deep.fabric.blend] == [60, 40]
    assert any("machine_wash_cold" in w for w in deep.care_guidance.special_warnings)
