"""LLMProvider abstraction tests for Mock, Gemini, and Claude implementations."""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.providers.llm.claude import ClaudeLLMProvider
from app.providers.llm.factory import get_llm_provider
from app.providers.llm.gemini import GeminiLLMProvider
from app.providers.llm.mock import MockLLMProvider
from tests.conftest import make_jpeg_with_gps_exif


async def test_mock_llm_provider_south_asian_textile_flow() -> None:
    img = make_jpeg_with_gps_exif(color=(150, 28, 34), size=(360, 240))
    provider = MockLLMProvider()
    fast = await provider.analyze_fast(img, "image/jpeg", context={"notes": "banarasi saree", "occasion": "festive"})
    assert fast.garment_type == "saree"
    assert fast.cultural_category == "south_asian"
    assert fast.rough_fabric == "banarasi"
    assert fast.provider == "mock"

    deep = await provider.analyze_deep(
        primary_image_bytes=img,
        mime_type="image/jpeg",
        macro_image_bytes=img,
        label_image_bytes=None,
        fast_output=fast,
        ocr_data=None,
        context={"notes": "banarasi saree"},
    )
    assert deep.primary_fabric == "banarasi"
    assert deep.quality.macro_used is True
    assert deep.quality.is_estimated is True


async def test_gemini_provider_with_mock_transport() -> None:
    fast_payload = {
        "garment_type": "kurta",
        "cultural_category": "south_asian",
        "colors": [{"name": "Indigo", "hex": "#2A3B6E", "role": "primary", "confidence": 0.91}],
        "pattern": "block_print",
        "style": "artisanal",
        "formality": "smart_casual",
        "season": "summer",
        "rough_fabric": "khadi",
        "confidence": 0.87,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["key"] == "env-only-test-gemini-key"
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(fast_payload)}]}}]},
        )

    cfg = Settings(llm_provider="gemini", gemini_api_key="env-only-test-gemini-key")
    provider = GeminiLLMProvider(cfg, transport=httpx.MockTransport(handler))
    res = await provider.analyze_fast(make_jpeg_with_gps_exif(), "image/jpeg")
    assert res.garment_type == "kurta"
    assert res.rough_fabric == "khadi"
    assert res.provider == "gemini"


async def test_claude_provider_with_mock_transport() -> None:
    fast_payload = {
        "garment_type": "saree",
        "cultural_category": "south_asian",
        "colors": [{"name": "Ivory", "hex": "#F4EFE6", "role": "primary", "confidence": 0.88}],
        "pattern": "jamdani_motif",
        "style": "heritage",
        "formality": "festive",
        "season": "summer",
        "rough_fabric": "jamdani",
        "confidence": 0.85,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "env-only-test-claude-key"
        return httpx.Response(200, json={"content": [{"type": "text", "text": json.dumps(fast_payload)}]})

    cfg = Settings(llm_provider="claude", anthropic_api_key="env-only-test-claude-key")
    provider = ClaudeLLMProvider(cfg, transport=httpx.MockTransport(handler))
    res = await provider.analyze_fast(make_jpeg_with_gps_exif(), "image/jpeg")
    assert res.garment_type == "saree"
    assert res.rough_fabric == "jamdani"
    assert res.provider == "claude"


def test_missing_api_keys_raise_config_error() -> None:
    with pytest.raises(DrapeAIError) as exc1:
        get_llm_provider(Settings(llm_provider="gemini", gemini_api_key=""))
    assert exc1.value.code == "LLM_CONFIG_ERROR"

    with pytest.raises(DrapeAIError) as exc2:
        get_llm_provider(Settings(llm_provider="claude", anthropic_api_key=""))
    assert exc2.value.code == "LLM_CONFIG_ERROR"


async def test_llm_errors_do_not_leak_upstream_body_and_sanitize_context() -> None:
    captured_payload: dict = {}

    def gemini_err(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="INTERNAL_PROJECT_SECRET_LEAK details")

    g_provider = GeminiLLMProvider(
        Settings(llm_provider="gemini", gemini_api_key="k"),
        transport=httpx.MockTransport(gemini_err),
    )
    with pytest.raises(DrapeAIError) as g_exc:
        await g_provider.analyze_fast(make_jpeg_with_gps_exif(), "image/jpeg")
    assert "INTERNAL_PROJECT_SECRET_LEAK" not in g_exc.value.message
    assert "500" in g_exc.value.message

    def claude_ok(request: httpx.Request) -> httpx.Response:
        captured_payload.update(json.loads(request.content.decode()))
        return httpx.Response(
            200,
            json={
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {
                                "garment_type": "kurta",
                                "cultural_category": "south_asian",
                                "colors": [{"name": "Indigo", "hex": "#20366E", "role": "primary", "confidence": 0.9}],
                                "pattern": "solid",
                                "style": "casual",
                                "formality": "smart_casual",
                                "season": "summer",
                                "rough_fabric": "cotton",
                                "confidence": 0.9,
                            }
                        ),
                    }
                ]
            },
        )

    c_provider = ClaudeLLMProvider(
        Settings(llm_provider="claude", anthropic_api_key="k"),
        transport=httpx.MockTransport(claude_ok),
    )
    await c_provider.analyze_fast(
        make_jpeg_with_gps_exif(),
        "image/jpeg",
        context={"notes": "A" * 900, "malicious_extra": "drop me"},
    )
    prompt_text = captured_payload["messages"][0]["content"][1]["text"]
    assert "Untrusted user-supplied garment context JSON" in prompt_text
    assert "malicious_extra" not in prompt_text
    assert "A" * 501 not in prompt_text
