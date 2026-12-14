from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Hotspot(Base):
    """A single AI hotspot pulled from a feed or API source."""

    __tablename__ = "hotspots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(512))
    url: Mapped[str] = mapped_column(String(1024), default="")
    source: Mapped[str] = mapped_column(String(64), index=True)
    source_name: Mapped[str] = mapped_column(String(128), default="")
    lang: Mapped[str] = mapped_column(String(8), index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(128), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    heat_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    trend_score: Mapped[float] = mapped_column(Float, default=0.0)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)
    # Plain back-reference column, not a ForeignKey: topics already own a FK to hotspots,
    # and adding the reverse FK would create a circular constraint SQLAlchemy cannot resolve.
    topic_id: Mapped[int | None] = mapped_column(Integer, default=None)

    topic: Mapped[Topic | None] = relationship(
        "Topic",
        primaryjoin="Topic.id == foreign(Hotspot.topic_id)",
        foreign_keys="Hotspot.topic_id",
        uselist=False,
        viewonly=True,
        overlaps="hotspot",
    )


class Topic(Base):
    """An editorial angle on a hotspot: the thing we actually decided to talk about."""

    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hotspot_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("hotspots.id"), default=None)
    title: Mapped[str] = mapped_column(String(512))
    angle: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    why_now: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    heat_score: Mapped[float] = mapped_column(Float, default=0.0)
    style_profile_id: Mapped[str] = mapped_column(String(64), default="xhs_ai_tech")
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    hotspot: Mapped[Hotspot | None] = relationship(
        "Hotspot", foreign_keys="Topic.hotspot_id", uselist=False, overlaps="topic"
    )
    scripts: Mapped[list[Script]] = relationship(back_populates="topic", cascade="all, delete-orphan")


class Script(Base):
    """A finished script: caption copy plus the storyboard that drives video generation."""

    __tablename__ = "scripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(Integer, ForeignKey("topics.id"), index=True)
    title: Mapped[str] = mapped_column(String(512))
    body: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    cover_title: Mapped[str] = mapped_column(String(256), default="")
    cover_subtitle: Mapped[str] = mapped_column(String(256), default="")
    cover_prompt: Mapped[str] = mapped_column(Text, default="")
    scenes: Mapped[list] = mapped_column(JSON, default=list)
    style_profile_id: Mapped[str] = mapped_column(String(64), default="xhs_ai_tech")
    target_duration: Mapped[int] = mapped_column(Integer, default=45)
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    topic: Mapped[Topic] = relationship(back_populates="scripts")
    video_jobs: Mapped[list[VideoJob]] = relationship(back_populates="script", cascade="all, delete-orphan")


class VideoJob(Base):
    """One render run: submits every scene to the video provider and tracks each shot."""

    __tablename__ = "video_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(Integer, ForeignKey("scripts.id"), index=True)
    model: Mapped[str] = mapped_column(String(32), default="MiniMax-H3")
    resolution: Mapped[str] = mapped_column(String(16), default="768P")
    ratio: Mapped[str] = mapped_column(String(16), default="9:16")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    scene_status: Mapped[list] = mapped_column(JSON, default=list)
    output_path: Mapped[str] = mapped_column(String(1024), default="")
    cover_path: Mapped[str] = mapped_column(String(1024), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    script: Mapped[Script] = relationship(back_populates="video_jobs")


class PublishPackage(Base):
    """The exportable bundle a human uploads to Xiaohongshu by hand."""

    __tablename__ = "publish_packages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(Integer, ForeignKey("scripts.id"), index=True)
    video_path: Mapped[str] = mapped_column(String(1024), default="")
    cover_path: Mapped[str] = mapped_column(String(1024), default="")
    title: Mapped[str] = mapped_column(String(512), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    scheduled_at: Mapped[str] = mapped_column(String(32), default="")
    best_time_slots: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="ready", index=True)
    export_path: Mapped[str] = mapped_column(String(1024), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)