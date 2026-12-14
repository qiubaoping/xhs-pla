"""选题层：热点 → Topic（角度 / 钩子 / 为什么是现在）。

热点本身只是素材，真正决定「这条要不要做」的是它跟账号人设的匹配度。
所以这里先按 热度 + 风格适配 + 是否已有脚本 打分重排，再让 LLM 写角度。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from ..llm import LLMClient, get_llm
from ..style.profiles import StyleProfile, get_profile
from . import load_template
from .caption import extract_keywords, strip_taboo

log = logging.getLogger(__name__)

# 权重：热度是入场券，风格适配决定能不能做，已有脚本则降权避免重复
HEAT_WEIGHT = 0.5
STYLE_WEIGHT = 0.3
FRESH_WEIGHT = 0.2
SCRIPTED_PENALTY = 0.25

_AUDIENCE_STOPWORDS = ("的", "人", "者", "想要", "但", "怕", "不想")


@dataclass
class ScoredHotspot:
    hotspot: Any
    score: float
    heat: float
    style_fit: float
    has_script: bool
    reason: str = ""


@dataclass
class TopicDraft:
    hotspot_id: int | None
    title: str
    angle: str
    hook: str
    why_now: str
    audience: str
    keywords: list[str] = field(default_factory=list)
    heat_score: float = 0.0
    score: float = 0.0
    reason: str = ""


def _heat_norm(hotspot: Any) -> float:
    return max(0.0, min(1.0, float(getattr(hotspot, "heat_score", 0.0) or 0.0) / 100.0))


def _style_fit(hotspot: Any, profile: StyleProfile) -> float:
    """热点词与账号人设/栏目的重合度。"""
    blob = " ".join(
        [
            str(getattr(hotspot, "title", "") or ""),
            str(getattr(hotspot, "summary", "") or ""),
            " ".join(getattr(hotspot, "keywords", []) or []),
            " ".join(getattr(hotspot, "tags", []) or []),
        ]
    ).lower()
    anchors = [
        profile.audience,
        profile.name,
        profile.description,
        *profile.series_ideas,
        *profile.title_formulas,
    ]
    hits = 0
    for anchor in anchors:
        for token in _tokens(str(anchor)):
            if token and token in blob:
                hits += 1
                break
    return min(1.0, hits / 3.0)


def _tokens(text: str) -> list[str]:
    """粗切：英文词整取，中文按 2-4 字窗口取片段。"""
    out = [t.lower() for t in str(text).split() if len(t) >= 2]
    cjk = "".join(ch for ch in str(text) if "\u4e00" <= ch <= "\u9fff")
    for size in (4, 3, 2):
        for i in range(0, max(0, len(cjk) - size + 1)):
            out.append(cjk[i : i + size])
    return out


def _freshness(hotspot: Any) -> float:
    """热度之外的时效加成：有发布时间且不算太旧的给一点分。"""
    published = getattr(hotspot, "published_at", None)
    if published is None:
        return 0.3
    try:
        age_days = (datetime.now(timezone.utc).replace(tzinfo=None) - published).days
    except Exception:  # pragma: no cover - 时间类型异常不应影响选题
        return 0.3
    if age_days <= 1:
        return 1.0
    if age_days <= 3:
        return 0.7
    if age_days <= 7:
        return 0.4
    return 0.15


def score_hotspots(
    hotspots: Sequence[Any],
    profile: StyleProfile,
    *,
    scripted_hotspot_ids: Iterable[int] = (),
) -> list[ScoredHotspot]:
    """热度重排：热度 + 风格适配 + 时效，并给每一档写清楚排序理由。"""
    scripted = {int(i) for i in scripted_hotspot_ids or ()}
    scored: list[ScoredHotspot] = []
    for hotspot in hotspots:
        heat = _heat_norm(hotspot)
        fit = _style_fit(hotspot, profile)
        fresh = _freshness(hotspot)
        hid = getattr(hotspot, "id", None)
        has_script = hid is not None and int(hid) in scripted
        score = HEAT_WEIGHT * heat + STYLE_WEIGHT * fit + FRESH_WEIGHT * fresh
        if has_script:
            score -= SCRIPTED_PENALTY
        parts = [
            f"热度 {getattr(hotspot, 'heat_score', 0.0):.0f}",
            f"风格适配 {'高' if fit >= 0.6 else ('中' if fit >= 0.3 else '低')}",
            f"时效 {'强' if fresh >= 0.7 else ('中' if fresh >= 0.4 else '弱')}",
        ]
        if has_script:
            parts.append("已有脚本，降权")
        scored.append(
            ScoredHotspot(
                hotspot=hotspot,
                score=round(score, 4),
                heat=heat,
                style_fit=round(fit, 4),
                has_script=has_script,
                reason="｜".join(parts),
            )
        )
    scored.sort(key=lambda s: s.score, reverse=True)
    return scored


def _hotspot_block(hotspot: Any) -> str:
    keywords = "、".join(getattr(hotspot, "keywords", []) or [])
    return (
        f"- id={getattr(hotspot, 'id', '')} 标题：{getattr(hotspot, 'title', '')}\n"
        f"  摘要：{(getattr(hotspot, 'summary', '') or '')[:120]}\n"
        f"  关键词：{keywords}\n"
        f"  热度：{getattr(hotspot, 'heat_score', 0.0)}"
    )


def _fallback_draft(hotspot: Any, profile: StyleProfile) -> dict[str, Any]:
    """LLM 返回结构不完整时的兜底：至少给出可用的角度与钩子。"""
    title = str(getattr(hotspot, "title", "") or "这条 AI 热点")
    hook_tpl = profile.hook_templates[0] if profile.hook_templates else "这条和你手头的事直接相关。"
    return {
        "title": title,
        "angle": f"不复述新闻本身，讲它对{_short_audience(profile)}的实际影响。",
        "hook": hook_tpl,
        "why_now": "热度正在爬升，现在入场还有窗口期。",
        "audience": profile.audience,
        "keywords": extract_keywords(title, 3),
        "heat_score": float(getattr(hotspot, "heat_score", 0.0) or 0.0),
    }


def _short_audience(profile: StyleProfile) -> str:
    audience = profile.audience or "职场人"
    for stop in _AUDIENCE_STOPWORDS:
        audience = audience.replace(stop, "")
    return audience.strip() or "职场人"


def select_topics(
    hotspots: Sequence[Any],
    profile: StyleProfile | None = None,
    count: int = 3,
    *,
    llm: LLMClient | None = None,
    scripted_hotspot_ids: Iterable[int] = (),
) -> list[TopicDraft]:
    """热点 → 选题列表。"""
    profile = profile or get_profile(None)
    client = llm or get_llm()
    scored = score_hotspots(hotspots, profile, scripted_hotspot_ids=scripted_hotspot_ids)
    drafts: list[TopicDraft] = []
    for item in scored[: max(0, count)]:
        draft = _draft_for(item, profile, client)
        drafts.append(draft)
        log.info("选题 #%s「%s」得分 %.3f｜%s", draft.hotspot_id, draft.title, draft.score, draft.reason)
    return drafts


def _draft_for(item: ScoredHotspot, profile: StyleProfile, client: LLMClient) -> TopicDraft:
    hotspot = item.hotspot
    system = load_template(
        "topic_selection.md",
        preamble=profile.prompt_preamble,
        persona=profile.persona,
        audience=profile.audience,
        hook_templates="\n".join(f"- {t}" for t in profile.hook_templates),
        title_formulas="\n".join(f"- {t}" for t in profile.title_formulas),
        taboo="；".join(profile.taboo),
        hotspot_block=_hotspot_block(hotspot),
    )
    user = (
        f"mock_kind=topic\n"
        f"请为下面这个热点产出 1 个小红书选题（JSON）：\n{_hotspot_block(hotspot)}"
    )
    try:
        raw = client.chat_json(system, user, temperature=0.6)
    except Exception as exc:
        log.warning("选题 LLM 失败，改用兜底：%s", exc)
        raw = {}

    data = dict(_fallback_draft(hotspot, profile))
    if isinstance(raw, dict):
        for key in ("title", "angle", "hook", "why_now", "audience"):
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                data[key] = value.strip()
        if isinstance(raw.get("keywords"), list) and raw["keywords"]:
            data["keywords"] = [str(k).strip() for k in raw["keywords"] if str(k).strip()]
        try:
            data["heat_score"] = float(raw.get("heat_score", data["heat_score"]))
        except (TypeError, ValueError):
            pass

    title = strip_taboo(str(data["title"]), profile)
    keywords = [k for k in data.get("keywords", []) if k][:5]
    if not keywords:
        keywords = extract_keywords(f"{title} {getattr(hotspot, 'title', '')}", 3)
    heat = float(getattr(hotspot, "heat_score", 0.0) or 0.0)
    return TopicDraft(
        hotspot_id=getattr(hotspot, "id", None),
        title=title,
        angle=str(data["angle"]),
        hook=str(data["hook"]),
        why_now=str(data["why_now"]),
        audience=str(data["audience"]),
        keywords=keywords,
        heat_score=heat,
        score=item.score,
        reason=item.reason,
    )
