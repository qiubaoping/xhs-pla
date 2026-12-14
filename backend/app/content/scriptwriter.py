"""脚本层：选题 → 标题 / 正文 / 标签 / 封面文案。

标题、标签、正文结构都按风格库执行；LLM 只提供创意素材，规则由 caption 层兜底。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from ..llm import LLMClient, get_llm
from ..style.profiles import StyleProfile, get_profile
from . import load_template
from .caption import (
    TagSet,
    build_tags,
    build_title,
    extract_tool_names,
    looks_like_placeholder,
    strip_taboo,
    validate_body,
    validate_title,
)

log = logging.getLogger(__name__)

DEFAULT_CORE_TAGS = ("AI", "AI工具", "人工智能")
DEFAULT_LONGTAIL_TAGS = ("AI教程", "AI提效", "职场AI", "AI效率", "AI办公")
DEFAULT_TRENDING_TAGS = ("AI热点", "AI速递")


@dataclass
class ScriptDraft:
    title: str
    body: str
    tags: TagSet
    cover_title: str
    cover_subtitle: str
    cover_prompt: str
    raw_scenes: list[dict[str, Any]] = field(default_factory=list)
    title_issues: list[str] = field(default_factory=list)
    body_issues: list[str] = field(default_factory=list)
    # 正文拆成的结构槽位：结论 / 背景 / 要点 / 动作 / 提问，分镜层直接拿来配音
    slots: dict[str, Any] = field(default_factory=dict)


def write_script(
    topic: Any,
    profile: StyleProfile | None = None,
    *,
    scene_count: int = 5,
    target_duration: int = 45,
    llm: LLMClient | None = None,
) -> ScriptDraft:
    """选题 → 脚本草稿。"""
    profile = profile or get_profile(getattr(topic, "style_profile_id", None))
    client = llm or get_llm()

    topic_title = str(getattr(topic, "title", "") or "")
    topic_keywords = [str(k).strip() for k in (getattr(topic, "keywords", []) or []) if str(k).strip()]
    hook = str(getattr(topic, "hook", "") or "")
    angle = str(getattr(topic, "angle", "") or "")
    why_now = str(getattr(topic, "why_now", "") or "")
    audience = str(getattr(topic, "audience", "") or profile.audience)

    system = load_template(
        "script_writing.md",
        preamble=profile.prompt_preamble,
        persona=profile.persona,
        audience=audience,
        hook=hook,
        angle=angle,
        why_now=why_now,
        body_structure="\n".join(f"- {line}" for line in profile.body_structure),
        title_formulas="\n".join(f"- {t}" for t in profile.title_formulas),
        taboo="；".join(profile.taboo),
        topic_title=topic_title,
    )
    user = (
        "mock_kind=script\n"
        f"选题：{topic_title}\n角度：{angle}\n钩子：{hook}\n"
        f"请产出标题、正文、标签、封面文案，标签按 3+5+2 规则，JSON 返回。"
    )
    try:
        raw = client.chat_json(system, user, temperature=0.7)
    except Exception as exc:
        log.warning("脚本 LLM 失败，使用本地兜底：%s", exc)
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    tool = _pick_tool(topic_title, hook, angle, topic_keywords, raw)
    keywords = _merge_keywords(topic_keywords, raw, topic_title, tool)

    title, title_issues = _resolve_title(raw, profile, topic_title, keywords, tool)
    body, body_issues, slots = _resolve_body(
        raw, profile, topic, hook, angle, why_now, keywords, tool
    )
    tags = _resolve_tags(profile, raw, keywords, tool, audience)
    cover_title, cover_subtitle, cover_prompt = _resolve_cover(
        profile,
        topic_title,
        hook,
        cover_title=_raw_str(raw, "cover_title"),
        cover_subtitle=_raw_str(raw, "cover_subtitle"),
        tool=tool,
        keywords=keywords,
    )

    raw_scenes = [s for s in (raw.get("scenes") or []) if isinstance(s, dict)]

    if title_issues:
        log.info("标题经过修正：%s", "；".join(title_issues))
    if body_issues:
        log.info("正文经过修正：%s", "；".join(body_issues))

    return ScriptDraft(
        title=title,
        body=body,
        tags=tags,
        cover_title=cover_title,
        cover_subtitle=cover_subtitle,
        cover_prompt=cover_prompt,
        raw_scenes=raw_scenes,
        title_issues=title_issues,
        body_issues=body_issues,
        slots=slots,
    )


def _raw_str(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    return value.strip() if isinstance(value, str) else ""


# JSON 字段名不是产品名，别把 "title" 之类的 key 当成工具/模型名
_GENERIC_WORDS = {
    "title",
    "body",
    "tags",
    "cover",
    "scenes",
    "index",
    "duration",
    "narration",
    "keywords",
    "angle",
    "hook",
    "why_now",
    "audience",
    "cover_title",
    "cover_subtitle",
    "cover_prompt",
    "result",
    "echo",
    "on_screen_text",
    "visual_prompt",
    "ambience",
    "sfx",
    "continuity",
    "b_roll_note",
}


def _pick_tool(*sources: Any) -> str:
    for source in sources:
        if isinstance(source, dict):
            # 只看模型输出的文本字段，别把 JSON 的 key 当成工具名
            source = " ".join(
                str(value) for value in source.values() if isinstance(value, str)
            )
        if isinstance(source, (list, tuple)):
            source = " ".join(str(s) for s in source)
        names = [
            name
            for name in extract_tool_names(str(source or ""))
            if name.lower() not in _GENERIC_WORDS
        ]
        if names:
            return names[0]
    return ""


def _merge_keywords(
    topic_keywords: Sequence[str],
    raw: dict[str, Any],
    topic_title: str,
    tool: str,
) -> list[str]:
    out: list[str] = []
    for kw in list(topic_keywords) + [str(k) for k in (raw.get("keywords") or [])]:
        kw = str(kw).strip()
        if kw and kw not in out:
            out.append(kw)
    if tool and tool not in out:
        out.insert(0, tool)
    if not out:
        out = ["AI", "效率", "工具"]
    return out[:6]


def _resolve_title(
    raw: dict[str, Any],
    profile: StyleProfile,
    topic_title: str,
    keywords: Sequence[str],
    tool: str,
) -> tuple[str, list[str]]:
    candidate = _raw_str(raw, "title")
    issues = validate_title(candidate, keywords, profile)
    if not issues:
        return candidate, []
    # 模型标题不合格：优先用风格公式重建，再兜底成合规标题
    rebuilt = build_title(profile, topic_title, keywords)
    rebuilt_issues = validate_title(rebuilt, keywords, profile)
    if rebuilt_issues:
        log.warning("重建标题仍不合规：%s", rebuilt_issues)
    return rebuilt, issues


def _resolve_body(
    raw: dict[str, Any],
    profile: StyleProfile,
    topic: Any,
    hook: str,
    angle: str,
    why_now: str,
    keywords: Sequence[str],
    tool: str,
) -> tuple[str, list[str], dict[str, Any]]:
    from .caption import assemble_body
    from .slots import is_action_line, is_question_line, split_question_and_action

    lines = [
        line.strip()
        for line in _raw_str(raw, "body").splitlines()
        if line.strip() and not looks_like_placeholder(line)
    ]
    kw = keywords[0] if keywords else "AI"

    # 先把「具体问题」和「明确动作」从正文里摘出来，别把它们混进要点。
    # 结尾可能有连续多行问句，全部归入 question；行动句必须是纯陈述句，
    # 否则「你已经在用哪一类AI工具？评论区说说。」会把真正的行动句挤成要点。
    question_lines: list[str] = []
    action = ""
    while lines and is_question_line(lines[-1]):
        line = lines.pop()
        question_part, action_part = split_question_and_action(line)
        if action_part and is_action_line(action_part):
            action = action_part
        question_lines.insert(0, question_part or line)
    question = "".join(question_lines)

    # A plain statement asking the reader to do something beats the invitation
    # fragment pulled out of a mixed question line.
    for line in reversed(lines):
        if is_action_line(line) and not is_question_line(line):
            action = line
            lines.remove(line)
            break
    if not action:
        for line in reversed(lines):
            if is_action_line(line):
                action = line
                lines.remove(line)
                break

    conclusion = hook or (lines[0] if lines else f"{kw}这条，跟你有关。")
    conclusion = _trim_line(conclusion, 25)
    context = why_now or (lines[1] if len(lines) > 1 else "")
    points = [line for line in lines[2:] if len(line) <= 60][:3]
    if not points:
        points = _derive_points(angle, audience_of(profile), kw)
    if not action:
        action = "先收藏，等你真要动手那天再翻出来照着做。"
    if not question:
        question = f"你现在最想拿{kw}替掉手头哪一步？"
    body = assemble_body(
        conclusion=conclusion,
        context=context,
        points=points,
        action=action,
        question=question,
    )
    body = strip_taboo(body, profile)
    issues = validate_body(body, profile)
    if issues:
        body, issues = _repair_body(body, profile, conclusion, context, points, action, question)
    slots = {
        "conclusion": conclusion,
        "context": context,
        "points": list(points),
        "action": action,
        "question": question,
    }
    return body, issues, slots


def _trim_line(text: str, limit: int) -> str:
    """超长时优先在标点处断开，避免半句话。"""
    clean = (text or "").strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit]
    for mark in ("，", "。", "、", "：", "；", "！", "？"):
        position = cut.rfind(mark)
        if position >= limit // 2:
            return cut[:position].strip()
    return cut.strip()


def audience_of(profile: StyleProfile) -> str:
    return profile.audience or "职场人"


def _derive_points(angle: str, audience: str, kw: str) -> list[str]:
    point1 = angle.strip() or f"这条的重点不在{keyword_or(kw)}本身，在它改变了什么。"
    point2 = f"对{audience.split('，')[0]}来说，先改这一处就够，别一次性全换。"
    point3 = f"还没实测的先别当结论，拿自己手上的一件小事试一次。"
    return [point1, point2, point3]


def keyword_or(kw: str) -> str:
    return kw or "AI"


def _repair_body(
    body: str,
    profile: StyleProfile,
    conclusion: str,
    context: str,
    points: Sequence[str],
    action: str,
    question: str,
) -> tuple[str, list[str]]:
    from .caption import assemble_body

    issues = validate_body(body, profile)
    if len(body) > 300:
        trimmed = points[:2]
        body = assemble_body(
            conclusion=conclusion,
            context=context,
            points=trimmed,
            action=action,
            question=question,
        )
        body = strip_taboo(body, profile)
        issues = validate_body(body, profile)
    return body, issues


def _resolve_tags(
    profile: StyleProfile,
    raw: dict[str, Any],
    keywords: Sequence[str],
    tool: str,
    audience: str,
) -> TagSet:
    raw_tags = [str(t) for t in (raw.get("tags") or []) if str(t).strip()]
    kw = keywords[0] if keywords else "AI"
    core = [t for t in raw_tags if t][:3]
    if not core:
        core = list(DEFAULT_CORE_TAGS)
    if tool and tool not in core:
        core = [tool, *core]
    longtail = [t for t in raw_tags if t and t not in core][:5]
    if not longtail:
        longtail = list(DEFAULT_LONGTAIL_TAGS)
    trending = [t for t in raw_tags if t and t not in core and t not in longtail][:2]
    if not trending:
        trending = list(DEFAULT_TRENDING_TAGS)
    return build_tags(profile, core=core, longtail=longtail, trending=trending, tool=tool)


def _resolve_cover(
    profile: StyleProfile,
    topic_title: str,
    hook: str,
    *,
    cover_title: str,
    cover_subtitle: str,
    tool: str,
    keywords: Sequence[str],
) -> tuple[str, str, str]:
    spec = profile.cover_spec or {}
    title = _cover_title(cover_title, topic_title, tool, keywords)
    subtitle = _cover_subtitle(cover_subtitle, hook, keywords)
    ratio = str(spec.get("ratio", "3:4"))
    structure = str(spec.get("structure", "上 1/3 主标题；中 1/3 副标题；下 1/3 留白"))
    prompt = (
        f"竖版 {ratio} 封面；{structure}；"
        f"主标题大字「{title}」，副标题「{subtitle}」；"
        f"{profile.visual_style}；文字识别度优先，背景干净，不堆装饰元素。"
    )
    return title, subtitle, prompt


def _cover_title(raw: str, topic_title: str, tool: str, keywords: Sequence[str]) -> str:
    from .caption import COVER_TITLE_MAX_CHARS, COVER_TITLE_MIN_CHARS

    candidates = [raw, re.split(r"[：:，,。?？!！]", topic_title)[0], tool]
    candidates.extend(str(k) for k in keywords[:2])
    for cand in candidates:
        text = re.sub(r"\s+", "", str(cand or "")).strip("「」《》\"'")
        if not text:
            continue
        if COVER_TITLE_MIN_CHARS <= len(text) <= COVER_TITLE_MAX_CHARS:
            return text
    fallback = re.sub(r"\s+", "", tool or "") or "AI速递"
    if len(fallback) < COVER_TITLE_MIN_CHARS:
        fallback = (fallback + "速递")[:COVER_TITLE_MIN_CHARS]
    return fallback[:COVER_TITLE_MAX_CHARS]


def _cover_subtitle(raw: str, hook: str, keywords: Sequence[str]) -> str:
    from .caption import COVER_SUBTITLE_MAX_CHARS

    kw = str(keywords[0]) if keywords else "AI"
    for cand in [raw, hook, f"{kw}怎么落地"]:
        text = re.sub(r"\s+", "", str(cand or "")).strip("「」《》\"'")
        if text:
            return text[:COVER_SUBTITLE_MAX_CHARS]
    return "值得跟"
