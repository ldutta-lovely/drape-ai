"""Tests for eval.run_eval VLM baseline mode and side-by-side comparison using real GeminiLLMProvider."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.providers.llm.gemini import GeminiLLMProvider

ML_DIR = Path(__file__).resolve().parents[2] / "ml"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))


async def test_eval_run_eval_vlm_side_by_side_with_gemini_provider() -> None:
    from eval.run_eval import DEFAULT_GOLD_DIR, compare_stub_vs_vlm_async

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["key"] == "test-eval-gemini-key"
        body = json.loads(request.content.decode("utf-8"))
        sys_txt = body["system_instruction"]["parts"][0]["text"]
        if "fast visual garment analyst" in sys_txt:
            payload = {
                "garment_type": "kurta",
                "cultural_category": "south_asian",
                "colors": [{"name": "Indigo", "hex": "#243668", "role": "primary", "confidence": 0.9}],
                "pattern": "solid",
                "style": "artisanal",
                "formality": "smart_casual",
                "season": "summer",
                "rough_fabric": "khadi",
                "confidence": 0.9,
            }
        else:
            metric = {"score": 4.2, "label": "Good", "confidence": 0.8, "notes": "Estimated."}
            payload = {
                "garment_type": "kurta",
                "cultural_category": "south_asian",
                "colors": [{"name": "Indigo", "hex": "#243668", "role": "primary", "confidence": 0.9}],
                "pattern": "solid",
                "style": "artisanal",
                "formality": "smart_casual",
                "season": "summer",
                "primary_fabric": "khadi",
                "blend": [{"material": "khadi", "percentage": 100, "source": "visual_estimate"}],
                "texture_notes": "Handspun matte cotton.",
                "fabric_confidence": 0.85,
                "quality": {
                    "weave_density": metric,
                    "pilling": metric,
                    "stitching": metric,
                    "drape": metric,
                    "sheen": metric,
                    "wrinkle_tendency": metric,
                    "durability": metric,
                    "expected_wash_life": metric,
                    "overall_score": 4.2,
                    "confidence": 0.78,
                    "confidence_band": "medium",
                    "macro_used": False,
                    "is_estimated": True,
                    "caveats": ["Estimated visually."],
                },
                "care_notes": ["Cold wash."],
            }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    gemini = GeminiLLMProvider(
        Settings(llm_provider="gemini", gemini_api_key="test-eval-gemini-key"),
        transport=httpx.MockTransport(handler),
    )
    report = await compare_stub_vs_vlm_async(DEFAULT_GOLD_DIR, vlm_client=gemini)
    assert report["vlm_backend"] == "vlm:gemini"
    assert report["evaluated_samples"] == 5
    assert "stub" in report["side_by_side_summary"]
    assert "vlm" in report["side_by_side_summary"]
    assert len(report["per_item_comparison"]) == 5
    assert report["per_item_comparison"][0]["vlm"]["garment_pred"] == "kurta"


def test_vlm_baseline_fails_loudly_when_api_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    from eval.vlm_baseline import resolve_llm_provider

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(DrapeAIError) as exc:
        resolve_llm_provider("gemini")
    assert exc.value.code == "LLM_CONFIG_ERROR"
