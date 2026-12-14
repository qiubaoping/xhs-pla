"""Video pipeline tests.

They never touch the network and never call the real Matrix CLI: the provider
dependency is overridden with FakeMediaProvider, which renders a few seconds of
solid colour with ffmpeg so the whole chain can be exercised offline.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Script, Topic
from app.schemas import Scene
from app.video import init_scene_status, scenes_from_script
from app.video.package import next_publish_at, slugify, suggest_time_slots
from app.video.provider import (
    FakeMediaProvider,
    MediaParameterError,
    build_h3_prompt,
    validate_h3_prompt,
    validate_video_params,
)
from app.video.subtitle import build_cues, format_srt_timestamp, render_srt


def _scenes() -> list[Scene]:
    return [
        Scene(
            index=1,
            duration=4,
            narration="先说结论，这条消息跟你有关。",
            on_screen_text="先说结论",
            visual_prompt="竖屏特写，笔记本电脑屏幕亮着代码界面",
            ambience="安静的室内环境音，远处轻微键盘声",
            sfx="轻微的提示音",
            continuity="固定主角：28 岁女性，米白色针织衫",
        ),
        Scene(
            index=2,
            duration=5,
            narration="第一件事是省时间，第二件事是稳不稳。",
            on_screen_text="两点说清楚",
            visual_prompt="竖屏中景，主角指向屏幕上的对比表格",
            ambience="室内环境音",
            sfx="",
            continuity="延续第 1 镜的主角与服装",
        ),
        Scene(
            index=3,
            duration=4,
            narration="你最想先试哪一个？评论区告诉我。",
            on_screen_text="你会先试哪个",
            visual_prompt="竖屏近景，主角对镜头说话",
            ambience="室内环境音",
            sfx="",
            continuity="延续前两镜",
        ),
    ]


@pytest.fixture()
def api(db, tmp_path):
    """A TestClient over the video and publish routers with the fake provider."""
    from app.api.publish import router as publish_router
    from app.api.videos import router as videos_router
    from app.video.provider import get_provider

    app = FastAPI()
    app.include_router(videos_router, prefix="/api")
    app.include_router(publish_router, prefix="/api")

    def _override_db():
        session = next(get_db())
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_provider] = lambda: FakeMediaProvider(
        work_dir=tmp_path / "fake_media"
    )
    with TestClient(app) as client:
        yield client


def _create_script(
    db: Session, scenes: list[Scene] | None = None, *, title: str = "测试脚本"
) -> Script:
    topic = Topic(hotspot_id=1, title="测试选题", status="approved")
    db.add(topic)
    db.flush()
    script = Script(
        topic_id=topic.id,
        title=title,
        body="先说结论：\n这条消息跟你有关。\n你最想先试哪一个？",
        tags=["AI速递", "效率提升", "AI工具"],
        cover_title="这条 AI 消息",
        cover_subtitle="跟你有关系吗",
        cover_prompt="竖版封面，深色科技感背景",
        scenes=[scene.model_dump() for scene in (scenes or _scenes())],
        style_profile_id="xhs_ai_tech",
        target_duration=13,
        status="approved",
    )
    db.add(script)
    db.commit()
    db.refresh(script)
    return script


def _drive(api: TestClient, job_id: int, rounds: int = 12) -> dict:
    """Advance a job until it reaches a terminal state."""
    detail: dict = {}
    for _ in range(rounds):
        response = api.post(f"/api/videos/jobs/{job_id}/advance")
        assert response.status_code == 200, response.text
        detail = response.json()
        if detail["status"] in {"completed", "partial", "failed"}:
            break
    return detail


# --- H3 prompt -----------------------------------------------------------------------


def test_h3_prompt_follows_the_model_format():
    prompt = build_h3_prompt(_scenes())

    # [Shot 1] has to be the first token after the field name.
    assert prompt.startswith("integrated_multimodal_description: [Shot 1] ")
    # The cut stamps have to increase strictly.
    assert "[Shot 2] At 00:04.000," in prompt
    assert "[Shot 3] At 00:09.000," in prompt
    # Dialogue stays Chinese and names the speaker.
    assert "<d>[Chinese]先说结论，这条消息跟你有关。</d>" in prompt
    assert "(S1) says:" in prompt
    # On screen text uses English double quotes.
    assert 'On-screen text: "先说结论"' in prompt
    # The soundscape and the music are English.
    soundscape = re.search(r"^overall_soundscape:\s*(.+)$", prompt, re.MULTILINE)
    music = re.search(r"^non_diegetic_music:\s*(.+)$", prompt, re.MULTILINE)
    assert soundscape and music
    assert not re.search(r"[\u4e00-\u9fff]", soundscape.group(1))
    assert not re.search(r"[\u4e00-\u9fff]", music.group(1))
    # Duration and aspect ratio are never spelled out as prose.
    assert "16:9" not in prompt
    assert not re.search(r"\d+\s*秒", prompt)

    report = validate_h3_prompt(prompt)
    assert report.ok, report.errors


def test_h3_prompt_i2va_and_voiceover():
    prompt = build_h3_prompt(_scenes()[:1], i2va=True, voiceover=True)
    lines = prompt.splitlines()
    assert lines[0] == "I2VA:"
    assert lines[1].startswith(
        "For the target video, at 0.00 seconds into the target video, <Picture 1>"
    )
    assert lines[2] == ""
    assert lines[3].startswith("integrated_multimodal_description: [Shot 1]")
    assert "says in an off-screen voiceover:" in prompt
    assert "lips stay closed" in prompt or "lips closed" in prompt
    assert validate_h3_prompt(prompt).ok


def test_h3_prompt_validation_reports_structural_problems():
    broken = (
        "integrated_multimodal_description: A person walks into the room.\n"
        "overall_soundscape: A quiet room.\n"
        "non_diegetic_music: N/A"
    )
    report = validate_h3_prompt(broken)
    assert not report.ok
    assert any("[Shot 1]" in error for error in report.errors)


# --- model capability table -----------------------------------------------------------


@pytest.mark.parametrize(
    "model,overrides",
    [
        ("MiniMax-H3-Max", {"resolution": "2K"}),
        ("MiniMax-H3-Max", {"reference_images": ["https://example.com/a.jpg"]}),
        ("MiniMax-H3-Max", {"reference_videos": ["https://example.com/a.mp4"]}),
        ("MiniMax-Hailuo-2.3", {"duration": 7}),
        ("MiniMax-Hailuo-2.3", {"duration": 8}),
        ("MiniMax-H3", {"duration": 3}),
        ("MiniMax-H3", {"duration": 16}),
        ("MiniMax-H3", {"resolution": "1080P"}),
        ("MiniMax-H3", {"ratio": "5:4"}),
    ],
)
def test_model_parameter_validation_rejects(model, overrides):
    params = {
        "model": model,
        "prompt": "x" * 120,
        "duration": 6,
        "resolution": "768P",
        "ratio": "9:16",
    }
    params.update(overrides)
    with pytest.raises(MediaParameterError):
        validate_video_params(**params)


@pytest.mark.parametrize(
    "model,duration,resolution",
    [
        ("MiniMax-H3", 4, "768P"),
        ("MiniMax-H3", 15, "2K"),
        ("MiniMax-H3-Max", 5, "480P"),
        ("MiniMax-H3-Max", 15, "768P"),
        ("MiniMax-Hailuo-2.3", 6, "768P"),
        ("MiniMax-Hailuo-2.3", 10, "768P"),
    ],
)
def test_model_parameter_validation_accepts(model, duration, resolution):
    spec = validate_video_params(
        model=model,
        prompt="x" * 120,
        duration=duration,
        resolution=resolution,
        ratio="9:16",
    )
    assert spec.name == model


def test_prompt_length_limit_is_enforced_before_any_paid_call(tmp_path):
    with pytest.raises(MediaParameterError):
        validate_video_params(
            model="MiniMax-H3", prompt="x" * 7001, duration=6, resolution="768P", ratio="9:16"
        )
    with pytest.raises(MediaParameterError):
        validate_video_params(
            model="MiniMax-Hailuo-2.3",
            prompt="x" * 3001,
            duration=6,
            resolution="768P",
        )

    provider = FakeMediaProvider(work_dir=tmp_path / "fake")
    with pytest.raises(MediaParameterError):
        provider.submit_video(
            model="MiniMax-H3", prompt="x" * 7001, duration=6, resolution="768P", ratio="9:16"
        )
    with pytest.raises(MediaParameterError):
        provider.submit_video(
            model="MiniMax-H3-Max",
            prompt="x" * 100,
            duration=6,
            resolution="2K",
            ratio="9:16",
        )


# --- subtitle timeline ----------------------------------------------------------------


def test_srt_timeline_follows_the_storyboard():
    cues = build_cues(_scenes())
    assert [(cue.start, cue.end) for cue in cues] == [(0.0, 4.0), (4.0, 9.0), (9.0, 13.0)]
    srt = render_srt(cues)
    assert "00:00:00,000 --> 00:00:04,000" in srt
    assert "00:00:04,000 --> 00:00:09,000" in srt
    assert "00:00:09,000 --> 00:00:13,000" in srt
    assert format_srt_timestamp(3661.5) == "01:01:01,500"
    assert format_srt_timestamp(0) == "00:00:00,000"




# --- job orchestration ----------------------------------------------------------------


def test_scene_status_flow_through_the_api(api, db):
    script = _create_script(db)
    created = api.post(
        "/api/videos/jobs",
        json={
            "script_id": script.id,
            "model": "MiniMax-H3",
            "resolution": "768P",
            "ratio": "9:16",
        },
    )
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]
    assert created.json()["status"] in {"pending", "running"}

    scenes = api.get(f"/api/videos/jobs/{job_id}/scenes")
    assert scenes.status_code == 200
    items = scenes.json()["items"]
    assert len(items) == 3
    assert [item["index"] for item in items] == [1, 2, 3]
    assert [item["duration"] for item in items] == [4, 5, 4]
    assert all(item["status"] in {"pending", "queued"} for item in items)
    # The fake provider never leaves the sandbox.
    assert all(item["provider_task_id"].startswith("fake-") for item in items)

    detail = _drive(api, job_id)
    assert detail["status"] == "completed", detail
    assert all(item["status"] == "succeeded" for item in detail["scene_status"])
    assert all(item["local_path"] for item in detail["scene_status"])
    assert Path(detail["output_path"]).exists()
    assert Path(detail["cover_path"]).exists()

    listing = api.get("/api/videos/jobs", params={"script_id": script.id})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == job_id


def test_one_failed_shot_does_not_kill_the_job(api, db):
    scenes = _scenes()
    # The fake provider fails any shot whose prompt carries the failure marker.
    scenes[1].visual_prompt = "竖屏中景，[[FAIL]]主角指向屏幕上的对比表格"
    script = _create_script(db, scenes)

    created = api.post("/api/videos/jobs", json={"script_id": script.id})
    assert created.status_code == 200, created.text
    detail = _drive(api, created.json()["id"])

    assert detail["status"] == "partial", detail
    by_index = {item["index"]: item for item in detail["scene_status"]}
    assert by_index[2]["status"] == "failed"
    assert by_index[2]["error"]
    assert by_index[1]["status"] == "succeeded"
    assert by_index[3]["status"] == "succeeded"
    # The good shots still make a video.
    assert detail["output_path"]
    assert Path(detail["output_path"]).exists()
    assert "第 2 镜" in detail["error"]


def test_publish_package_contains_the_whole_delivery(api, db):
    script = _create_script(db)
    package = api.post("/api/publish/packages", json={"script_id": script.id})
    assert package.status_code == 200, package.text
    data = package.json()
    assert data["title"] == "测试脚本"
    assert data["tags"] == ["AI速递", "效率提升", "AI工具"]
    assert data["script"]["id"] == script.id
    assert data["best_time_slots"]
    assert data["scheduled_at"]
    assert data["status"] == "ready"

    listing = api.get("/api/publish/packages", params={"script_id": script.id})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    export = api.get(f"/api/publish/packages/{data['id']}/export")
    assert export.status_code == 200, export.text
    assert export.headers["content-type"] == "application/zip"
    assert "attachment" in export.headers.get("content-disposition", "")

    with zipfile.ZipFile(io.BytesIO(export.content)) as bundle:
        assert set(bundle.namelist()) == {
            "video.mp4",
            "cover.jpg",
            "caption.txt",
            "tags.txt",
            "title.txt",
            "发布说明.md",
        }
        assert bundle.getinfo("video.mp4").file_size > 1000
        assert bundle.getinfo("cover.jpg").file_size > 0
        assert bundle.read("title.txt").decode("utf-8").strip() == "测试脚本"
        assert "先说结论" in bundle.read("caption.txt").decode("utf-8")
        tags = bundle.read("tags.txt").decode("utf-8").strip().splitlines()
        assert tags == ["#AI速递", "#效率提升", "#AI工具"]
        notes = bundle.read("发布说明.md").decode("utf-8")
        assert "工作日 18:00-22:00" in notes
        assert "周末" in notes
        assert "checklist" in notes
        assert "注意事项" in notes


def test_api_reports_bad_parameters_and_missing_rows(api, db):
    assert api.get("/api/videos/jobs/999999").status_code == 404
    assert api.get("/api/videos/jobs/999999/scenes").status_code == 404
    assert api.get("/api/publish/packages/999999/export").status_code == 404
    assert api.post("/api/videos/jobs", json={"script_id": 999999}).status_code == 404
    assert api.post("/api/publish/packages", json={"script_id": 999999}).status_code == 404

    script = _create_script(db)
    rejected = api.post(
        "/api/videos/jobs",
        json={
            "script_id": script.id,
            "model": "MiniMax-H3-Max",
            "resolution": "2K",
            "ratio": "9:16",
        },
    )
    assert rejected.status_code == 400
    assert "2K" in rejected.json()["detail"]


# --- small helpers --------------------------------------------------------------------


def test_scene_status_helpers():
    scenes = _scenes()
    statuses = init_scene_status(scenes)
    assert [item["index"] for item in statuses] == [1, 2, 3]
    assert all(item["status"] == "pending" for item in statuses)
    assert all(item["provider_task_id"] == "" for item in statuses)

    raw = [scene.model_dump() for scene in scenes]

    class _Script:
        scenes = raw

    assert [scene.index for scene in scenes_from_script(_Script())] == [1, 2, 3]


def test_publish_slot_helpers():
    slots = suggest_time_slots("xhs_ai_tech")
    assert any("工作日 18:00-22:00" in slot for slot in slots)
    assert any("周末" in slot for slot in slots)

    # 2026-12-14 is a Monday, so the weekday evening slot applies.
    assert next_publish_at("xhs_ai_tech", now=dt.datetime(2026, 12, 14, 9, 0)) == (
        "2026-12-14 18:00"
    )
    assert next_publish_at("xhs_ai_tech", now=dt.datetime(2026, 12, 14, 21, 0)) == (
        "2026-12-15 18:00"
    )
    # Saturday: the morning slot.
    assert next_publish_at("xhs_ai_tech", now=dt.datetime(2026, 12, 19, 8, 0)) == (
        "2026-12-19 10:00"
    )
    assert slugify("这条 AI 消息，跟你有关系吗？") == "这条-AI-消息，跟你有关系吗？"




def test_composer_geometry_and_caption_placement():
    from app.video.composer import (
        subtitle_font_size,
        subtitle_margin_v,
        target_size,
    )

    assert target_size("9:16", "768P") == (768, 1366)
    assert target_size("9:16", "1080P") == (1080, 1920)
    assert target_size("16:9", "768P") == (1366, 768)
    assert target_size("1:1", "768P") == (768, 768)

    font_size = subtitle_font_size((768, 1366))
    assert 10 <= font_size <= 40
    # The caption has to sit above the band the app covers with its own UI.
    assert subtitle_margin_v((768, 1366)) == 55


def test_composed_video_is_vertical(api, db):
    script = _create_script(db)
    created = api.post("/api/videos/jobs", json={"script_id": script.id})
    detail = _drive(api, created.json()["id"])
    assert detail["status"] == "completed", detail

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=width,height,codec_name:format=duration",
            "-of",
            "default=nw=1",
            detail["output_path"],
        ],
        capture_output=True,
        text=True,
    )
    assert probe.returncode == 0, probe.stderr
    assert "width=768" in probe.stdout
    assert "height=1366" in probe.stdout
    assert "codec_name=h264" in probe.stdout
    # 4 + 5 + 4 seconds of storyboard.
    duration = float(re.search(r"duration=([0-9.]+)", probe.stdout).group(1))
    assert 12.5 <= duration <= 13.5
