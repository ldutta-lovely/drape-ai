"""Factory returning the configured LLMProvider implementation."""

from __future__ import annotations

from app.core.config import Settings
from app.providers.llm.base import LLMProvider
from app.providers.llm.claude import ClaudeLLMProvider
from app.providers.llm.gemini import GeminiLLMProvider
from app.providers.llm.mock import MockLLMProvider


def get_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "gemini":
        return GeminiLLMProvider(settings)
    if settings.llm_provider == "claude":
        return ClaudeLLMProvider(settings)
    return MockLLMProvider()
