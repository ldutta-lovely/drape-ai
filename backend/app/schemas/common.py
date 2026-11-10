"""Shared Pydantic v2 API schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConfidenceScore(BaseModel):
    confidence: float = Field(ge=0.0, le=1.0)
    band: str = Field(description="high | medium | low")
    is_estimated: bool = True


def confidence_band(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.6:
        return "medium"
    return "low"


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str
    storage: str
    llm_provider: str
    task_execution_mode: str
