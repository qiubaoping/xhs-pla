"""The refresh pipeline: fetch, dedupe, score, persist.

One pass over the registry, one transaction at the end. A source that fails is
recorded and skipped; a source that succeeds but returns nothing new is not an
error.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Hotspot
from .dedupe import dedupe_items
from .fetcher import FetchError, fetch_source
from .normalize import canonical_url, to_hotspot
from .ranker import relevance_score, score_item
from .sources import resolved_url, select_sources

log = logging.getLogger(__name__)


def refresh_hotspots(
    db: Session,
    *,
    keys: list[str] | None = None,
    lang: str = "all",
    now: datetime | None = None,
) -> dict[str, object]:
    """Refresh hotspots from the registry.

    Returns a summary shaped like `schemas.RefreshResult`: fetched / created /
    updated counts plus the sources that failed.
    """
    started = time.monotonic()
    now = now or datetime.now(timezone.utc)

    settings = get_settings()
    default_max_age = settings.hotspot_max_age_days
    max_items_per_source = settings.hotspot_max_items_per_source

    sources = select_sources(lang=lang, keys=keys)
    failed_sources: list[str] = []
    age_cutoff = now - timedelta(days=default_max_age)

    # Keep the strongest copy of a story that arrives from several feeds.
    best_by_url: dict[str, Hotspot] = {}
    candidates: list[Hotspot] = []

    fetched = 0
    for source in sources:
        try:
            items = fetch_source(source, url=resolved_url(source, now))
        except FetchError as exc:
            log.warning("source %s failed: %s", source.key, exc)
            failed_sources.append(source.key)
            continue
        except Exception as exc:  # a parser bug must not kill the whole run
            log.exception("source %s raised: %s", source.key, exc)
            failed_sources.append(source.key)
            continue

        source_max_age = source.max_age_days if source.max_age_days is not None else default_max_age
        source_cutoff = now - timedelta(days=source_max_age)

        fresh_items = []
        for item in items:
            if item.published_at is not None and item.published_at < source_cutoff:
                continue
            if source.min_relevance > 0:
                # Title only: general feeds state the AI angle in the headline,
                # while summaries carry unrelated boilerplate.
                if relevance_score(item.title) < source.min_relevance:
                    continue
            fresh_items.append(item)

        fetched += len(fresh_items)
        result = dedupe_items(fresh_items, source)
        for item in result.kept[:max_items_per_source]:
            hotspot = to_hotspot(source, item)
            heat, trend, _breakdown = score_item(source, item, now=now)
            hotspot.heat_score = heat
            hotspot.trend_score = trend

            url_key = canonical_url(hotspot.url)
            if url_key and url_key in best_by_url:
                current = best_by_url[url_key]
                if heat > current.heat_score:
                    current.heat_score = heat
                    current.trend_score = trend
                current.status = "duplicate"
                continue

            candidates.append(hotspot)
            if url_key:
                best_by_url[url_key] = hotspot

    created = 0
    updated = 0
    for hotspot in candidates:
        existing = db.query(Hotspot).filter(Hotspot.external_id == hotspot.external_id).first()
        if existing is None:
            db.add(hotspot)
            created += 1
            continue

        # Never resurrect an item an editor already triaged.
        if existing.status in ("used", "ignored"):
            continue
        existing.title = hotspot.title
        existing.url = hotspot.url
        existing.summary = hotspot.summary
        existing.content = hotspot.content
        existing.author = hotspot.author
        existing.published_at = hotspot.published_at
        existing.fetched_at = hotspot.fetched_at
        existing.heat_score = hotspot.heat_score
        existing.trend_score = hotspot.trend_score
        existing.keywords = hotspot.keywords
        existing.tags = hotspot.tags
        updated += 1

    db.commit()

    return {
        "fetched": fetched,
        "created": created,
        "updated": updated,
        "failed_sources": failed_sources,
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }
