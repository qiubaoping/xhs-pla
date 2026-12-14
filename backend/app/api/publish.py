"""HTTP endpoints of the delivery side: build and export the Xiaohongshu package."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..api.deps import DbSession
from ..config import get_settings
from ..models import PublishPackage, Script, VideoJob
from ..schemas import (
    PackageCreate,
    PackageDetail,
    PackageList,
    PackageRead,
    Scene,
    ScriptRead,
)
from ..video import (
    TERMINAL_JOB_STATUSES,
    init_scene_status,
    run_job_to_completion,
    scenes_from_script,
)
from ..video.package import (
    PackageError,
    build_package_zip,
    next_publish_at,
    suggest_time_slots,
)
from ..video.provider import (
    MediaError,
    MediaParameterError,
    MediaProvider,
    get_provider,
    validate_job_request,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["publish"])

# Same alias trick as in the videos router: the override key has to be the
# get_provider object itself.
provider_dep = get_provider
ProviderDep = Depends(provider_dep)


def _detail(package: PublishPackage, script: Script | None) -> PackageDetail:
    payload = PackageRead.model_validate(package).model_dump()
    return PackageDetail(
        **payload, script=ScriptRead.model_validate(script) if script else None
    )


def _create_job(db: Session, script: Script, scenes: list[Scene]) -> VideoJob:
    """Create the default render run when the script has none yet."""
    settings = get_settings()
    try:
        validate_job_request(
            model=settings.video_model,
            resolution=settings.video_resolution,
            ratio=settings.video_ratio,
            durations=[scene.duration for scene in scenes],
        )
    except MediaParameterError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    job = VideoJob(
        script_id=script.id,
        model=settings.video_model,
        resolution=settings.video_resolution,
        ratio=settings.video_ratio,
        status="pending",
        scene_status=init_scene_status(scenes),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("/publish/packages", response_model=PackageList)
def list_packages(
    script_id: int | None = Query(None),
    db: Session = DbSession,
) -> PackageList:
    """List the export packages of one script (or all of them)."""
    query = db.query(PublishPackage)
    if script_id is not None:
        query = query.filter(PublishPackage.script_id == script_id)
    rows = query.order_by(PublishPackage.id.desc()).all()
    return PackageList(
        items=[PackageRead.model_validate(row) for row in rows], total=len(rows)
    )


@router.post("/publish/packages", response_model=PackageDetail)
def create_package(
    payload: PackageCreate,
    db: Session = DbSession,
    provider: MediaProvider = ProviderDep,
) -> PackageDetail:
    """Render the video if needed and pack everything into one export archive."""
    script = db.query(Script).filter(Script.id == payload.script_id).first()
    if script is None:
        raise HTTPException(status_code=404, detail="脚本不存在")
    scenes = scenes_from_script(script)
    if not scenes:
        raise HTTPException(status_code=400, detail="脚本还没有分镜，无法出片")

    job = (
        db.query(VideoJob)
        .filter(VideoJob.script_id == script.id)
        .order_by(VideoJob.id.desc())
        .first()
    )
    if job is None:
        job = _create_job(db, script, scenes)

    if job.status not in TERMINAL_JOB_STATUSES or not job.output_path:
        try:
            run_job_to_completion(job, provider, db)
        except MediaError as exc:
            db.commit()
            raise HTTPException(status_code=502, detail=f"视频生成失败：{exc}") from exc
        db.commit()
    db.refresh(job)

    if not job.output_path:
        raise HTTPException(
            status_code=409,
            detail=f"视频还没生成成功（任务状态 {job.status}）：{job.error or '未知原因'}",
        )

    warnings = [
        f"第 {item.get('index')} 镜失败：{item.get('error')}"
        for item in (job.scene_status or [])
        if isinstance(item, dict) and item.get("status") in ("failed", "cancelled")
    ]
    try:
        archive = build_package_zip(
            title=script.title,
            body=script.body,
            tags=script.tags or [],
            video_path=job.output_path,
            cover_path=job.cover_path,
            out_dir=get_settings().export_path(),
            style_profile_id=script.style_profile_id,
            warnings=warnings,
        )
    except PackageError as exc:
        raise HTTPException(status_code=500, detail=f"出片包生成失败：{exc}") from exc

    package = PublishPackage(
        script_id=script.id,
        video_path=job.output_path,
        cover_path=job.cover_path,
        title=script.title,
        body=script.body,
        tags=list(script.tags or []),
        scheduled_at=next_publish_at(script.style_profile_id),
        best_time_slots=suggest_time_slots(script.style_profile_id),
        status="ready",
        export_path=archive,
    )
    db.add(package)
    db.commit()
    db.refresh(package)
    return _detail(package, script)


@router.get("/publish/packages/{package_id}/export")
def export_package(package_id: int, db: Session = DbSession) -> FileResponse:
    """Stream the export archive."""
    package = db.query(PublishPackage).filter(PublishPackage.id == package_id).first()
    if package is None:
        raise HTTPException(status_code=404, detail="出片包不存在")
    archive = Path(package.export_path)
    if not archive.exists():
        raise HTTPException(
            status_code=410, detail=f"出片包文件不存在：{package.export_path}"
        )
    return FileResponse(archive, media_type="application/zip", filename=archive.name)
