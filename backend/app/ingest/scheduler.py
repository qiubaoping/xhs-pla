"""Periodic refresh scheduling.

A plain asyncio loop keeps this dependency-free. The scheduler is opt-in: the
application never starts it on import, so tests and one-shot CLI runs stay
deterministic.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.orm import Session

from .pipeline import refresh_hotspots

log = logging.getLogger(__name__)

DEFAULT_INTERVAL_SECONDS = 1800


class RefreshScheduler:
    """Runs `refresh_hotspots` on a fixed interval until stopped."""

    def __init__(self, db_factory, *, interval_seconds: int = DEFAULT_INTERVAL_SECONDS, lang: str = "all"):
        self._db_factory = db_factory
        self._interval = interval_seconds
        self._lang = lang
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    async def _run_once(self) -> None:
        db: Session = self._db_factory()
        try:
            summary = refresh_hotspots(db, lang=self._lang)
            log.info("scheduled refresh: %s", summary)
        except Exception:
            log.exception("scheduled refresh failed")
        finally:
            db.close()

    async def _loop(self) -> None:
        while not self._stopping.is_set():
            await self._run_once()
            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=self._interval)
            except asyncio.TimeoutError:
                continue

    def start(self) -> None:
        if self._task is not None:
            return
        self._stopping.clear()
        self._task = asyncio.create_task(self._loop(), name="hotspot-refresh-scheduler")
        log.info("refresh scheduler started (every %ss)", self._interval)

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stopping.set()
        self._task.cancel()
        try:
            await self._task
        except (asyncio.CancelledError, Exception):
            pass
        self._task = None
        log.info("refresh scheduler stopped")
