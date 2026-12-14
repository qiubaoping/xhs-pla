"""小红书文案规则层。

把「小红书权重规则」固化成可单测的纯函数：LLM 负责给创意，规则由这里兜底，
这样模型偶尔不守规矩时，产出仍然是合规的。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from ..style.profiles import StyleProfile

TITLE_MAX_CHARS = 20
KEYWORD_WINDOW = 10
ON_SCREEN_MAX_CHARS = 12
COVER_TITLE_MIN_CHARS = 3
COVER_TITLE_MAX_CHARS = 7
COVER_SUBTITLE_MAX_CHARS = 16
BODY_MAX_CHARS = 300
CONCLUSION_MAX_CHARS = 25

# 3+5+2：3 个精准核心 + 5 个场景长尾 + 2 个热点话题
TAG_COUNTS: dict[str, int] = {"core": 3, "longtail": 5, "trending": 2}


def tag_counts(profile: StyleProfile | None = None) -> dict[str, int]:
    """标签数量来自风格库的 tag_strategy，默认 3+5+2。"""
    strategy = getattr(profile, "tag_strategy", None) or {}
    counts = dict(TAG_COUNTS)
    for key in counts:
        value = strategy.get(key)
        if isinstance(value, int) and value > 0:
            counts[key] = value
    return counts

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
# profile.taboo 是整句描述，用书名号把具体禁词抠出来
_TABOO_QUOTE_RE = re.compile(r"[『「]([^』」]{1,12})[』」]")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-.][A-Za-z0-9]+)*")
_SPLIT_RE = re.compile(r"[，。！？、；：,.;!?\s（）()「」『』“”\"']+")
# 模型返回的占位文本不能进正文
_PLACEHOLDER_RE = re.compile(r"占位|placeholder|这里写|示例正文|示例文本|TODO|待补充", re.IGNORECASE)

# 失效套话兜底（profile.taboo 里也列了，双保险）
_EXTRA_TABOO: tuple[str, ...] = ("绝绝子", "yyds", "宝子们")

# 常见英文虚词，避免被当成模型/工具名
_STOP_WORDS = {
    "ai", "the", "and", "for", "with", "this", "that", "you", "not", "but",
    "how", "why", "what", "new", "best", "top", "use", "can", "are", "was",
    "one", "two", "out", "all", "its", "has", "had", "get", "got", "make",
}


def has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def banned_words(profile: StyleProfile | None = None) -> list[str]:
    """从风格库的 taboo 里解析出具体禁词。"""
    words = set(_EXTRA_TABOO)
    if profile is not None:
        for entry in profile.taboo:
            for word in _TABOO_QUOTE_RE.findall(entry):
                cleaned = word.strip()
                if cleaned:
                    words.add(cleaned)
    return sorted(words)


def find_taboo(text: str, profile: StyleProfile | None = None) -> list[str]:
    return [w for w in banned_words(profile) if w and w in (text or "")]


def strip_taboo(text: str, profile: StyleProfile | None = None) -> str:
    """删掉失效套话，并顺手收拾空出来的标点。

    只压空格不压换行：正文的行结构（结论 / 要点 / 动作 / 提问）要保留。
    """
    out = text or ""
    for word in banned_words(profile):
        out = out.replace(word, "")
    out = re.sub(r"([，。！？、])\1+", r"\1", out)
    out = re.sub(r"[ \t]+", " ", out)
    out = re.sub(r" *\n *", "\n", out)
    return out.strip()


def looks_like_placeholder(text: str) -> bool:
    return bool(_PLACEHOLDER_RE.search(text or ""))


def extract_tool_names(text: str) -> list[str]:
    """抓出像产品名的英文词（Claude / GPT-4o / Midjourney）。"""
    out: list[str] = []
    for match in _WORD_RE.finditer(text or ""):
        token = match.group(0)
        if len(token) < 2:
            continue
        if token.lower() in _STOP_WORDS:
            continue
        if token not in out:
            out.append(token)
    return out


def extract_keywords(text: str, limit: int = 3) -> list[str]:
    """从一段文本里抽候选关键词。

    中文没有空格可切，这里用启发式：优先英文产品名，其余取标点切分出来的
    2-8 字短片段。只作为兜底，调用方通常会传 LLM 给的关键词。
    """
    out: list[str] = []
    for token in extract_tool_names(text):
        if token not in out:
            out.append(token)
    for seg in _SPLIT_RE.split(text or ""):
        seg = seg.strip()
        if not seg or len(seg) > 8:
            continue
        if not has_cjk(seg) and not seg.isdigit():
            continue
        if seg in out:
            continue
        out.append(seg)
        if len(out) >= limit + len(extract_tool_names(text)):
            break
    return out[:limit]


@dataclass
class TagSet:
    """3+5+2 标签集合。

    顺序即分类顺序：core → longtail → trending，便于 classify_tags 按位置还原。
    """

    core: list[str] = field(default_factory=list)
    longtail: list[str] = field(default_factory=list)
    trending: list[str] = field(default_factory=list)

    @property
    def tags(self) -> list[str]:
        return [*self.core, *self.longtail, *self.trending]

    def as_dict(self) -> dict[str, list[str]]:
        return {"core": list(self.core), "longtail": list(self.longtail), "trending": list(self.trending)}


def normalize_tag(tag: str) -> str:
    out = (tag or "").strip().lstrip("#").strip()
    out = re.sub(r"[\s#，,。、\.！!？?：:；;]+", "", out)
    return out[:20]


def _clean_list(tags: Iterable[str]) -> list[str]:
    out: list[str] = []
    for tag in tags or []:
        norm = normalize_tag(tag)
        if norm and norm not in out:
            out.append(norm)
    return out


def _series_tags(profile: StyleProfile) -> list[str]:
    """把 series_ideas（#AI速递 每日一条…）拆成可直接用的标签。"""
    out: list[str] = []
    for idea in profile.series_ideas:
        if not idea.startswith("#"):
            continue
        head = idea[1:]
        head = re.split(r"[\s，,、|]", head)[0]
        head = normalize_tag(head)
        if head and head not in out:
            out.append(head)
    return out


def _core_defaults(profile: StyleProfile, tool: str) -> list[str]:
    base = [tool, "AI工具", "AI应用", "人工智能", "AI效率"]
    return _clean_list(base)


def _longtail_defaults(profile: StyleProfile, tool: str) -> list[str]:
    base: list[str] = []
    for suffix in ("教程", "用法", "技巧", "实测", "测评", "怎么用"):
        base.append(f"{tool}{suffix}" if tool else f"AI{suffix}")
    base.extend(["AI提效", "职场AI", "AI效率工具", "AI办公", "AI副业"])
    return _clean_list(base)


def _trending_defaults(profile: StyleProfile, tool: str) -> list[str]:
    base = _series_tags(profile)
    base.append(f"{tool}最新动态" if tool else "AI最新动态")
    base.append("AI热点")
    base.append("AI速递")
    return _clean_list(base)


def build_tags(
    profile: StyleProfile,
    *,
    core: Sequence[str] = (),
    longtail: Sequence[str] = (),
    trending: Sequence[str] = (),
    tool: str = "",
) -> TagSet:
    """按 3+5+2 产出 10 个标签。

    核心标签必须含模型/工具名（小红书的精准词入口），所以 tool 会强制进 core。
    """
    tool = normalize_tag(tool)
    counts = tag_counts(profile)
    c = _clean_list(core)
    l = _clean_list(longtail)
    t = _clean_list(trending)

    if tool and tool not in c:
        c = [tool, *c]

    used: set[str] = set()
    core_out = _fill(c, counts["core"], _core_defaults(profile, tool), used)
    longtail_out = _fill(l, counts["longtail"], _longtail_defaults(profile, tool), used)
    trending_out = _fill(t, counts["trending"], _trending_defaults(profile, tool), used)

    return TagSet(core=core_out, longtail=longtail_out, trending=trending_out)


def _fill(primary: list[str], count: int, defaults: list[str], used: set[str]) -> list[str]:
    out: list[str] = []
    for tag in primary:
        if len(out) >= count:
            break
        if tag in used:
            continue
        out.append(tag)
        used.add(tag)
    for tag in defaults:
        if len(out) >= count:
            break
        if tag in used:
            continue
        out.append(tag)
        used.add(tag)
    return out


def classify_tags(
    tags: Sequence[str],
    profile: StyleProfile | None = None,
) -> dict[str, list[str]]:
    """按位置还原 3+5+2 分类（build_tags 保证的输出顺序）。"""
    flat = list(tags)
    counts = tag_counts(profile)
    core_end = counts["core"]
    longtail_end = core_end + counts["longtail"]
    return {
        "core": flat[:core_end],
        "longtail": flat[core_end:longtail_end],
        "trending": flat[longtail_end:],
    }


def validate_title(
    title: str,
    keywords: Iterable[str] = (),
    profile: StyleProfile | None = None,
) -> list[str]:
    """标题校验：小红书标题 20 字上限 + 前 10 字必须含核心关键词。"""
    text = (title or "").strip()
    issues: list[str] = []
    if not text:
        return ["标题为空"]
    if len(text) > TITLE_MAX_CHARS:
        issues.append(f"标题超过 {TITLE_MAX_CHARS} 字（当前 {len(text)} 字）")
    kws = [k for k in keywords if k]
    if kws and not any(k in text[:KEYWORD_WINDOW] for k in kws):
        issues.append(f"标题前 {KEYWORD_WINDOW} 字未包含核心关键词：{'、'.join(kws[:3])}")
    bad = find_taboo(text, profile)
    if bad:
        issues.append(f"标题包含失效套话：{'、'.join(bad)}")
    return issues


def _trim_title(text: str, limit: int = TITLE_MAX_CHARS) -> str:
    """截到字数上限，尽量在标点处断开，避免半句话。"""
    if len(text) <= limit:
        return text.strip()
    cut = text[:limit]
    for mark in ("，", "。", "、", "？", "！", "：", "｜", "·"):
        position = cut.rfind(mark)
        if position >= limit // 2:
            return cut[:position].strip()
    return cut.strip()


def fix_title(
    title: str,
    keywords: Iterable[str] = (),
    profile: StyleProfile | None = None,
) -> str:
    """修标题：清套话 → 把核心关键词挪进前 10 字 → 截到 20 字。"""
    text = strip_taboo(title or "", profile)
    kws = [k for k in keywords if k]
    if kws:
        in_window = any(k in text[:KEYWORD_WINDOW] for k in kws)
        if not in_window:
            moved = next((k for k in kws if k in text), kws[0])
            text = text.replace(moved, "", 1).strip()
            text = f"{moved}：{text}" if text else moved
    return _trim_title(text)


def build_title(
    profile: StyleProfile,
    event: str,
    keywords: Iterable[str] = (),
    *,
    conclusion: str = "",
    action: str = "",
    number: int = 3,
    index: int = 0,
) -> str:
    """从 profile.title_formulas 选一条公式并填变量，再过一遍校验。"""
    formulas = profile.title_formulas or ["{事件}，跟你有什么关系？"]
    formula = formulas[index % len(formulas)]
    kws = [k for k in keywords if k]
    values = {
        "事件": event or "这条 AI 新闻",
        "数字": str(number),
        "结论": conclusion or "值不值得跟",
        "动作": action or "盲目跟风",
        "工具": kws[0] if kws else "AI",
        "场景": "职场",
        "任务": "提效",
    }
    text = formula
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    text = re.sub(r"\s+", " ", text).strip()
    return fix_title(text, kws, profile)


def assemble_body(
    *,
    conclusion: str,
    context: str = "",
    points: Sequence[str] = (),
    action: str = "",
    question: str = "",
) -> str:
    """按 body_structure 的行结构拼正文：结论 → 背景 → 要点 → 动作 → 具体问题。"""
    lines: list[str] = []
    for item in [conclusion, context, *points, action, question]:
        text = (item or "").strip()
        if text:
            lines.append(text)
    return "\n".join(lines)


def validate_body(body: str, profile: StyleProfile | None = None) -> list[str]:
    """正文校验：首行结论、结尾具体问题、必须给出明确动作、不得有套话。"""
    text = body or ""
    lines = [line for line in text.splitlines() if line.strip()]
    issues: list[str] = []
    if not lines:
        return ["正文为空"]
    if len(lines[0]) > CONCLUSION_MAX_CHARS:
        issues.append(f"正文第 1 行结论过长（{len(lines[0])} 字，应 <= {CONCLUSION_MAX_CHARS}）")
    if not lines[-1].rstrip().endswith(("？", "?")):
        issues.append("正文最后一行必须是引导评论的具体问题")
    if not any(k in text for k in ("收藏", "试试", "评论", "留言", "转发", "保存", "试一次")):
        issues.append("正文缺少明确动作（收藏 / 试试 / 评论）")
    if len(text) > BODY_MAX_CHARS:
        issues.append(f"正文超过 {BODY_MAX_CHARS} 字（当前 {len(text)} 字）")
    bad = find_taboo(text, profile)
    if bad:
        issues.append(f"正文包含失效套话：{'、'.join(bad)}")
    return issues
