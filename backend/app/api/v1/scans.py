"""Garment scan endpoints: upload + FAST pass (<3s), polling, SSE, WebSocket, and delete."""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import (
    authenticate_ws_user,
    enforce_read_rate_limit,
    enforce_scan_rate_limit,
    enforce_write_rate_limit,
    get_analytics,
    get_auth_state_store,
    get_current_user,
    get_storage,
)
from app.core.auth_state import AuthStateStore
from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.core.observability import AnalyticsClient
from app.db.models import Scan, User
from app.db.session import get_async_session_factory, get_db_session
from app.providers.storage.base import StorageBackend
from app.schemas.scan import ScanListResponse, ScanResponse
from app.services.privacy_service import require_essential_consent
from app.services.scan_service import (
    build_scan_response,
    create_scan_and_run_fast_pass,
    get_user_scan_or_404,
    run_deep_scan_job,
)

router = APIRouter(prefix="/scans", tags=["scans"])
ws_router = APIRouter(tags=["scans-ws"])


@router.post(
    "",
    response_model=ScanResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_scan_rate_limit)],
)
async def create_scan(
    background_tasks: BackgroundTasks,
    primary_image: UploadFile = File(...),
    macro_image: UploadFile | None = File(default=None),
    label_image: UploadFile | None = File(default=None),
    occasion: str | None = Form(default=None, max_length=64),
    season: str | None = Form(default=None, max_length=64),
    weather: str | None = Form(default=None, max_length=64),
    notes: str | None = Form(default=None, max_length=500),
    save_to_wardrobe: bool = Form(default=False),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
    analytics: AnalyticsClient = Depends(get_analytics),
) -> ScanResponse:
    consent = await require_essential_consent(session, user.id)

    primary_raw = await primary_image.read()
    macro_raw = await macro_image.read() if macro_image is not None else None
    label_raw = await label_image.read() if label_image is not None else None

    context = {
        k: v
        for k, v in {
            "occasion": occasion,
            "season": season,
            "weather": weather,
            "notes": notes,
        }.items()
        if v
    }

    scan, is_replay = await create_scan_and_run_fast_pass(
        session=session,
        user=user,
        settings=settings,
        storage=storage,
        primary_raw=primary_raw,
        macro_raw=macro_raw,
        label_raw=label_raw,
        context=context,
        idempotency_key=idempotency_key,
        save_to_wardrobe=save_to_wardrobe,
    )

    if not is_replay:
        if settings.task_execution_mode == "celery":
            from app.workers.tasks import deep_scan_task

            async_res = deep_scan_task.delay(scan.id)
            scan.celery_task_id = async_res.id
            await session.commit()
        else:
            background_tasks.add_task(run_deep_scan_job, scan.id, get_async_session_factory(), settings)

        analytics.capture(
            distinct_id=user.id,
            event="scan_created",
            properties={"has_macro": macro_raw is not None, "has_label": label_raw is not None},
            analytics_opt_in=consent.analytics_opt_in,
        )

    return build_scan_response(scan, storage, settings, idempotent_replay=is_replay)


@router.get("", response_model=ScanListResponse, dependencies=[Depends(enforce_read_rate_limit)])
async def list_scans(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
) -> ScanListResponse:
    total_stmt = select(func.count()).select_from(Scan).where(Scan.user_id == user.id)
    total = int((await session.execute(total_stmt)).scalar_one())

    stmt = (
        select(Scan)
        .options(selectinload(Scan.garment), selectinload(Scan.outfits))
        .where(Scan.user_id == user.id)
        .order_by(Scan.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return ScanListResponse(
        items=[build_scan_response(s, storage, settings) for s in rows],
        total=total,
    )


@router.get("/{scan_id}", response_model=ScanResponse, dependencies=[Depends(enforce_read_rate_limit)])
async def get_scan(
    scan_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
) -> ScanResponse:
    scan = await get_user_scan_or_404(session, scan_id, user.id)
    return build_scan_response(scan, storage, settings)


@router.get("/{scan_id}/events", dependencies=[Depends(enforce_read_rate_limit)])
async def stream_scan_events(
    scan_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> StreamingResponse:
    # Verify scan exists & belongs to user before opening SSE stream
    _ = await get_user_scan_or_404(session, scan_id, user.id)
    await auth_state.acquire_stream_slot(user.id)
    session_factory = get_async_session_factory()

    async def event_stream() -> AsyncIterator[str]:
        last_status: str | None = None
        try:
            for _tick in range(150):  # up to ~30s
                async with session_factory() as poll_session:
                    stmt = (
                        select(Scan)
                        .options(selectinload(Scan.garment), selectinload(Scan.outfits))
                        .where(Scan.id == scan_id, Scan.user_id == user.id)
                    )
                    scan = (await poll_session.execute(stmt)).scalar_one_or_none()

                if scan is None:
                    yield f"event: error\ndata: {json.dumps({'code': 'SCAN_NOT_FOUND'})}\n\n"
                    return

                if scan.status != last_status or scan.status in {"completed", "failed"}:
                    last_status = scan.status
                    payload = build_scan_response(scan, storage, settings).model_dump(mode="json")
                    yield f"event: scan_update\ndata: {json.dumps(payload)}\n\n"

                if scan.status in {"completed", "failed"}:
                    return

                await asyncio.sleep(0.2)
        finally:
            await auth_state.release_stream_slot(user.id)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@ws_router.websocket("/ws/scans/{scan_id}")
async def websocket_scan_updates(
    websocket: WebSocket,
    scan_id: str,
    settings: Settings = Depends(get_settings),
    storage: StorageBackend = Depends(get_storage),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> None:
    try:
        session_factory = get_async_session_factory()
        async with session_factory() as auth_session:
            user = await authenticate_ws_user(
                scan_id=scan_id,
                ticket=websocket.query_params.get("ticket"),
                authorization=websocket.headers.get("authorization"),
                session=auth_session,
                settings=settings,
                auth_state=auth_state,
            )
            _ = await get_user_scan_or_404(auth_session, scan_id, user.id)
    except DrapeAIError:
        await websocket.close(code=4401)
        return

    try:
        await auth_state.acquire_stream_slot(user.id)
    except DrapeAIError:
        await websocket.close(code=4429)
        return

    await websocket.accept()
    last_status: str | None = None
    try:
        for _tick in range(150):
            async with session_factory() as poll_session:
                stmt = (
                    select(Scan)
                    .options(selectinload(Scan.garment), selectinload(Scan.outfits))
                    .where(Scan.id == scan_id, Scan.user_id == user.id)
                )
                scan = (await poll_session.execute(stmt)).scalar_one_or_none()

            if scan is None:
                await websocket.send_json({"error": "SCAN_NOT_FOUND"})
                await websocket.close()
                return

            if scan.status != last_status or scan.status in {"completed", "failed"}:
                last_status = scan.status
                payload = build_scan_response(scan, storage, settings).model_dump(mode="json")
                await websocket.send_json(payload)

            if scan.status in {"completed", "failed"}:
                await websocket.close()
                return

            await asyncio.sleep(0.2)
    except WebSocketDisconnect:
        return
    finally:
        await auth_state.release_stream_slot(user.id)


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(enforce_write_rate_limit)])
async def delete_scan(
    scan_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
) -> None:
    scan = await get_user_scan_or_404(session, scan_id, user.id)
    storage.delete_prefix(f"users/{user.id}/scans/{scan.id}/")
    await session.delete(scan)
    await session.commit()
