# 分镜层：脚本 → List[Scene]。
#
# Scene 是 content 与 video 的唯一交接面（见 docs/ARCHITECTURE.md），所以这一层的
# 硬约束来自模型能力而不是审美：
#
# - 单镜 4-15 秒（MiniMax-H3 的硬边界），总时长贴近 target_duration；
# - continuity 是角色一致性锚点：第 1 镜定义主角，第 N 镜显式写「延续第 N-1 镜的 XX」；
# - narration 是中文口播稿，一个镜头最多 2 句，直接写进 H3 prompt 的 <d>[Chinese]</d>。
#
# 语言分工：画面描述写英文（MiniMax 官方要求 prompt 段落用英文，只保留台词与
# 屏幕文字的原语言），口播、屏幕大字、环境音、剪辑备注写中文（运营看得懂）。

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from ..llm import LLMClient, get_llm
from ..schemas import Scene
from ..style.profiles import StyleProfile, get_profile
from . import load_template
from .caption import strip_taboo
from .slots import has_action as _has_action
from .slots import is_action_line as _is_action_line
from .slots import is_question_line as _is_question_line
from .slots import split_body_slots

log = logging.getLogger(__name__)

MIN_SHOT_SECONDS = 4
MAX_SHOT_SECONDS = 15
ON_SCREEN_MAX_CHARS = 12
DURATION_TOLERANCE = 0.1
MAX_NARRATION_SENTENCES = 2

# 场景角色：钩子 → 背景 → 要点 → 结尾行动镜
ROLE_HOOK = "hook"
ROLE_CONTEXT = "context"
ROLE_POINT = "point"
ROLE_CTA = "cta"

# 旁白镜：b_roll_note 里出现这些词就按画外音处理（唇形保持闭合）
VOICEOVER_MARKERS = ("旁白", "画外音", "voiceover", "voice over")

@dataclass(frozen=True)
class Protagonist:
    """主角锚点。

    zh 写进 continuity（运营看得懂），en / short_en / speaker 写进 H3 prompt
    （模型要认得出人物身份、性别和声音质感）。三套描述必须指向同一个人。
    """

    zh: str
    en: str
    short_en: str
    speaker: str
    pronoun: str
    subject: str
    possessive: str


PROTAGONISTS: tuple[Protagonist, ...] = (
    Protagonist(
        zh=(
            "28 岁女性（外形：黑色短发；服装：米白色针织衫；"
            "道具：笔记本电脑与马克杯；环境：浅色办公桌 + 暖色台灯）"
        ),
        en=(
            "a woman in her late twenties with short black hair and a beige knit sweater, "
            "seated at a light desk lit by a warm desk lamp"
        ),
        short_en="the woman in the beige knit sweater",
        speaker="A young woman in her late twenties with short black hair and a beige knit sweater",
        pronoun="Her",
        subject="She",
        possessive="her",
    ),
    Protagonist(
        zh=(
            "30 岁男性（外形：寸头微胡茬；服装：深色衬衫；"
            "道具：手机与笔记本；环境：玻璃办公室 + 午后侧光）"
        ),
        en=(
            "a man around thirty in a dark button-up shirt, standing in a glass-walled office "
            "lit by late-afternoon side light"
        ),
        short_en="the man in the dark button-up shirt",
        speaker="A man around thirty in a dark button-up shirt",
        pronoun="His",
        subject="He",
        possessive="his",
    ),
    Protagonist(
        zh=(
            "26 岁女性（外形：高马尾；服装：灰色卫衣；"
            "道具：贴纸便签；环境：白色书桌 + 冷白光）"
        ),
        en=(
            "a woman in her mid twenties with a high ponytail and a grey hoodie, "
            "at a white desk under cool daylight"
        ),
        short_en="the woman with the high ponytail",
        speaker="A young woman in her mid twenties with a high ponytail and a grey hoodie",
        pronoun="Her",
        subject="She",
        possessive="her",
    ),
    Protagonist(
        zh=(
            "35 岁男性（外形：寸头；服装：黑色夹克；"
            "道具：双屏工作站；环境：冷色调工位 + 屏幕蓝光）"
        ),
        en=(
            "a man in his mid thirties with a buzz cut and a black jacket, "
            "at a cool-toned workstation lit by screen glow"
        ),
        short_en="the man in the black jacket",
        speaker="A man in his mid thirties with a buzz cut and a black jacket",
        pronoun="His",
        subject="He",
        possessive="his",
    ),
)

# 环境音 / 音效：中文写进 Scene（运营看得懂），英文写进 H3 prompt（模型要听）。
AMBIENCE_CATALOGUE: tuple[tuple[str, str], ...] = (
    ("安静的室内环境音，远处轻微键盘敲击声", "quiet indoor room tone with faint keyboard typing in the distance"),
    ("室内环境音，纸张翻动声", "indoor room tone with light paper rustling"),
    ("室内环境音渐弱", "indoor room tone fading almost to silence"),
    ("书写声，笔尖划过纸面", "soft pen strokes on paper"),
    ("轻微的街道环境音，车流被隔音窗削弱", "muffled street ambience behind closed windows"),
    ("室内环境音", "steady indoor room tone"),
)

SFX_CATALOGUE: tuple[tuple[str, str], ...] = (
    ("一声轻提示音", "a single soft notification chime"),
    ("轻微的结束提示音", "a faint closing notification chime"),
    ("界面切换的轻点击声", "a light interface tap"),
    ("", "no distinct sound effect"),
)

# 运镜用 MiniMax 官方词汇，且写成完整句子（官方 guide 要求 type + amplitude + speed）
CAMERA_SENTENCES: tuple[str, ...] = (
    "Static Shot, then Push In with small amplitude at slow speed toward the subject.",
    "Tracking Shot following the subject across the desk.",
    "Arc Shot around the subject on a curved path.",
    "Tilt Up from the desk to the subject's face.",
    "Pull Out with small amplitude at slow speed to a medium shot.",
    "Pan Right with small amplitude at slow speed.",
    "Zoom In slowly onto the screen text.",
    "Pedestal Up with slow speed to a slightly higher angle.",
    "POV shot of the screen as the subject sees it.",
    "Pan Left with small amplitude at slow speed.",
    "Roll Clockwise with small amplitude around the subject.",
)

# 每个风格库对应的英文画面基调（MiniMax prompt 段落必须英文）
STYLE_EN: dict[str, str] = {
    "xhs_ai_tech": (
        "Clean tech aesthetic, dark background with one saturated accent color, "
        "soft controlled key light"
    ),
    "xhs_ai_tool": (
        "Light interface screencast look, a small on-camera window in the corner, "
        "even daylight, minimal props"
    ),
    "xhs_ai_news": (
        "News-desk look, fast-cut rhythm, high contrast, bold on-screen graphics, "
        "hard directional lighting"
    ),
}
DEFAULT_STYLE_EN = "Clean editorial tech look, soft controlled lighting, shallow depth of field"

# 每个角色的构图与动作（英文），让每镜的视觉信息不重样
FRAMING_EN_BY_ROLE: dict[str, str] = {
    ROLE_HOOK: "Tight close-up",
    ROLE_CONTEXT: "Medium shot",
    ROLE_POINT: "Close-up",
    ROLE_CTA: "Medium close-up",
}

FRAMING_EN_ROTATION: tuple[str, ...] = (
    "Close-up",
    "Overhead shot of the desk",
    "Side close-up",
    "Over-the-shoulder close-up",
    "Screen close-up",
)

ACTION_EN_BY_ROLE: dict[str, str] = {
    ROLE_HOOK: "{subject} lifts {possessive} eyes to the camera with one hand above the keyboard",
    ROLE_CONTEXT: "{subject} turns toward the screen and gestures between two columns of information",
    ROLE_POINT: "{subject} points at the key number on the laptop screen",
    ROLE_CTA: "{subject} faces the camera and raises {possessive} hand toward the save button",
}

ON_SCREEN_BY_ROLE: dict[str, str] = {
    ROLE_HOOK: "先说结论",
    ROLE_CONTEXT: "为什么是现在",
    ROLE_POINT: "关键一点",
    ROLE_CTA: "收藏起来",
}

# 要点镜的屏幕大字轮换，别每镜都写同一句
ON_SCREEN_POINT_ROTATION: tuple[str, ...] = (
    "关键一点",
    "别踩这个坑",
    "换个做法",
    "重点在这",
    "先看这条",
)

B_ROLL_BY_ROLE: dict[str, str] = {
    ROLE_HOOK: "开场钩子，节奏要快，3 秒内必须给出画面信息",
    ROLE_CONTEXT: "背景交代，旁白推进，画面切到细节",
    ROLE_POINT: "信息密度段，一镜只讲一个点",
    ROLE_CTA: "结尾行动镜，必须口播互动问题",
}


@dataclass
class StoryboardDraft:
    """分镜草稿：scenes 之外的附带信息（给 API 层用）。"""

    scenes: list[Scene] = field(default_factory=list)
    total_duration: int = 0
    issues: list[str] = field(default_factory=list)


def _field(obj: Any, name: str, default: Any = "") -> Any:
    """兼容 dataclass / ORM 对象 / dict 三种输入。"""
    if obj is None:
        return default
    if isinstance(obj, dict):
        value = obj.get(name, default)
    else:
        value = getattr(obj, name, default)
    return default if value is None else value


def allocate_durations(scene_count: int, target_duration: int) -> list[int]:
    """把总时长摊到每一镜，保证单镜落在 [4, 15] 且总时长贴近目标。

    目标时长本身不可行时（例如 2 镜凑 45 秒），先贴可行区间再告警，
    不在这里偷偷造出违反 H3 边界的镜头时长。
    """
    if scene_count <= 0:
        return []
    count = int(scene_count)
    target = int(target_duration)
    feasible_low = count * MIN_SHOT_SECONDS
    feasible_high = count * MAX_SHOT_SECONDS
    if target < feasible_low or target > feasible_high:
        clamped = max(feasible_low, min(feasible_high, target))
        log.warning(
            "目标时长 %ss 与 %s 镜不兼容（可行区间 %ss-%ss），按 %ss 分配",
            target,
            count,
            feasible_low,
            feasible_high,
            clamped,
        )
        target = clamped
    base, remainder = divmod(target, count)
    return [base + (1 if i < remainder else 0) for i in range(count)]


def _roles(scene_count: int) -> list[str]:
    """镜头角色序列：开头钩子、结尾行动镜固定，中间按数量铺背景与要点。"""
    if scene_count <= 0:
        return []
    if scene_count == 1:
        return [ROLE_CTA]
    middle = scene_count - 2
    roles = [ROLE_HOOK]
    if middle <= 1:
        roles.append(ROLE_POINT)
    else:
        roles.append(ROLE_CONTEXT)
        roles.extend([ROLE_POINT] * (middle - 1))
    roles.append(ROLE_CTA)
    return roles


def _pick_protagonist(seed_text: str) -> Protagonist:
    """按标题稳定地选一个主角：同一条脚本每次生成的分镜保持一致。"""
    digest = hashlib.sha1((seed_text or "xhs-pla").encode("utf-8")).digest()
    return PROTAGONISTS[digest[0] % len(PROTAGONISTS)]


def _sentences(text: str) -> list[str]:
    """按中文句末标点切句。"""
    parts = re.split(r"(?<=[。！？!?])\s*", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def _trim_narration(text: str, max_sentences: int = MAX_NARRATION_SENTENCES) -> str:
    """一个镜头最多 2 句口播。"""
    parts = _sentences(text)
    if not parts:
        return ""
    return "".join(parts[:max_sentences])


def _on_screen(text: str, fallback: str) -> str:
    """屏幕大字 ≤ 12 字。"""
    candidate = re.sub(r"\s+", "", (text or "").strip())
    if not candidate:
        candidate = fallback
    return candidate[:ON_SCREEN_MAX_CHARS]


def _visual_prompt(
    profile: StyleProfile,
    protagonist: Protagonist,
    role: str,
    index: int,
    camera: str,
) -> str:
    """按 风格 + 构图 + 主体 + 场景 + 动作 + 运镜 组织英文画面描述。

    英文是 MiniMax prompt 段落的要求；主体身份靠第一镜的完整锚点，
    后续镜头用「同一个主体」避免重新描述导致换人。
    """
    style = STYLE_EN.get(profile.id, DEFAULT_STYLE_EN)
    framing = FRAMING_EN_BY_ROLE.get(role, "Medium shot")
    if role == ROLE_POINT:
        framing = FRAMING_EN_ROTATION[(index - 1) % len(FRAMING_EN_ROTATION)]
    if index == 1:
        subject = protagonist.en
    else:
        subject = f"the same subject, {protagonist.short_en}, in the same outfit and setting"
    action = ACTION_EN_BY_ROLE.get(role, ACTION_EN_BY_ROLE[ROLE_POINT]).format(
        subject=protagonist.subject, possessive=protagonist.possessive
    )
    # " | " 分隔视觉基调与镜头本体：H3 prompt 里基调只在第 1 镜说一次
    return f"{style} | {framing} of {subject}. {action}. {camera}"


def _continuity(index: int, protagonist: Protagonist, role: str) -> str:
    """第 1 镜定义主角，后续每镜显式写「延续第 N 镜的 XX」。"""
    if index == 1:
        return f"固定主角：{protagonist.zh}"
    anchor = "主角外貌、服装、道具与环境"
    if role == ROLE_CTA:
        anchor = "主角外貌、服装与光线"
    elif role == ROLE_POINT:
        anchor = "主角外貌、服装与屏幕内容"
    return f"延续第 {index - 1} 镜的{anchor}"


def _is_voiceover(b_roll_note: str) -> bool:
    low = (b_roll_note or "").lower()
    return any(marker.lower() in low for marker in VOICEOVER_MARKERS)


def _pick_visual(raw: dict[str, Any], composed: str) -> str:
    """LLM 给了足够具体且是英文的画面描述就用它的，否则用规则拼的。

    MiniMax 的 prompt 段落必须英文，所以中文的画面描述直接丢掉。
    """
    candidate = str(raw.get("visual_prompt") or "").strip()
    if len(candidate) < 20 or re.search(r"[\u4e00-\u9fff]", candidate):
        return composed
    has_camera = any(
        token in candidate
        for token in (
            "Zoom In",
            "Zoom Out",
            "Push In",
            "Pull Out",
            "Pan Left",
            "Pan Right",
            "Tracking Shot",
            "Static Shot",
            "Arc Shot",
            "Tilt Up",
            "Tilt Down",
            "Pedestal Up",
            "Pedestal Down",
            "POV",
            "Roll Clockwise",
        )
    )
    return candidate if has_camera else composed


def _llm_scenes(
    client: LLMClient,
    profile: StyleProfile,
    *,
    title: str,
    body_lines: Sequence[str],
    scene_count: int,
    protagonist: Protagonist,
) -> list[dict[str, Any]]:
    """让 LLM 补视觉细节；失败不影响出片，回落到规则拼装。"""
    system = load_template(
        "storyboard.md",
        preamble=profile.prompt_preamble,
        persona=profile.persona,
        visual_style=profile.visual_style,
        camera_language=profile.camera_language,
        protagonist=protagonist.zh,
        title=title,
        body_lines="\n".join(f"- {line}" for line in body_lines),
        scene_count=str(scene_count),
    )
    user = (
        "mock_kind=scene\n"
        f"脚本标题：{title}\n"
        f"镜头数：{scene_count}\n"
        "请给出每个镜头的画面细节（构图、运镜、屏幕文字、环境音、音效、剪辑备注），JSON 返回。"
    )
    try:
        raw = client.chat_json(system, user, temperature=0.6)
    except Exception as exc:  # LLM 抖动不能拖垮分镜
        log.warning("分镜 LLM 失败，使用规则兜底：%s", exc)
        return []
    scenes = raw.get("scenes") if isinstance(raw, dict) else None
    if not isinstance(scenes, list):
        return []
    return [s for s in scenes if isinstance(s, dict)]


def _narration_for(
    role: str,
    slots: dict[str, Any],
    raw: dict[str, Any],
    point_ordinal: int,
) -> str:
    """口播稿优先用正文结构拆出来的句子，LLM 的口播只作补充。"""
    conclusion = str(slots.get("conclusion") or "")
    context = str(slots.get("context") or "")
    points = [str(p) for p in (slots.get("points") or []) if str(p).strip()]
    action = str(slots.get("action") or "")
    question = str(slots.get("question") or "")

    if role == ROLE_HOOK:
        text = conclusion
    elif role == ROLE_CONTEXT:
        text = context
    elif role == ROLE_POINT:
        slot = points[point_ordinal] if point_ordinal < len(points) else ""
        text = slot
    else:
        text = "".join(part for part in (action, question) if part)

    text = _trim_narration(text)
    if not text:
        text = _trim_narration(str(raw.get("narration") or ""))
    if not text:
        text = "这条消息，跟你手头的事直接相关。"
    if role == ROLE_CTA:
        text = _ensure_cta(text, question)
    return strip_taboo(text)


def _ensure_cta(text: str, question: str) -> str:
    """结尾镜必须给出明确动作 + 一个具体问题。

    顺序很关键：先给正文腾出句子配额，再拼 CTA。反过来做的话，
    _trim_narration 会把刚拼上的 CTA 当成多余句子裁掉——而这恰恰是
    结尾镜唯一不能丢的东西。
    """
    has_action = _has_action(text)
    has_question = text.rstrip().endswith(("？", "?"))

    extra = (0 if has_action else 1) + (0 if has_question else 1)
    parts = [_trim_narration(text, max_sentences=max(1, MAX_NARRATION_SENTENCES - extra))]
    if not has_action:
        parts.append("先收藏起来，真要用的时候再翻出来。")
    if not has_question:
        parts.append(question or "你现在最想拿它替掉手头哪一步？")
    return "".join(parts)


def _slots_from_body(body: str) -> dict[str, Any]:
    """Read a caption back into its structural slots (see content/slots.py)."""
    return dict(split_body_slots(body))



def build_storyboard(
    script: Any,
    profile: StyleProfile | None = None,
    *,
    scene_count: int = 5,
    target_duration: int = 45,
    llm: LLMClient | None = None,
    raw_scenes: Sequence[dict[str, Any]] | None = None,
    slots: dict[str, Any] | None = None,
) -> StoryboardDraft:
    """脚本 → 分镜。

    ``script`` 可以是 ScriptDraft、DB 里的 Script 行或 dict；
    ``slots`` 来自 scriptwriter 的正文拆解，缺省时从正文反推。
    """
    profile = profile or get_profile(_field(script, "style_profile_id", None))
    client = llm or get_llm()

    title = str(_field(script, "title", "") or "")
    body = str(_field(script, "body", "") or "")
    resolved_slots = dict(slots or {}) or _slots_from_body(body)
    body_lines = [line for line in body.splitlines() if line.strip()]

    sources = [s for s in (raw_scenes or []) if isinstance(s, dict)]
    if not sources:
        sources = _llm_scenes(
            client,
            profile,
            title=title,
            body_lines=body_lines,
            scene_count=scene_count,
            protagonist=_pick_protagonist(title),
        )

    durations = allocate_durations(scene_count, target_duration)
    roles = _roles(scene_count)
    protagonist = _pick_protagonist(title)

    scenes: list[Scene] = []
    issues: list[str] = []
    point_ordinal = 0
    for offset, role in enumerate(roles):
        index = offset + 1
        raw = sources[offset] if offset < len(sources) else {}
        camera = CAMERA_SENTENCES[(offset * 3) % len(CAMERA_SENTENCES)]
        if role == ROLE_HOOK:
            camera = CAMERA_SENTENCES[0]
        elif role == ROLE_CTA:
            camera = CAMERA_SENTENCES[7]
        composed = _visual_prompt(profile, protagonist, role, index, camera)
        b_roll = str(raw.get("b_roll_note") or B_ROLL_BY_ROLE.get(role, ""))
        if role == ROLE_CONTEXT and not _is_voiceover(b_roll):
            b_roll = f"旁白推进，{b_roll}" if b_roll else "旁白推进"
        narration = _narration_for(role, resolved_slots, raw, point_ordinal)
        # 屏幕大字跟角色对齐（必须跟这一镜讲的东西一致），LLM 的文案只作兜底
        preferred = ON_SCREEN_BY_ROLE.get(role, "")
        if role == ROLE_POINT:
            preferred = ON_SCREEN_POINT_ROTATION[point_ordinal % len(ON_SCREEN_POINT_ROTATION)]
        on_screen = _on_screen(preferred, str(raw.get("on_screen_text") or ""))
        ambience = str(raw.get("ambience") or "")
        if not ambience:
            ambience = AMBIENCE_CATALOGUE[(offset + 1) % len(AMBIENCE_CATALOGUE)][0]
        sfx = str(raw.get("sfx") or "")
        scene = Scene(
            index=index,
            duration=durations[offset],
            narration=narration,
            on_screen_text=on_screen,
            visual_prompt=_pick_visual(raw, composed),
            ambience=ambience,
            sfx=sfx,
            continuity=_continuity(index, protagonist, role),
            b_roll_note=b_roll,
        )
        scenes.append(scene)
        if role == ROLE_POINT:
            point_ordinal += 1

    total = sum(scene.duration for scene in scenes)
    if target_duration and abs(total - target_duration) > target_duration * DURATION_TOLERANCE:
        issues.append(
            f"分镜总时长 {total}s 与目标 {target_duration}s 偏差超过 "
            f"{int(DURATION_TOLERANCE * 100)}%（受单镜 4-15s 边界限制）"
        )
    if scenes and not any(word in scenes[-1].narration for word in ("收藏", "评论", "留言")):
        issues.append("结尾镜缺少引导收藏/评论的行动")

    log.info("分镜完成：%s 镜，总时长 %ss（目标 %ss）", len(scenes), total, target_duration)
    return StoryboardDraft(scenes=scenes, total_duration=total, issues=issues)
