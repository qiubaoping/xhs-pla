"""Heat scoring for hotspots.

The score has to be explainable: an editor asking "why is this ranked first" should
get four numbers back, not a black box. The four components are freshness, source
trust, audience engagement and AI relevance, and the weights between them are
documented where they are applied.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from .fetcher import RawItem
from .sources import Source

# Freshness is worth the most because a stale AI story is worthless on Xiaohongshu;
# the window that still matters is roughly 48 hours.
FRESHNESS_WEIGHT = 0.35
SOURCE_WEIGHT = 0.20
ENGAGEMENT_WEIGHT = 0.25
RELEVANCE_WEIGHT = 0.20

FRESHNESS_HALF_LIFE_HOURS = 18.0
MAX_ENGAGEMENT = 2000.0

_AI_TERMS = {
    "ai", "a.i", "llm", "gpt", "chatgpt", "openai", "anthropic", "claude", "gemini",
    "deepmind", "llama", "mistral", "deepseek", "qwen", "sora", "midjourney",
    "agent", "agentic", "copilot", "cursor", "diffusion", "multimodal", "rag",
    "mcp", "reasoning", "model", "models", "人工智能", "大模型", "模型", "智能体",
    "多模态", "生成式", "机器学习", "深度学习", "开源", "算力", "推理", "aigc",
    "提示词", "文生图", "文生视频",
}


def freshness_score(published_at: datetime | None, now: datetime | None = None) -> float:
    """Exponential decay over a half-life of roughly 18 hours."""
    if published_at is None:
        return 0.35
    now = now or datetime.now(timezone.utc)
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (now - published_at).total_seconds() / 3600.0)
    return math.exp(-age_hours / FRESHNESS_HALF_LIFE_HOURS)


def engagement_score(extra: dict | None) -> float:
    """Normalize the engagement signal a source exposes, if any.

    Hacker News gives points and comments, GitHub gives stars. They are different
    scales, so both are squashed into 0-1 before weighting.
    """
    if not extra:
        return 0.25
    points = extra.get("points")
    if points is not None:
        return min(1.0, float(points) / 500.0)
    stars = extra.get("stars")
    if stars is not None:
        return min(1.0, float(stars) / 2000.0)
    return 0.25


_ASCII_TERM_RE = {
    term: re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])")
    for term in _AI_TERMS
    if term.isascii()
}


def _contains_term(lowered: str, term: str) -> bool:
    """Match ASCII terms on word boundaries.

    A plain substring test for "ai" also matches "said", "email" and "detail",
    which silently pulled non-AI stories into the pool.
    """
    if term.isascii():
        return bool(_ASCII_TERM_RE[term].search(lowered))
    return term in lowered


def relevance_score(text: str) -> float:
    """How strongly the item is about AI at all."""
    if not text:
        return 0.0
    lowered = text.lower()
    hits = sum(1 for term in _AI_TERMS if _contains_term(lowered, term))
    return min(1.0, hits / 3.0)


def score_item(
    source: Source,
    item: RawItem,
    *,
    source_weight: float | None = None,
    now: datetime | None = None,
) -> tuple[float, float, dict[str, float]]:
    """Return (heat_score, trend_score, breakdown) for one feed entry.

    The breakdown is kept so the workbench can explain a ranking instead of
    presenting a number the editor has to trust blindly.
    """
    weight = source_weight if source_weight is not None else source.weight
    freshness = freshness_score(item.published_at, now)
    authority = min(1.0, weight / 10.0)
    engagement = engagement_score(item.extra)
    relevance = relevance_score(f"{item.title} {item.summary}")

    heat = 100.0 * (
        FRESHNESS_WEIGHT * freshness
        + SOURCE_WEIGHT * authority
        + ENGAGEMENT_WEIGHT * engagement
        + RELEVANCE_WEIGHT * relevance
    )

    # Trend rewards items that are both fresh and already generating engagement:
    # those are the ones about to peak rather than ones that already peaked.
    trend = 100.0 * (0.6 * freshness * (0.4 + 0.6 * engagement) + 0.4 * relevance)

    breakdown = {
        "freshness": round(freshness, 4),
        "authority": round(authority, 4),
        "engagement": round(engagement, 4),
        "relevance": round(relevance, 4),
    }
    return round(heat, 2), round(trend, 2), breakdown
