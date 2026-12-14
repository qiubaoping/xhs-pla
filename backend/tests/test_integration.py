"""End-to-end test of the whole pipeline through the HTTP API.

This is the contract test: if it passes, the modules actually talk to each other the
way the workbench expects.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.deps import llm_client
from app.db import get_db
from app.llm import MockLLMClient


@pytest.fixture()
def api(db) -> Iterator[TestClient]:
    """A TestClient over the real application with the LLM and media provider stubbed."""
    from app.main import app
    from app.video.provider import FakeMediaProvider, get_provider

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[llm_client] = lambda: MockLLMClient()
    app.dependency_overrides[get_provider] = lambda: FakeMediaProvider()

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()


def _override_db():
    session = next(get_db())
    try:
        yield session
    finally:
        session.close()


def test_full_pipeline(api: TestClient) -> None:
    # --- seed ---------------------------------------------------------------
    seed = api.post("/api/demo/seed")
    assert seed.status_code == 200, seed.text
    assert seed.json()["created"]["hotspots"] >= 1

    # --- hotspots -----------------------------------------------------------
    listing = api.get("/api/hotspots", params={"limit": 20})
    assert listing.status_code == 200, listing.text
    hotspots = listing.json()["items"]
    assert len(hotspots) >= 1
    hotspot = hotspots[0]
    assert hotspot["title"]
    assert hotspot["heat_score"] >= 0

    stats = api.get("/api/hotspots/stats")
    assert stats.status_code == 200
    assert stats.json()["total"] >= 1

    # --- hotspot -> topic ---------------------------------------------------
    selected = api.post(f"/api/hotspots/{hotspot['id']}/select")
    assert selected.status_code == 200, selected.text
    assert "topic_id" in selected.json()

    # --- topics -------------------------------------------------------------
    topics = api.get("/api/topics")
    assert topics.status_code == 200, topics.text
    assert len(topics.json()["items"]) >= 1
    topic_id = topics.json()["items"][0]["id"]
    assert topics.json()["items"][0]["angle"]

    # --- topic -> script ----------------------------------------------------
    generated = api.post(
        "/api/scripts/generate",
        json={
            "topic_id": topic_id,
            "style_profile_id": "xhs_ai_tech",
            "scene_count": 5,
            "target_duration": 45,
        },
    )
    assert generated.status_code == 200, generated.text
    script = generated.json()
    assert script["title"]
    assert script["body"]
    assert 5 <= len(script["tags"]) <= 12
    assert len(script["scenes"]) >= 2
    for scene in script["scenes"]:
        assert 4 <= scene["duration"] <= 15
        assert scene["index"] >= 1
    assert script["scenes"][0]["continuity"]
    assert script["scenes"][0]["visual_prompt"]

    # --- script edit --------------------------------------------------------
    patched = api.patch(
        f"/api/scripts/{script['id']}", json={"title": "改过的标题", "tags": ["AI", "测试"]}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "改过的标题"

    # --- script -> video job ------------------------------------------------
    job = api.post(
        "/api/videos/jobs",
        json={"script_id": script["id"], "model": "MiniMax-H3", "resolution": "768P", "ratio": "9:16"},
    )
    assert job.status_code == 200, job.text
    job_id = job.json()["id"]

    scenes = api.get(f"/api/videos/jobs/{job_id}/scenes")
    assert scenes.status_code == 200, scenes.text
    assert len(scenes.json()["items"]) == len(script["scenes"])

    # --- video job -> publish package ---------------------------------------
    package = api.post("/api/publish/packages", json={"script_id": script["id"]})
    assert package.status_code == 200, package.text
    package_id = package.json()["id"]
    assert package.json()["title"]
    assert package.json()["tags"]

    # --- export -------------------------------------------------------------
    export = api.get(f"/api/publish/packages/{package_id}/export")
    assert export.status_code == 200, export.text
    assert export.headers["content-type"] in ("application/zip", "application/octet-stream")

    with zipfile.ZipFile(io.BytesIO(export.content)) as zf:
        names = set(zf.namelist())
    assert any(n.endswith("caption.txt") for n in names), names
    assert any(n.endswith("tags.txt") for n in names), names
    assert any(n.endswith(".mp4") for n in names), names


def test_style_profiles_are_exposed(api: TestClient) -> None:
    resp = api.get("/api/style-profiles")
    assert resp.status_code == 200
    ids = {p["id"] for p in resp.json()}
    assert {"xhs_ai_tech", "xhs_ai_tool", "xhs_ai_news"} <= ids


def test_health(api: TestClient) -> None:
    resp = api.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
