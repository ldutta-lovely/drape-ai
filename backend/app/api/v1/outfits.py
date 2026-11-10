"""Outfit detail and feedback endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import enforce_read_rate_limit, get_current_user
from app.core.exceptions import DrapeAIError
from app.db.models import Outfit, OutfitFeedback, User
from app.db.session import get_db_session
from app.schemas.outfit import OutfitFeedbackRequest, OutfitFeedbackResponse, OutfitResponse
from app.services.outfit_engine import outfit_model_to_schema

router = APIRouter(prefix="/outfits", tags=["outfits"])


@router.get("/{outfit_id}", response_model=OutfitResponse, dependencies=[Depends(enforce_read_rate_limit)])
async def get_outfit(
    outfit_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> OutfitResponse:
    stmt = select(Outfit).where(Outfit.id == outfit_id, Outfit.user_id == user.id)
    outfit = (await session.execute(stmt)).scalar_one_or_none()
    if outfit is None:
        raise DrapeAIError("OUTFIT_NOT_FOUND", "Outfit not found.", status.HTTP_404_NOT_FOUND)
    return outfit_model_to_schema(outfit)


@router.post("/{outfit_id}/feedback", response_model=OutfitFeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_outfit_feedback(
    outfit_id: str,
    payload: OutfitFeedbackRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> OutfitFeedbackResponse:
    stmt = select(Outfit).where(Outfit.id == outfit_id, Outfit.user_id == user.id)
    outfit = (await session.execute(stmt)).scalar_one_or_none()
    if outfit is None:
        raise DrapeAIError("OUTFIT_NOT_FOUND", "Outfit not found.", status.HTTP_404_NOT_FOUND)

    fb = OutfitFeedback(
        user_id=user.id,
        outfit_id=outfit.id,
        action=payload.action,
        notes=payload.notes,
    )
    session.add(fb)
    await session.commit()
    await session.refresh(fb)
    return OutfitFeedbackResponse(
        id=fb.id,
        outfit_id=fb.outfit_id,
        action=fb.action,
        notes=fb.notes,
        created_at=fb.created_at,
    )
