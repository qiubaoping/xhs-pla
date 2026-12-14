from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HotspotRead(ORMModel):
    id: int
    external_id: str
    title: str
    url: str
    source: str
    source_name: str
    lang: str
    summary: str
    author: str
    published_at: datetime | None
    fetched_at: datetime
    heat_score: float
    trend_score: float
    keywords: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    status: str
    topic_id: int | None


class HotspotList(BaseModel):
    items: list[HotspotRead]
    total: int


class HotspotStats(BaseModel):
    total: int
    by_lang: dict[str, int] = Field(default_factory=dict)
    by_status: dict[str, int] = Field(default_factory=dict)
    by_source: dict[str, int] = Field(default_factory=dict)
    avg_heat_score: float = 0.0


class RefreshResult(BaseModel):
    fetched: int = 0
    created: int = 0
    updated: int = 0
    failed_sources: list[str] = Field(default_factory=list)
    elapsed_seconds: float = 0.0


class HotspotUpdate(BaseModel):
    status: str | None = None


class TopicRead(ORMModel):
    id: int
    hotspot_id: int | None
    title: str
    angle: str
    hook: str
    why_now: str
    audience: str
    keywords: list[str] = Field(default_factory=list)
    heat_score: float
    style_profile_id: str
    status: str
    created_at: datetime
    updated_at: datetime


class TopicList(BaseModel):
    items: list[TopicRead]
    total: int


class TopicUpdate(BaseModel):
    title: str | None = None
    angle: str | None = None
    hook: str | None = None
    why_now: str | None = None
    status: str | None = None


class TopicGenerateRequest(BaseModel):
    hotspot_ids: list[int] = Field(default_factory=list, max_length=50)
    style_profile_id: str = "xhs_ai_tech"
    count: int = 3


class Scene(BaseModel):
    """One storyboard shot. Contract between the content and video modules."""

    index: int
    duration: int = Field(ge=4, le=15)
    narration: str = ""
    on_screen_text: str = ""
    visual_prompt: str = ""
    ambience: str = ""
    sfx: str = ""
    continuity: str = ""
    b_roll_note: str = ""


class ScriptRead(ORMModel):
    id: int
    topic_id: int
    title: str
    body: str
    tags: list[str] = Field(default_factory=list)
    cover_title: str
    cover_subtitle: str
    cover_prompt: str
    scenes: list[Scene] = Field(default_factory=list)
    style_profile_id: str
    target_duration: int
    status: str
    created_at: datetime
    updated_at: datetime


class ScriptDetail(ScriptRead):
    topic: TopicRead | None = None


class ScriptList(BaseModel):
    items: list[ScriptRead]
    total: int


class ScriptGenerateRequest(BaseModel):
    topic_id: int
    style_profile_id: str = "xhs_ai_tech"
    scene_count: int = Field(default=5, ge=2, le=10)
    target_duration: int = Field(default=45, ge=10, le=180)


class ScriptUpdate(BaseModel):
    title: str | None = None
    body: str | None = None
    tags: list[str] | None = None
    cover_title: str | None = None
    cover_subtitle: str | None = None
    cover_prompt: str | None = None
    scenes: list[Scene] | None = None


class VideoJobRead(ORMModel):
    id: int
    script_id: int
    model: str
    resolution: str
    ratio: str
    status: str
    output_path: str
    cover_path: str
    error: str
    created_at: datetime
    updated_at: datetime


class VideoJobDetail(VideoJobRead):
    scene_status: list[dict[str, Any]] = Field(default_factory=list)


class VideoJobList(BaseModel):
    items: list[VideoJobRead]
    total: int


class VideoJobCreate(BaseModel):
    script_id: int
    model: str = "MiniMax-H3"
    resolution: str = "768P"
    ratio: str = "9:16"


class SceneStatus(BaseModel):
    index: int
    duration: int
    status: str
    provider_task_id: str = ""
    video_url: str = ""
    local_path: str = ""
    error: str = ""


class SceneStatusList(BaseModel):
    items: list[SceneStatus]


class PackageRead(ORMModel):
    id: int
    script_id: int
    video_path: str
    cover_path: str
    title: str
    body: str
    tags: list[str] = Field(default_factory=list)
    scheduled_at: str
    best_time_slots: list[str] = Field(default_factory=list)
    status: str
    export_path: str
    created_at: datetime
    updated_at: datetime


class PackageDetail(PackageRead):
    script: ScriptRead | None = None


class PackageList(BaseModel):
    items: list[PackageRead]
    total: int


class PackageCreate(BaseModel):
    script_id: int


class StyleProfileRead(BaseModel):
    id: str
    name: str
    description: str
    persona: str
    audience: str
    title_formulas: list[str] = Field(default_factory=list)
    body_structure: list[str] = Field(default_factory=list)
    tag_strategy: dict[str, Any] = Field(default_factory=dict)
    cover_spec: dict[str, Any] = Field(default_factory=dict)
    visual_style: str = ""
    camera_language: str = ""
    taboo: list[str] = Field(default_factory=list)
    best_time_slots: list[str] = Field(default_factory=list)
    series_ideas: list[str] = Field(default_factory=list)


class HealthRead(BaseModel):
    status: str
    version: str
    llm_backend: str
    video_model: str