from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..api.deps import DbSession
from ..models import Hotspot, Topic
from ..schemas import HotspotList, HotspotRead, HotspotStats, HotspotUpdate, RefreshResult
from ..style.profiles import DEFAULT_PROFILE_ID
from ..ingest.pipeline import refresh_hotspots

log = logging.getLogger(__name__)

router = APIRouter(tags=["hotspots"])


@router.get("/hotspots", response_model=HotspotList)
def list_hotspots(
    db: Session = DbSession,
    lang: str = Query("all", pattern="^(all|zh|en)$"),
    status: str | None = Query(None),
    min_score: float = Query(0.0, ge=0, le=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> HotspotList:
    """List hotspots, hottest first."""
    query = db.query(Hotspot).filter(Hotspot.heat_score >= min_score)
    if lang != "all":
        query = query.filter(Hotspot.lang == lang)
    if status:
        query = query.filter(Hotspot.status == status)

    total = query.count()
    rows = (
        query.order_by(Hotspot.heat_score.desc(), Hotspot.published_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return HotspotList(items=[HotspotRead.model_validate(row) for row in rows], total=total)


@router.get("/hotspots/stats", response_model=HotspotStats)
def hotspot_stats(db: Session = DbSession) -> HotspotStats:
    """Counts by language, status and source, for the dashboard."""
    rows = db.query(Hotspot).all()
    by_lang: dict[str, int] = {}
    by_status: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for row in rows:
        by_lang[row.lang] = by_lang.get(row.lang, 0) + 1
        by_status[row.status] = by_status.get(row.status, 0) + 1
        by_source[row.source_name] = by_source.get(row.source_name, 0) + 1
    average = sum(r.heat_score for r in rows) / len(rows) if rows else 0.0
    return HotspotStats(
        total=len(rows),
        by_lang=by_lang,
        by_status=by_status,
        by_source=by_source,
        avg_heat_score=round(average, 2),
    )


@router.post("/hotspots/refresh", response_model=RefreshResult)
def refresh(
    db: Session = DbSession,
    sources: list[str] | None = None,
    lang: str = Query("all", pattern="^(all|zh|en)$"),
) -> RefreshResult:
    """Pull the registry and store whatever is new."""
    summary = refresh_hotspots(db, keys=sources, lang=lang)
    return RefreshResult(**summary)


@router.post("/hotspots/{hotspot_id}/select")
def select_hotspot(hotspot_id: int, db: Session = DbSession) -> dict[str, int]:
    """Turn a hotspot into a topic.

    The topic starts as a draft: the angle and hook get filled in later by the
    content module, which owns editorial judgement.
    """
    hotspot = db.query(Hotspot).filter(Hotspot.id == hotspot_id).first()
    if hotspot is None:
        raise HTTPException(status_code=404, detail="hotspot not found")

    topic = Topic(
        hotspot_id=hotspot.id,
        title=hotspot.title[:512],
        status="draft",
        style_profile_id=DEFAULT_PROFILE_ID,
        keywords=hotspot.keywords or [],
        heat_score=hotspot.heat_score,
    )
    db.add(topic)
    db.flush()

    hotspot.status = "selected"
    hotspot.topic_id = topic.id
    db.commit()
    return {"topic_id": topic.id}


@router.patch("/hotspots/{hotspot_id}", response_model=HotspotRead)
def update_hotspot(
    hotspot_id: int,
    payload: HotspotUpdate,
    db: Session = DbSession,
) -> HotspotRead:
    """Change a hotspot's triage state."""
    hotspot = db.query(Hotspot).filter(Hotspot.id == hotspot_id).first()
    if hotspot is None:
        raise HTTPException(status_code=404, detail="hotspot not found")
    if payload.status is not None:
        hotspot.status = payload.status
    db.commit()
    db.refresh(hotspot)
    return HotspotRead.model_validate(hotspot)
