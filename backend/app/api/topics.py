"""选题 API：热点 → 选题。

路径不带 /api 前缀（主控在 main.py 里统一挂前缀）。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from ..api.deps import DbSession, LLM
from ..content.selector import select_topics
from ..llm import LLMClient
from ..models import Hotspot, Script, Topic, utcnow
from ..schemas import TopicGenerateRequest, TopicList, TopicRead, TopicUpdate
from ..style.profiles import get_profile

log = logging.getLogger(__name__)

router = APIRouter(tags=["topics"])


@router.get("/topics", response_model=TopicList)
def list_topics(
    db: Session = DbSession,
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> TopicList:
    """List topics, hottest first."""
    query = db.query(Topic)
    if status:
        query = query.filter(Topic.status == status)
    total = query.count()
    rows = (
        query.order_by(Topic.heat_score.desc(), Topic.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return TopicList(items=[TopicRead.model_validate(row) for row in rows], total=total)


@router.post("/topics/generate", response_model=TopicList)
def generate_topics(
    payload: TopicGenerateRequest,
    db: Session = DbSession,
    llm: LLMClient = LLM,
) -> TopicList:
    """把热点池变成选题。

    没指定热点时自动取热度最高的一批；已有脚本的热点会被降权，避免重复做同一条。
    """
    profile = get_profile(payload.style_profile_id)
    count = max(1, min(payload.count, 20))

    hotspots: list[Hotspot] = []
    if payload.hotspot_ids:
        hotspots = db.query(Hotspot).filter(Hotspot.id.in_(payload.hotspot_ids)).all()
    if not hotspots:
        hotspots = (
            db.query(Hotspot)
            .order_by(Hotspot.heat_score.desc())
            .limit(max(count * 3, 10))
            .all()
        )
    if not hotspots:
        raise HTTPException(status_code=404, detail="热点池为空，先刷新热点")

    already_scripted = {
        row[0]
        for row in db.query(Topic.hotspot_id).join(Script, Script.topic_id == Topic.id).all()
        if row[0]
    }

    drafts = select_topics(
        hotspots,
        profile,
        count,
        llm=llm,
        scripted_hotspot_ids=already_scripted,
    )

    topics: list[Topic] = []
    for draft in drafts:
        topic = Topic(
            hotspot_id=draft.hotspot_id,
            title=(draft.title or "")[:512],
            angle=draft.angle,
            hook=draft.hook,
            why_now=draft.why_now,
            audience=draft.audience,
            keywords=list(draft.keywords or []),
            heat_score=draft.heat_score,
            style_profile_id=profile.id,
            status="draft",
        )
        db.add(topic)
        db.flush()
        if draft.hotspot_id:
            hotspot = db.query(Hotspot).filter(Hotspot.id == draft.hotspot_id).first()
            if hotspot is not None:
                hotspot.status = "selected"
                hotspot.topic_id = topic.id
        topics.append(topic)
        log.info("生成选题 #%s「%s」（热点 %s）", topic.id, topic.title, draft.hotspot_id)

    db.commit()
    for topic in topics:
        db.refresh(topic)
    return TopicList(items=[TopicRead.model_validate(topic) for topic in topics], total=len(topics))


@router.patch("/topics/{topic_id}", response_model=TopicRead)
def update_topic(
    topic_id: int,
    payload: TopicUpdate,
    db: Session = DbSession,
) -> TopicRead:
    """Edit a topic by hand (the workbench keeps editorial control)."""
    topic = db.query(Topic).filter(Topic.id == topic_id).first()
    if topic is None:
        raise HTTPException(status_code=404, detail="topic not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        if value is None:
            continue
        setattr(topic, field, value)
    topic.updated_at = utcnow()
    db.commit()
    db.refresh(topic)
    return TopicRead.model_validate(topic)
