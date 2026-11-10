"""VLM baseline adapter connecting eval.run_eval to DrapeAI's real LLMProvider abstraction."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Protocol


class AsyncLLMProviderLike(Protocol):
    provider_name: str

    async def analyze_fast(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        context: dict[str, Any] | None = None,
    ) -> Any: ...

    async def analyze_deep(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        macro_image_bytes: bytes | None,
        label_image_bytes: bytes | None,
        fast_output: Any,
        ocr_data: dict[str, Any] | None,
        context: dict[str, Any] | None = None,
    ) -> Any: ...


def infer_mime_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".png":
        return "image/png"
    if ext == ".webp":
        return "image/webp"
    return "image/jpeg"


def resolve_llm_provider(provider_name: str | None = None) -> AsyncLLMProviderLike:
    """Instantiate GeminiLLMProvider, ClaudeLLMProvider, or MockLLMProvider from environment config."""
    backend_dir = Path(__file__).resolve().parents[2] / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.core.config import Settings
    from app.providers.llm.factory import get_llm_provider

    selected = (provider_name or os.environ.get("LLM_PROVIDER") or "gemini").strip().lower()
    settings = Settings(llm_provider=selected)  # type: ignore[arg-type]
    return get_llm_provider(settings)


async def score_with_vlm_provider(
    provider: AsyncLLMProviderLike,
    image_bytes: bytes,
    *,
    mime_type: str = "image/jpeg",
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run two-stage VLM fast + deep prediction on a single gold-set sample."""
    fast_out = await provider.analyze_fast(image_bytes, mime_type, context=context)
    deep_out = await provider.analyze_deep(
        primary_image_bytes=image_bytes,
        mime_type=mime_type,
        macro_image_bytes=None,
        label_image_bytes=None,
        fast_output=fast_out,
        ocr_data=None,
        context=context,
    )
    garment_type = str(getattr(deep_out, "garment_type", None) or fast_out.garment_type).strip().lower()
    primary_fabric = str(getattr(deep_out, "primary_fabric", None) or fast_out.rough_fabric).strip().lower()
    quality_obj = getattr(deep_out, "quality", None)
    overall_score = float(getattr(quality_obj, "overall_score", 3.5))
    return {
        "garment_type": garment_type,
        "garment_conf": float(fast_out.confidence),
        "primary_fabric": primary_fabric,
        "fabric_conf": float(deep_out.fabric_confidence),
        "quality_score": overall_score,
        "provider": str(getattr(deep_out, "provider", getattr(provider, "provider_name", "vlm"))),
    }
