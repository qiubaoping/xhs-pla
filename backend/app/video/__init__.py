"""Video module: provider abstraction, H3 prompt builder, job engine, composition.

The job engine lives in the package (not in the router) so the HTTP API, the
background runner and the publish flow all share one implementation.
"""

from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Sequence

from ..config import get_settings
from ..models import VideoJob
from ..schemas import Scene
from .composer import ComposeError, ShotClip, compose, mux_audio
from .provider import (
    MediaError,
    MediaParameterError,
    MediaProvider,
    build_h3_prompt,
    get_model_spec,
    get_provider,
    validate_h3_prompt,
)

log = logging.getLogger(__name__)

# The Matrix connector rate-limits concurrent generations, so the engine never
# keeps more than two shots in flight.
MAX_CONCURRENCY = 2

SCENE_PENDING = "pending"
SCENE_QUEUED = "queued"
SCENE_RUNNING = "running"
SCENE_SUCCEEDED = "succeeded"
SCENE_FAILED = "failed"
SCENE_CANCELLED = "cancelled"
ACTIVE_SCENE_STATUSES = (SCENE_PENDING, SCENE_QUEUED, SCENE_RUNNING)
TERMINAL_SCENE_STATUSES = (SCENE_SUCCEEDED, SCENE_FAILED, SCENE_CANCELLED)
TERMINAL_JOB_STATUSES = ("completed", "partial", "failed")


def tts_fallback_enabled() -> bool:
    """TTS is opt-in: H3 renders the dialogue natively, so the extra call is waste."""
    return os.getenv("XHS_TTS_FALLBACK", "").strip().lower() in {"1", "true", "yes", "on"}


def init_scene_status(scenes: Sequence[Scene]) -> list[dict[str, Any]]:
    """Fresh per-shot bookkeeping for a job, in playback order."""
    ordered = sorted(scenes, key=lambda scene: scene.index)
    return [
        {
            "index": scene.index,
            "duration": int(scene.duration),
            "status": SCENE_PENDING,
            "provider_task_id": "",
            "video_url": "",
            "local_path": "",
            "error": "",
        }
        for scene in ordered
    ]


def scenes_from_script(script: Any) -> list[Scene]:
    """Read the storyboard off a Script row, skipping broken entries."""
    scenes: list[Scene] = []
    for raw in getattr(script, "scenes", None) or []:
        try:
            scenes.append(Scene.model_validate(raw))
        except Exception as exc:  # noqa: BLE001 - one bad scene must not kill the job
            log.warning("忽略无法解析的分镜 %r：%s", raw, exc)
    scenes.sort(key=lambda scene: scene.index)
    return scenes


def scene_statuses(job: VideoJob) -> list[dict[str, Any]]:
    """Normalise the JSON column so every key is present."""
    statuses: list[dict[str, Any]] = []
    for raw in job.scene_status or []:
        if not isinstance(raw, dict):
            continue
        statuses.append(
            {
                "index": int(raw.get("index") or 0),
                "duration": int(raw.get("duration") or 0),
                "status": str(raw.get("status") or SCENE_PENDING),
                "provider_task_id": str(raw.get("provider_task_id") or ""),
                "video_url": str(raw.get("video_url") or ""),
                "local_path": str(raw.get("local_path") or ""),
                "error": str(raw.get("error") or ""),
            }
        )
    statuses.sort(key=lambda item: item["index"])
    return statuses


def job_media_dir(job: VideoJob, media_dir: Path | str | None = None) -> Path:
    """Where the shots and the rendered video of one job live."""
    base = Path(media_dir) if media_dir else get_settings().media_path()
    target = base / f"job-{job.id}"
    target.mkdir(parents=True, exist_ok=True)
    return target


def _submit_scene(
    job: VideoJob,
    provider: MediaProvider,
    by_index: dict[int, Scene],
    item: dict[str, Any],
) -> str:
    """Build the H3 prompt for one shot and hand it to the provider."""
    scene = by_index.get(item["index"])
    if scene is None:
        raise MediaParameterError(f"第 {item['index']} 镜不在分镜表里，无法提交")
    prompt = build_h3_prompt([scene])
    report = validate_h3_prompt(prompt)
    for warning in report.warnings:
        log.warning("第 %s 镜 prompt 提示：%s", item["index"], warning)
    if not report.ok:
        raise MediaParameterError(
            f"第 {item['index']} 镜 prompt 不符合 H3 格式：{'；'.join(report.errors)}"
        )
    return provider.submit_video(
        model=job.model,
        prompt=prompt,
        duration=int(scene.duration),
        ratio=job.ratio,
        resolution=job.resolution,
    )


def _maybe_add_tts(
    job: VideoJob,
    provider: MediaProvider,
    by_index: dict[int, Scene],
    item: dict[str, Any],
    media_dir: Path | str | None = None,
) -> str:
    """Optional voice-over for the models that ship without a native audio track."""
    try:
        spec = get_model_spec(job.model)
    except MediaError:
        return ""
    if spec.supports_native_audio or not tts_fallback_enabled():
        return ""
    scene = by_index.get(item["index"])
    narration = (scene.narration if scene else "") or ""
    if not narration.strip():
        return ""
    try:
        node_id = provider.synthesize_speech(narration)
        url = provider.get_asset_url(node_id)
        shot_dir = job_media_dir(job, media_dir)
        audio = shot_dir / f"scene-{item['index']:02d}.m4a"
        provider.download(url, audio)
        voiced = shot_dir / f"scene-{item['index']:02d}.voiced.mp4"
        mux_audio(item["local_path"], audio, voiced)
    except (MediaError, OSError) as exc:
        return f"配音兜底失败：{exc}"
    item["local_path"] = str(voiced)
    return ""


def _refresh_job_status(job: VideoJob, statuses: list[dict[str, Any]]) -> None:
    """Derive the job level status from the shot level statuses."""
    active = [item for item in statuses if item["status"] in ACTIVE_SCENE_STATUSES]
    succeeded = [item for item in statuses if item["status"] == SCENE_SUCCEEDED]
    failed = [item for item in statuses if item["status"] in (SCENE_FAILED, SCENE_CANCELLED)]
    if active:
        job.status = (
            SCENE_RUNNING
            if any(item["status"] != SCENE_PENDING for item in active)
            else SCENE_PENDING
        )
        return
    if not succeeded:
        job.status = "failed"
        job.error = "；".join(
            f"第 {item['index']} 镜失败：{item['error']}" for item in failed
        )
        return
    job.status = "partial" if failed else "completed"
    job.error = "；".join(f"第 {item['index']} 镜失败：{item['error']}" for item in failed)


def _compose_job(
    job: VideoJob,
    scenes: Sequence[Scene],
    statuses: list[dict[str, Any]],
    media_dir: Path | str | None,
):
    """Render the finished shots into the delivery video."""
    by_index = {scene.index: scene for scene in scenes}
    shots: list[ShotClip] = []
    included: list[Scene] = []
    for item in statuses:
        if item["status"] != SCENE_SUCCEEDED:
            continue
        scene = by_index.get(item["index"])
        if scene is None:
            continue
        shots.append(
            ShotClip(
                index=item["index"], path=item["local_path"], duration=item["duration"]
            )
        )
        included.append(scene)
    return compose(
        shots,
        included,
        job_media_dir(job, media_dir),
        ratio=job.ratio,
        resolution=job.resolution,
    )


def advance_job(
    job: VideoJob,
    provider: MediaProvider,
    db: Any = None,
    *,
    media_dir: Path | str | None = None,
    compose_output: bool = True,
) -> dict[str, Any]:
    """Advance the job by one round: submit, poll, download, compose when ready.

    One round only waits for a single provider call per shot, so the HTTP endpoint
    stays fast enough to be polled by the workbench.
    """
    scenes = scenes_from_script(job.script)
    statuses = scene_statuses(job)
    if not statuses:
        job.scene_status = []
        return {"submitted": 0, "polled": 0, "downloaded": 0, "status": job.status}

    by_index = {scene.index: scene for scene in scenes}
    pending = [item for item in statuses if item["status"] == SCENE_PENDING]
    active = [item for item in statuses if item["status"] in (SCENE_QUEUED, SCENE_RUNNING)]

    submitted = 0
    if pending:
        with ThreadPoolExecutor(max_workers=MAX_CONCURRENCY) as pool:
            futures = {
                pool.submit(_submit_scene, job, provider, by_index, item): item
                for item in pending
            }
            for future, item in futures.items():
                try:
                    task_id = future.result()
                except MediaError as exc:
                    item["status"] = SCENE_FAILED
                    item["error"] = str(exc)
                    continue
                item["provider_task_id"] = task_id
                item["status"] = SCENE_QUEUED
                submitted += 1

    polled = 0
    downloaded = 0
    if active:
        with ThreadPoolExecutor(max_workers=MAX_CONCURRENCY) as pool:
            futures = {
                pool.submit(provider.query_video, item["provider_task_id"], job.model): item
                for item in active
            }
            for future, item in futures.items():
                try:
                    result = future.result()
                except MediaError as exc:
                    item["status"] = SCENE_FAILED
                    item["error"] = f"查询失败：{exc}"
                    continue
                polled += 1
                payload = result or {}
                status = str(payload.get("status") or SCENE_RUNNING)
                item["status"] = status
                if status == SCENE_SUCCEEDED:
                    node_id = str(payload.get("node_id") or "")
                    if not node_id:
                        item["status"] = SCENE_FAILED
                        item["error"] = "provider 返回成功但没有给出 node_id"
                        continue
                    try:
                        url = provider.get_asset_url(node_id)
                        dest = (
                            job_media_dir(job, media_dir) / f"scene-{item['index']:02d}.mp4"
                        )
                        local = provider.download(url, dest)
                    except MediaError as exc:
                        item["status"] = SCENE_FAILED
                        item["error"] = f"下载失败：{exc}"
                        continue
                    item["video_url"] = url
                    item["local_path"] = str(local)
                    downloaded += 1
                    tts_error = _maybe_add_tts(
                        job, provider, by_index, item, media_dir
                    )
                    if tts_error:
                        item["error"] = tts_error
                        log.warning("第 %s 镜：%s", item["index"], tts_error)
                elif status in (SCENE_FAILED, SCENE_CANCELLED):
                    item["error"] = str(payload.get("error") or f"provider 返回 {status}")

    job.scene_status = statuses
    _refresh_job_status(job, statuses)
    if compose_output and job.status in ("completed", "partial"):
        try:
            result = _compose_job(job, scenes, statuses, media_dir)
        except ComposeError as exc:
            job.status = "failed"
            job.error = f"合成失败：{exc}"
        else:
            job.output_path = result.video_path
            job.cover_path = result.cover_path
            for warning in result.warnings:
                log.warning("任务 %s 合成提示：%s", job.id, warning)
    return {
        "submitted": submitted,
        "polled": polled,
        "downloaded": downloaded,
        "status": job.status,
    }


def run_job_to_completion(
    job: VideoJob,
    provider: MediaProvider,
    db: Any = None,
    *,
    max_rounds: int = 60,
    **kwargs: Any,
) -> VideoJob:
    """Drive the job until every shot reached a terminal state."""
    for _ in range(max_rounds):
        advance_job(job, provider, db, **kwargs)
        if job.status in TERMINAL_JOB_STATUSES:
            break
    return job


def start_background_advance(
    job_id: int, provider: MediaProvider | None = None, *, max_rounds: int = 120
) -> bool:
    """Advance a job in a background thread with its own database session."""

    def _worker() -> None:
        from ..db import get_session_factory

        session = get_session_factory()()
        try:
            job = session.get(VideoJob, job_id)
            if job is None:
                log.warning("后台推进：找不到视频任务 %s", job_id)
                return
            active = provider or get_provider()
            for _ in range(max_rounds):
                advance_job(job, active, session)
                session.commit()
                if job.status in TERMINAL_JOB_STATUSES:
                    return
        except Exception:  # noqa: BLE001 - a background thread must not die silently
            log.exception("后台推进视频任务 %s 失败", job_id)
        finally:
            session.close()

    threading.Thread(target=_worker, name=f"video-job-{job_id}", daemon=True).start()
    return True


__all__ = [
    "MAX_CONCURRENCY",
    "MediaProvider",
    "advance_job",
    "build_h3_prompt",
    "get_provider",
    "init_scene_status",
    "job_media_dir",
    "run_job_to_completion",
    "scene_statuses",
    "scenes_from_script",
    "start_background_advance",
    "tts_fallback_enabled",
    "validate_h3_prompt",
]

