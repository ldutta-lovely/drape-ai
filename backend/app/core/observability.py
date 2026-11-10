"""Sentry and consent-gated PostHog observability hooks."""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)


def init_sentry(settings: Settings) -> bool:
    if not settings.sentry_dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            traces_sample_rate=settings.sentry_traces_sample_rate,
            integrations=[FastApiIntegration()],
            send_default_pii=False,
        )
        logger.info("Sentry initialized")
        return True
    except Exception as exc:
        logger.warning("Failed to initialize Sentry: %s", exc)
        return False


class AnalyticsClient:
    """PostHog analytics wrapper that only emits events when opted in."""

    def __init__(self, settings: Settings) -> None:
        self._enabled = bool(settings.posthog_api_key)
        self._client: Any = None
        if self._enabled:
            try:
                from posthog import Posthog

                self._client = Posthog(project_api_key=settings.posthog_api_key, host=settings.posthog_host)
            except Exception as exc:
                logger.warning("PostHog disabled after init error: %s", exc)
                self._enabled = False

    def capture(
        self,
        distinct_id: str,
        event: str,
        properties: dict[str, Any] | None = None,
        analytics_opt_in: bool = False,
    ) -> None:
        if not analytics_opt_in or not self._enabled or self._client is None:
            return
        try:
            self._client.capture(distinct_id=distinct_id, event=event, properties=properties or {})
        except Exception as exc:
            logger.debug("PostHog capture ignored: %s", exc)
