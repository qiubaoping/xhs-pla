"""脚本 API：选题 → 脚本 + 分镜。

路径不带 /api 前缀（主控在 main.py 里统一挂前缀）。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from ..api.deps import DbSession, LLM
from ..content.scriptwriter import write_script
from ..content.storyboard import build_storyboard
from ..llm import LLMClient
from ..models import Script, Topic, utcnow
from ..schemas import (
    ScriptDetail,
    ScriptGenerateRequest,
    ScriptList,
    ScriptRead,
    ScriptUpdate,
    TopicRead,
)
from ..style.profiles import get_profile

log = logging.getLogger(__name__)

router = APIRouter(tags=["scripts"])


@router.get("/scripts", response_model=ScriptList)
def list_scripts(
    db: Session = DbSession,
    topic_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> ScriptList:
    """List scripts, optionally filtered by topic."""
    query = db.query(Script)
    if topic_id is not None:
        query = query.filter(Script.topic_id == topic_id)
    total = query.count()
    rows = query.order_by(Script.created_at.desc()).offset(offset).limit(limit).all()
    return ScriptList(items=[ScriptRead.model_validate(row) for row in rows], total=total)


@router.post("/scripts/generate", response_model=ScriptRead)
def generate_script(
    payload: ScriptGenerateRequest,
    db: Session = DbSession,
    llm: LLMClient = LLM,
) -> ScriptRead:
    """Write the script and split it into scenes.

    The topic moves to the scripted status so the workbench knows the copy is done.
    """
    topic = db.query(Topic).filter(Topic.id == payload.topic_id).first()
    if topic is None:
        raise HTTPException(status_code=404, detail="topic not found")

    profile = get_profile(payload.style_profile_id)
    draft = write_script(
        topic,
        profile,
        scene_count=payload.scene_count,
        target_duration=payload.target_duration,
        llm=llm,
    )
    board = build_storyboard(
        draft,
        profile,
        scene_count=payload.scene_count,
        target_duration=payload.target_duration,
        llm=llm,
        raw_scenes=draft.raw_scenes,
        slots=draft.slots,
    )
    for issue in board.issues:
        log.warning("分镜提示：%s", issue)

    script = Script(
        topic_id=topic.id,
        title=(draft.title or topic.title or "")[:512],
        body=draft.body,
        tags=list(draft.tags.tags),
        cover_title=draft.cover_title,
        cover_subtitle=draft.cover_subtitle,
        cover_prompt=draft.cover_prompt,
        scenes=[scene.model_dump() for scene in board.scenes],
        style_profile_id=profile.id,
        target_duration=payload.target_duration,
        status="draft",
    )
    db.add(script)
    topic.status = "scripted"
    db.commit()
    db.refresh(script)
    log.info(
        "生成脚本 #%s（选题 #%s）：%s 镜 / %ss",
        script.id,
        topic.id,
        len(board.scenes),
        board.total_duration,
    )
    return ScriptRead.model_validate(script)


@router.get("/scripts/{script_id}", response_model=ScriptDetail)
def get_script(script_id: int, db: Session = DbSession) -> ScriptDetail:
    """One script with its topic."""
    script = db.query(Script).filter(Script.id == script_id).first()
    if script is None:
        raise HTTPException(status_code=404, detail="script not found")
    detail = ScriptDetail.model_validate(script)
    if script.topic is not None:
        detail.topic = TopicRead.model_validate(script.topic)
    return detail


@router.patch("/scripts/{script_id}", response_model=ScriptDetail)
def update_script(
    script_id: int,
    payload: ScriptUpdate,
    db: Session = DbSession,
) -> ScriptDetail:
    """Edit copy, tags, cover or the storyboard by hand."""
    script = db.query(Script).filter(Script.id == script_id).first()
    if script is None:
        raise HTTPException(status_code=404, detail="script not found")

    data = payload.model_dump(exclude_unset=True)
    scenes = data.pop("scenes", None)
    for field, value in data.items():
        if value is None:
            continue
        setattr(script, field, value)
    if scenes is not None:
        script.scenes = [dict(scene) for scene in scenes]
    script.updated_at = utcnow()
    db.commit()
    db.refresh(script)

    detail = ScriptDetail.model_validate(script)
    if script.topic is not None:
        detail.topic = TopicRead.model_validate(script.topic)
    return detail
