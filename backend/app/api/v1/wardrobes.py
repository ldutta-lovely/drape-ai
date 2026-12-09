"""Digital wardrobe endpoints (list wardrobes, filter garments, save/remove garments)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    enforce_read_rate_limit,
    enforce_write_rate_limit,
    get_current_user,
    get_storage,
)
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_db_session
from app.providers.storage.base import StorageBackend
from app.schemas.wardrobe import (
    SaveToWardrobeRequest,
    WardrobeGarmentListResponse,
    WardrobeGarmentResponse,
    WardrobeGarmentUpdateRequest,
    WardrobeResponse,
)
from app.services.wardrobe_service import (
    list_user_wardrobes,
    list_wardrobe_garments,
    remove_garment_from_wardrobe,
    save_garment_to_wardrobe,
    update_wardrobe_garment,
)

router = APIRouter(prefix="/wardrobes", tags=["wardrobes"])


@router.get("", response_model=list[WardrobeResponse], dependencies=[Depends(enforce_read_rate_limit)])
async def get_wardrobes(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[WardrobeResponse]:
    return await list_user_wardrobes(session, user.id)


@router.get("/garments", response_model=WardrobeGarmentListResponse, dependencies=[Depends(enforce_read_rate_limit)])
async def get_wardrobe_garments(
    garment_type: str | None = Query(default=None),
    cultural_category: str | None = Query(default=None),
    season: str | None = Query(default=None),
    formality: str | None = Query(default=None),
    fabric: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
) -> WardrobeGarmentListResponse:
    items, total = await list_wardrobe_garments(
        session=session,
        user_id=user.id,
        storage=storage,
        settings=settings,
        garment_type=garment_type,
        cultural_category=cultural_category,
        season=season,
        formality=formality,
        fabric=fabric,
        query=q,
        limit=limit,
        offset=offset,
    )
    return WardrobeGarmentListResponse(items=items, total=total)


@router.post(
    "/garments",
    response_model=WardrobeGarmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def add_garment_to_wardrobe(
    payload: SaveToWardrobeRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
) -> WardrobeGarmentResponse:
    return await save_garment_to_wardrobe(
        session=session,
        user_id=user.id,
        garment_id=payload.garment_id,
        storage=storage,
        settings=settings,
        wardrobe_id=payload.wardrobe_id,
        notes=payload.notes,
    )


@router.patch(
    "/garments/{garment_id}",
    response_model=WardrobeGarmentResponse,
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def patch_wardrobe_garment(
    garment_id: str,
    payload: WardrobeGarmentUpdateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
) -> WardrobeGarmentResponse:
    return await update_wardrobe_garment(
        session=session,
        user_id=user.id,
        garment_id=garment_id,
        payload=payload,
        storage=storage,
        settings=settings,
    )


@router.delete(
    "/garments/{garment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(enforce_write_rate_limit)],
)
async def delete_garment_from_wardrobe(
    garment_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await remove_garment_from_wardrobe(session, user.id, garment_id)
