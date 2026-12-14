"""HTTP endpoints of the video pipeline: create a job, watch it, push it forward."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..api.deps import DbSession
from ..models import Script, VideoJob
from ..schemas import (
    SceneStatus,
    SceneStatusList,
    VideoJobCreate,
    VideoJobDetail,
    VideoJobList,
    VideoJobRead,
)
from ..video import advance_job, init_scene_status, scenes_from_script
from ..video.provider import (
    MediaError,
    MediaParameterError,
    MediaProvider,
    get_provider,
    validate_job_request,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["videos"])

# provider_dep is an alias of get_provider and not a wrapper: FastAPI keys its
# dependency overrides by the callable object, so a wrapper would register a
# different key and app.dependency_overrides[get_provider] would never fire.
provider_dep = get_provider
ProviderDep = Depends(provider_dep)


def _get_job(db: Session, job_id: int) -> VideoJob:
    job = db.query(VideoJob).filter(VideoJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=404, detail="视频任务不存在")
    return job


def _detail(job: VideoJob) -> VideoJobDetail:
    payload = VideoJobRead.model_validate(job).model_dump()
    return VideoJobDetail(**payload, scene_status=list(job.scene_status or []))


@router.get("/videos/jobs", response_model=VideoJobList)
def list_jobs(
    script_id: int | None = Query(None),
    db: Session = DbSession,
) -> VideoJobList:
    """List the render runs of one script (or all of them)."""
    query = db.query(VideoJob)
    if script_id is not None:
        query = query.filter(VideoJob.script_id == script_id)
    rows = query.order_by(VideoJob.id.desc()).all()
    return VideoJobList(
        items=[VideoJobRead.model_validate(row) for row in rows], total=len(rows)
    )


@router.post("/videos/jobs", response_model=VideoJobRead)
def create_job(
    payload: VideoJobCreate,
    db: Session = DbSession,
    provider: MediaProvider = ProviderDep,
) -> VideoJobRead:
    """Start a render run for a script: one provider task per storyboard shot."""
    script = db.query(Script).filter(Script.id == payload.script_id).first()
    if script is None:
        raise HTTPException(status_code=404, detail="脚本不存在")
    scenes = scenes_from_script(script)
    if not scenes:
        raise HTTPException(status_code=400, detail="脚本还没有分镜，无法生成视频")
    try:
        validate_job_request(
            model=payload.model,
            resolution=payload.resolution,
            ratio=payload.ratio,
            durations=[scene.duration for scene in scenes],
        )
    except MediaParameterError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job = VideoJob(
        script_id=script.id,
        model=payload.model,
        resolution=payload.resolution,
        ratio=payload.ratio,
        status="pending",
        scene_status=init_scene_status(scenes),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Start the run right away; the workbench keeps the job moving with
    # POST /videos/jobs/{id}/advance.
    try:
        advance_job(job, provider, db)
    except MediaError as exc:
        log.warning("视频任务 %s 首次推进失败：%s", job.id, exc)
        job.error = str(exc)
    db.commit()
    db.refresh(job)
    return VideoJobRead.model_validate(job)


@router.get("/videos/jobs/{job_id}", response_model=VideoJobDetail)
def get_job(job_id: int, db: Session = DbSession) -> VideoJobDetail:
    """Full job state, including the per shot bookkeeping."""
    return _detail(_get_job(db, job_id))


@router.get("/videos/jobs/{job_id}/scenes", response_model=SceneStatusList)
def get_job_scenes(job_id: int, db: Session = DbSession) -> SceneStatusList:
    """Per shot status of a job."""
    job = _get_job(db, job_id)
    items = [SceneStatus.model_validate(item) for item in (job.scene_status or [])]
    return SceneStatusList(items=items)


@router.post("/videos/jobs/{job_id}/advance", response_model=VideoJobDetail)
def advance(
    job_id: int,
    db: Session = DbSession,
    provider: MediaProvider = ProviderDep,
) -> VideoJobDetail:
    """Push the job forward by one round: submit, poll, download, compose."""
    job = _get_job(db, job_id)
    try:
        advance_job(job, provider, db)
    except MediaError as exc:
        log.warning("视频任务 %s 推进失败：%s", job.id, exc)
        job.error = str(exc)
    db.commit()
    db.refresh(job)
    return _detail(job)
