"""Idempotent Celery background tasks with automatic retries and backoff."""

from __future__ import annotations

import asyncio

from app.core.config import get_settings
from app.db.session import configure_engines
from app.services.scan_service import run_deep_scan_job
from app.workers.celery_app import celery_app


@celery_app.task(
    name="drapeai.deep_scan",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=3,
    acks_late=True,
)
def deep_scan_task(self, scan_id: str) -> str:  # type: ignore[no-untyped-def]
    settings = get_settings()
    configure_engines(settings)
    asyncio.run(run_deep_scan_job(scan_id=scan_id, settings=settings))
    return scan_id
