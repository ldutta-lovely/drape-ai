"""Anthropic Claude VLM implementation of LLMProvider via Messages API (key from env only)."""

from __future__ import annotations

import base64
import logging
from typing import Any

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.providers.llm.base import (
    DEEP_SYSTEM_PROMPT,
    FAST_SYSTEM_PROMPT,
    LLMDeepOutput,
    LLMFastOutput,
    LLMProvider,
    build_vlm_context_payload,
    parse_json_payload,
)

logger = logging.getLogger(__name__)


class ClaudeLLMProvider(LLMProvider):
    provider_name = "claude"

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        if not settings.anthropic_api_key:
            raise DrapeAIError(
                code="LLM_CONFIG_ERROR",
                message="ANTHROPIC_API_KEY must be set in environment when LLM_PROVIDER=claude.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        self.api_key = settings.anthropic_api_key
        self.fast_model = settings.claude_fast_model
        self.deep_model = settings.claude_deep_model
        self.timeout = settings.llm_timeout_seconds
        self.transport = transport

    async def _call_claude(self, model: str, content: list[dict[str, Any]], system_prompt: str) -> dict[str, Any]:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": 1600,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": content}],
        }
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            logger.warning("Claude API upstream failure status=%s body=%s", resp.status_code, resp.text[:300])
            raise DrapeAIError(
                code="LLM_PROVIDER_ERROR",
                message=f"Claude API request failed with upstream status {resp.status_code}.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        data = resp.json()
        text = data["content"][0]["text"]
        return parse_json_payload(text)

    @staticmethod
    def _image_block(image_bytes: bytes, mime_type: str) -> dict[str, Any]:
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": mime_type,
                "data": base64.b64encode(image_bytes).decode("ascii"),
            },
        }

    async def analyze_fast(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        context: dict[str, Any] | None = None,
    ) -> LLMFastOutput:
        content = [
            self._image_block(primary_image_bytes, mime_type),
            {"type": "text", "text": build_vlm_context_payload(context=context)},
        ]
        parsed = await self._call_claude(self.fast_model, content, FAST_SYSTEM_PROMPT)
        parsed["provider"] = self.provider_name
        return LLMFastOutput(**parsed)

    async def analyze_deep(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        macro_image_bytes: bytes | None,
        label_image_bytes: bytes | None,
        fast_output: LLMFastOutput,
        ocr_data: dict[str, Any] | None,
        context: dict[str, Any] | None = None,
    ) -> LLMDeepOutput:
        content: list[dict[str, Any]] = [
            {"type": "text", "text": "Primary garment image:"},
            self._image_block(primary_image_bytes, mime_type),
        ]
        if macro_image_bytes:
            content.extend([{"type": "text", "text": "Macro texture close-up:"}, self._image_block(macro_image_bytes, "image/jpeg")])
        if label_image_bytes:
            content.extend([{"type": "text", "text": "Care label photo:"}, self._image_block(label_image_bytes, "image/jpeg")])

        content.append(
            {
                "type": "text",
                "text": build_vlm_context_payload(
                    context=context,
                    fast_output=fast_output,
                    ocr_data=ocr_data,
                    macro_provided=macro_image_bytes is not None,
                ),
            }
        )
        parsed = await self._call_claude(self.deep_model, content, DEEP_SYSTEM_PROMPT)
        parsed["provider"] = self.provider_name
        return LLMDeepOutput(**parsed)
