# 分镜 → MiniMax-H3 官方格式 prompt。
#
# 官方结构（MiniMax Video Prompt Writing Guide）:
#
#     integrated_multimodal_description: [Shot 1] ... [Shot 2] At 00:03.500, ...
#     overall_soundscape: ...
#     non_diegetic_music: ...
#
# 硬规则（都在 validate_prompt 里检查）:
# - [Shot 1] 必须是 integrated_multimodal_description: 之后的第一个 token，之后的镜头
#   用 [Shot N] At MM:SS.mmm, 且剪辑时间严格递增；
# - 时长和画幅不写成散文，用剪辑时间与构图表达；
# - 台词写成 <d>[Chinese] 台词原文。</d>，原文不改写、不翻译，保留标点；
# - 旁白用 "says in an off-screen voiceover"，并紧接着说明嘴唇保持闭合；
# - 屏幕可见文字用英文双引号包住；
# - overall_soundscape 与 non_diegetic_music 用英文；
# - I2VA（首帧图生视频）在正文前加两行对齐指令 + 一个空行；
# - H3 / H3-Max 不超过 7000 字符，Hailuo-2.3 不超过 3000 字符，超了自动压缩且不截断台词。

from __future__ import annotations

import logging
import re
from typing import Any, Sequence

from ..schemas import Scene
from .storyboard import (
    AMBIENCE_CATALOGUE,
    PROTAGONISTS,
    SFX_CATALOGUE,
    Protagonist,
)

log = logging.getLogger(__name__)

# 各模型 prompt 长度上限（与 app/video/provider.py 的 ModelSpec 对齐）
MAX_CHARS_BY_MODEL: dict[str, int] = {
    "MiniMax-H3": 7000,
    "MiniMax-H3-Max": 7000,
    "MiniMax-Hailuo-2.3": 3000,
    "MiniMax-Hailuo-2.3-Max": 3000,
}

MODEL_ALIASES: dict[str, str] = {
    "h3": "MiniMax-H3",
    "h3-max": "MiniMax-H3-Max",
    "hailuo-2.3": "MiniMax-Hailuo-2.3",
    "hailuo2.3": "MiniMax-Hailuo-2.3",
}

FIELDS: tuple[str, ...] = (
    "integrated_multimodal_description",
    "overall_soundscape",
    "non_diegetic_music",
)

I2VA_ALIGNMENT_LINE = (
    "For the target video, at 0.00 seconds into the target video, "
    "<Picture 1> (from [Shot 1]) is fully referenced."
)

DEFAULT_MUSIC_EN = (
    "A minimal electronic bed with soft synth pulses at a slow tempo, mixed low under the voice. "
    "The score is audience-only and fades out at the end."
)

# 散文里禁止出现的时长/画幅写法
_RATIO_RE = re.compile(r"(?<![d.])(?:9:16|16:9|4:3|3:4|1:1|21:9)(?![d.])")
_DURATION_EN_RE = re.compile(r"\b\d+\s*[- ]?seconds?\b", re.IGNORECASE)
_DURATION_CN_RE = re.compile(r"\d+\s*秒(?:钟)?(?:的)?(?:视频|片段|短片|片子)")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_CUT_RE = re.compile(r"\[Shot (\d+)\] At (\d{2}):(\d{2})\.(\d{3}),")
_SHOT_TAG_RE = re.compile(r"\[Shot (\d+)\]")
_DIALOGUE_RE = re.compile(r"<d>(.*?)</d>", re.DOTALL)


def _normalize_model(model: str | None) -> str:
    key = (model or "MiniMax-H3").strip()
    return MODEL_ALIASES.get(key.lower(), key)


def max_prompt_chars(model: str = "MiniMax-H3") -> int:
    """模型允许的最大 prompt 字符数。"""
    return MAX_CHARS_BY_MODEL.get(_normalize_model(model), 7000)


def _scene_dict(scene: Any) -> dict[str, Any]:
    """Scene / dict 统一成 dict。"""
    if isinstance(scene, dict):
        return dict(scene)
    if isinstance(scene, Scene):
        return scene.model_dump()
    return {
        name: getattr(scene, name)
        for name in (
            "index",
            "duration",
            "narration",
            "on_screen_text",
            "visual_prompt",
            "ambience",
            "sfx",
            "continuity",
            "b_roll_note",
        )
        if hasattr(scene, name)
    }


def _sanitize_visual(text: str) -> str:
    """去掉画幅与时长的散文写法，只保留画面信息。"""
    out = text or ""
    out = _RATIO_RE.sub("", out)
    out = _DURATION_EN_RE.sub("", out)
    out = _DURATION_CN_RE.sub("", out)
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"\s+([,.])", r"\1", out)
    out = re.sub(r"\.{2,}", ".", out)
    return out.strip().strip(",").strip()


def _split_style_and_body(visual: str) -> tuple[str, str]:
    """分镜里的画面描述用 " | " 分隔视觉基调与镜头本体。"""
    if "|" in visual:
        style, _, body = visual.partition("|")
        return style.strip(), body.strip()
    return "", visual.strip()


def _ambience_en(text: str) -> str:
    for zh, en in AMBIENCE_CATALOGUE:
        if zh and zh in (text or ""):
            return en
    return "quiet indoor room tone matching the scene"


def _sfx_en(text: str) -> str:
    for zh, en in SFX_CATALOGUE:
        if zh and zh in (text or ""):
            return en
    return ""


def _find_protagonist(scenes: Sequence[dict[str, Any]]) -> Protagonist | None:
    """用中文锚点反查主角，保证 prompt 里的说话人描述与 continuity 一致。

    锚点只写在第 1 镜上，所以要扫全部镜头：单镜 prompt 也必须认得出同一个人。
    """
    for scene in scenes:
        continuity = str(scene.get("continuity") or "")
        for protagonist in PROTAGONISTS:
            if protagonist.zh and protagonist.zh in continuity:
                return protagonist
    return None


def _format_timestamp(seconds: float) -> str:
    """剪辑时间戳：MM:SS.mmm。"""
    total_ms = int(round(max(0.0, seconds) * 1000))
    minutes, remainder = divmod(total_ms, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{minutes:02d}:{secs:02d}.{millis:03d}"


def _is_voiceover(scene: dict[str, Any]) -> bool:
    note = str(scene.get("b_roll_note") or "").lower()
    return any(marker in note for marker in ("旁白", "画外音", "voiceover", "voice over"))


def _dialogue_clause(
    scene: dict[str, Any],
    *,
    protagonist: Protagonist | None,
    first_appearance: bool,
) -> str:
    """台词子句：说话人固定 (S1)，原文一字不改。"""
    narration = str(scene.get("narration") or "").strip()
    if not narration:
        return ""
    speaker = protagonist.speaker if protagonist else "The on-screen speaker"
    pronoun = protagonist.pronoun if protagonist else "The speaker's"
    voiceover = _is_voiceover(scene)

    if voiceover:
        if first_appearance:
            label = f"{speaker} (S1) says in an off-screen voiceover: "
        else:
            label = "(S1) says in an off-screen voiceover: "
        return (
            f"{label}<d>[Chinese] {narration}</d> "
            "The speaker's lips remain closed throughout this shot."
        )

    if first_appearance:
        label = (
            f"{speaker} (S1), on screen, with a calm mid-range voice, says: "
        )
    else:
        label = "(S1), the same on-screen speaker, says: "
    return f"{label}<d>[Chinese] {narration}</d> {pronoun} lips move in sync with the dialogue."


def _onscreen_clause(scene: dict[str, Any]) -> str:
    text = str(scene.get("on_screen_text") or "").strip()
    if not text:
        return ""
    return f'On-screen text "{text}".'


# 镜头本体的开头是构图词（Medium shot / Close-up ...），跟在 "cuts to" 后面要小写
FRAMING_HEADS: tuple[str, ...] = (
    "tight close-up",
    "medium shot",
    "close-up",
    "side close-up",
    "over-the-shoulder close-up",
    "screen close-up",
    "overhead shot",
)


def _lowercase_framing(body: str) -> str:
    head = body.split(" ", 1)[0].lower()
    if body.lower().startswith(FRAMING_HEADS) or head in {
        item.split(" ")[0] for item in FRAMING_HEADS
    }:
        return body[0].lower() + body[1:]
    return body


def _shot_clause(
    scene: dict[str, Any],
    *,
    index: int,
    start_seconds: float,
    protagonist: Protagonist | None,
    first_appearance: bool,
    compact: bool,
) -> str:
    """单个镜头的文本。"""
    visual = _sanitize_visual(str(scene.get("visual_prompt") or ""))
    style, body = _split_style_and_body(visual)
    if not body:
        body = "the same subject in the same setting"

    if index == 1:
        head = f"{style}. " if style else ""
        text = f"[Shot 1] {head}{body}"
    else:
        text = (
            f"[Shot {index}] At {_format_timestamp(start_seconds)}, "
            f"the camera cuts to {_lowercase_framing(body)}"
        )

    parts = [text]
    onscreen = _onscreen_clause(scene)
    if onscreen:
        parts.append(onscreen)
    dialogue = _dialogue_clause(
        scene, protagonist=protagonist, first_appearance=first_appearance
    )
    if dialogue:
        parts.append(dialogue)
    return " ".join(parts)


def _soundscape(scene: dict[str, Any], *, compact: bool) -> str:
    """环境音段落：氛围 + 物理音 + 非语言人声，1-4 句英文。"""
    sentences: list[str] = []
    ambience = _ambience_en(str(scene.get("ambience") or ""))
    if ambience:
        sentences.append(ambience.rstrip(".") + ".")
    sfx = _sfx_en(str(scene.get("sfx") or ""))
    if sfx and not compact:
        sentences.append(sfx.rstrip(".") + ".")
    sentences.append(
        "Light breathing and fabric rustle from the subject, no other intelligible speech."
    )
    return " ".join(sentences)


def _render(
    shots: Sequence[dict[str, Any]],
    *,
    model: str,
    image_reference: bool,
    compact: bool,
) -> str:
    """把镜头列表渲染成官方三字段 prompt。"""
    protagonist = _find_protagonist(shots)
    clauses: list[str] = []
    start = 0.0
    for offset, scene in enumerate(shots):
        index = offset + 1
        clauses.append(
            _shot_clause(
                scene,
                index=index,
                start_seconds=start,
                protagonist=protagonist,
                first_appearance=(index == 1),
                compact=compact,
            )
        )
        try:
            start += int(scene.get("duration") or 0)
        except (TypeError, ValueError):
            start += 0

    description = " ".join(clause for clause in clauses if clause)
    soundscape = _soundscape(shots[0] if shots else {}, compact=compact)
    music = DEFAULT_MUSIC_EN

    body = (
        f"integrated_multimodal_description: {description}\n"
        f"overall_soundscape: {soundscape}\n"
        f"non_diegetic_music: {music}"
    )
    if image_reference:
        return f"I2VA:\n{I2VA_ALIGNMENT_LINE}\n\n{body}"
    return body


def _resolve_shots(
    scene: Any,
    scenes: Sequence[Any] | None,
    include_following: bool,
) -> list[dict[str, Any]]:
    """确定 prompt 覆盖哪些镜头。

    默认只渲染目标镜头（逐镜出片场景：一镜一条 prompt）；
    include_following=True 时渲染从目标镜头到分镜结尾的整段（一次生成多镜）。
    """
    target = _scene_dict(scene)
    normalized = [_scene_dict(item) for item in (scenes or [])]
    if not normalized:
        return [target]
    position: int | None = None
    for offset, item in enumerate(normalized):
        if item.get("index") == target.get("index"):
            position = offset
            break
    if position is None:
        return [target]
    if not include_following:
        return [normalized[position]]
    return normalized[position:]


def _split_header(text: str) -> tuple[str, str]:
    if text.startswith("I2VA:"):
        head, _, body = text.partition("\n\n")
        return head + "\n\n", body
    return "", text


def _split_fields(body: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in body.split("\n"):
        for name in FIELDS:
            if line.startswith(name + ":"):
                result[name] = line[len(name) + 1 :].strip()
    return result


def _units(description: str) -> list[tuple[str, bool]]:
    """把描述切成句子，台词块保持原子（压缩时不允许被切开）。"""
    units: list[tuple[str, bool]] = []
    for part in re.split(r"(<d>.*?</d>)", description, flags=re.DOTALL):
        if not part:
            continue
        if part.startswith("<d>"):
            units.append((part.strip(), True))
            continue
        for sentence in re.split(r"(?<=\.)\s+", part):
            text = sentence.strip()
            if text:
                units.append((text, False))
    return units


def _shrink(text: str, limit: int) -> str:
    """超限时逐句裁掉非台词描述，台词一字不动。"""
    header, body = _split_header(text)
    fields = _split_fields(body)
    description = fields.get("integrated_multimodal_description", "")
    if not description:
        return text

    units = _units(description)
    while units:
        rebuilt = " ".join(unit for unit, _ in units)
        candidate = _rebuild(header, fields, rebuilt)
        if len(candidate) <= limit:
            return candidate
        droppable = None
        for offset in range(len(units) - 1, 0, -1):
            if not units[offset][1]:
                droppable = offset
                break
        if droppable is None:
            break
        units = units[:droppable] + units[droppable + 1 :]

    rebuilt = " ".join(unit for unit, _ in units)
    candidate = _rebuild(header, fields, rebuilt)
    if len(candidate) <= limit:
        return candidate
    raise ValueError(
        f"prompt 长度 {len(candidate)} 超过上限 {limit} 字符，且台词部分无法再压缩"
    )


def _rebuild(header: str, fields: dict[str, str], description: str) -> str:
    body = (
        f"integrated_multimodal_description: {description}\n"
        f"overall_soundscape: {fields.get('overall_soundscape', '')}\n"
        f"non_diegetic_music: {fields.get('non_diegetic_music', '')}"
    )
    return f"{header}{body}"


def build_h3_prompt(
    scene: Any,
    scenes: Sequence[Any] | None = None,
    *,
    model: str = "MiniMax-H3",
    image_reference: bool = False,
    include_following: bool = False,
) -> str:
    """分镜 → MiniMax-H3 官方格式 prompt。

    ``scene`` 是要生成的目标镜头，``scenes`` 是整条分镜（用于查角色锚点）。
    默认只渲染目标镜头——本项目是「每镜独立提交、最后拼接」，所以一镜一条 prompt；
    要把整条分镜一次出片，用 ``include_following=True`` 或 ``build_segment_prompt()``。
    ``image_reference=True`` 时输出 I2VA（首帧图生视频）格式。
    """
    shots = _resolve_shots(scene, scenes, include_following)
    text = _render(shots, model=model, image_reference=image_reference, compact=False)
    limit = max_prompt_chars(model)
    if len(text) <= limit:
        return text

    log.info(
        "prompt 长度 %s 超过 %s 上限 %s，开始压缩",
        len(text),
        model,
        limit,
    )
    text = _render(shots, model=model, image_reference=image_reference, compact=True)
    if len(text) <= limit:
        return text

    kept = list(shots)
    while len(kept) > 1:
        kept = kept[:-1]
        text = _render(kept, model=model, image_reference=image_reference, compact=True)
        if len(text) <= limit:
            log.info("压缩后保留 %s 个镜头，prompt 长度 %s", len(kept), len(text))
            return text

    text = _shrink(text, limit)
    log.info("压缩后 prompt 长度 %s", len(text))

    # 压缩完再校验一次：台词不能被切坏，剩下的违规项写进日志让人能查
    remaining = validate_prompt(text, model)
    if remaining:
        log.warning("压缩后的 prompt 仍有违规项：%s", "；".join(remaining))
    return text


def build_segment_prompt(
    scenes: Sequence[Any],
    *,
    model: str = "MiniMax-H3",
    image_reference: bool = False,
) -> str:
    """整条分镜 → 一条多镜 prompt（一次生成多个镜头时用）。"""
    items = list(scenes or [])
    if not items:
        raise ValueError("分镜为空，无法生成 prompt")
    return build_h3_prompt(
        items[0],
        items,
        model=model,
        image_reference=image_reference,
        include_following=True,
    )


def validate_prompt(prompt: str, model: str = "MiniMax-H3") -> list[str]:
    """检查 prompt 是否符合官方格式，返回违规项列表（空列表表示通过）。"""
    issues: list[str] = []
    text = prompt or ""
    if not text.strip():
        return ["prompt 为空"]

    header, body = _split_header(text)
    if header:
        lines = header.rstrip("\n").split("\n")
        if len(lines) < 2 or lines[1].strip() != I2VA_ALIGNMENT_LINE:
            issues.append("I2VA 首帧对齐行缺失或不正确")
        if not header.endswith("\n\n"):
            issues.append("I2VA 对齐行后必须空一行")

    fields = _split_fields(body)
    for name in FIELDS:
        if name not in fields:
            issues.append(f"缺少字段 {name}")
    found = re.findall(
        r"(?m)^(integrated_multimodal_description|overall_soundscape|non_diegetic_music):",
        body,
    )
    if len(found) != 3:
        issues.append(f"prompt 必须恰好包含三个字段（当前 {len(found)} 个）")
    positions = [body.find(name + ":") for name in FIELDS]
    if all(position >= 0 for position in positions) and positions != sorted(positions):
        issues.append("三个字段的顺序必须是 描述 → 环境音 → 配乐")

    description = fields.get("integrated_multimodal_description", "")
    head_match = re.search(r"integrated_multimodal_description:\s*(\S+)", body)
    if not head_match or head_match.group(1) != "[Shot":
        issues.append("[Shot 1] 必须是 integrated_multimodal_description: 之后的第一个 token")

    shot_tags = _SHOT_TAG_RE.findall(description)
    if not shot_tags:
        issues.append("描述里至少要有一个镜头")
    else:
        if shot_tags[0] != "1":
            issues.append("第一个镜头必须编号为 [Shot 1]")
        if shot_tags != [str(offset + 1) for offset in range(len(shot_tags))]:
            issues.append("镜头编号必须从 1 起连续递增")
    if re.search(r"\[Shot 1\]\s+At\s", description):
        issues.append("[Shot 1] 不应带剪辑时间戳")

    cuts = _CUT_RE.findall(description)
    if len(cuts) != max(0, len(shot_tags) - 1):
        issues.append("除 [Shot 1] 外，每个镜头都必须带剪辑时间戳")
    previous = -1.0
    for _, minutes, seconds, millis in cuts:
        stamp = int(minutes) * 60 + int(seconds) + int(millis) / 1000
        if stamp <= previous:
            issues.append("剪辑时间戳必须严格递增")
        previous = stamp

    for block in _DIALOGUE_RE.findall(description):
        if not re.match(r"^\[(?:Chinese|English)\b\]\s*\S", block.strip(), re.DOTALL):
            issues.append("台词必须写成 <d>[Chinese] 台词原文。</d>")
            break
    if "<d>" in description and "</d>" not in description:
        issues.append("台词标签未闭合")
    for match in _DIALOGUE_RE.finditer(description):
        prefix = description[max(0, match.start() - 160) : match.start()]
        if not re.search(r"\(S\d+\)", prefix):
            issues.append("每句台词前必须有说话人标签，例如 (S1)")
            break

    without_dialogue = _DIALOGUE_RE.sub("", description)
    without_quotes = re.sub(r'"[^"]*"', "", without_dialogue)
    stray = _CJK_RE.search(without_quotes)
    if stray:
        issues.append("画面描述与台词之外的中文必须用英文双引号包住（屏幕可见文字）")

    if _DURATION_EN_RE.search(body) or _DURATION_CN_RE.search(body):
        issues.append("禁止把时长写成散文，要用剪辑时间和构图表达")
    if _RATIO_RE.search(body):
        issues.append("禁止把画幅写成散文，要用剪辑时间和构图表达")

    for name in ("overall_soundscape", "non_diegetic_music"):
        if name in fields and _CJK_RE.search(fields[name]):
            issues.append(f"{name} 必须用英文")

    limit = max_prompt_chars(model)
    if len(text) > limit:
        issues.append(f"prompt 长度 {len(text)} 超过 {model} 上限 {limit} 字符")
    return issues
