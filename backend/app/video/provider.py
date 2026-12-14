"""Media provider abstraction for the video pipeline.

The business layer never shells out to the CLI directly (see AGENTS.md); everything goes
through the :class:`MediaProvider` protocol so tests can swap in a free, offline
implementation.

Two implementations ship with the project:

* :class:`FakeMediaProvider` -- deterministic, offline, costs nothing. Used by the test
  suite and for local dry runs.
* :class:`MatrixMediaProvider` (in `matrix_provider.py`) -- the real, billable
  MiniMax Matrix connector.

This module also owns the *model capability table*. The boundaries are properties of the
remote API, not of any particular transport, so both providers validate against the same
rules before a paid request is ever sent.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, Sequence, runtime_checkable
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from ..schemas import Scene

logger = logging.getLogger(__name__)

# --- model capability boundaries (mirrored from connector__matrix__submit_video_generation) ---

VALID_RATIOS: tuple[str, ...] = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")

MODEL_H3 = "MiniMax-H3"
MODEL_H3_MAX = "MiniMax-H3-Max"
MODEL_HAILUO_23 = "MiniMax-Hailuo-2.3"

SUPPORTED_MODELS: tuple[str, ...] = (MODEL_H3, MODEL_H3_MAX, MODEL_HAILUO_23)


@dataclass(frozen=True)
class ModelSpec:
    """What a single video model is allowed to do."""

    name: str
    duration_min: int
    duration_max: int
    allowed_durations: tuple[int, ...] = ()
    resolutions: tuple[str, ...] = ()
    supports_ratio: bool = True
    prompt_max_chars: int = 7000
    reference_types: tuple[str, ...] = ()
    supports_multimodal_refs: bool = False
    supports_native_audio: bool = False
    notes: str = ""

    def duration_allowed(self, duration: int) -> bool:
        if self.allowed_durations:
            return duration in self.allowed_durations
        return self.duration_min <= duration <= self.duration_max


MODEL_SPECS: dict[str, ModelSpec] = {
    MODEL_H3: ModelSpec(
        name=MODEL_H3,
        duration_min=4,
        duration_max=15,
        resolutions=("768P", "2K"),
        supports_ratio=True,
        prompt_max_chars=7000,
        reference_types=("first_frame", "last_frame"),
        supports_multimodal_refs=True,
        supports_native_audio=True,
        notes="原生音轨（对白/环境音/音效）随视频一起生成；支持首尾帧图与多模态参考。",
    ),
    MODEL_H3_MAX: ModelSpec(
        name=MODEL_H3_MAX,
        duration_min=5,
        duration_max=15,
        resolutions=("480P", "768P"),
        supports_ratio=True,
        prompt_max_chars=7000,
        reference_types=("first_frame", "last_frame"),
        supports_multimodal_refs=False,
        supports_native_audio=True,
        notes="H3 的快速版（约 20 秒出片），同样带原生音轨；不支持 2K，不支持多模态参考。",
    ),
    MODEL_HAILUO_23: ModelSpec(
        name=MODEL_HAILUO_23,
        duration_min=6,
        duration_max=10,
        allowed_durations=(6, 10),
        resolutions=("768P", "1080P"),
        supports_ratio=False,
        prompt_max_chars=3000,
        reference_types=("first_frame", "subject"),
        supports_multimodal_refs=False,
        supports_native_audio=False,
        notes="便宜但无音轨（需另配 TTS）；只支持 6/10 秒；1080P 仅 6 秒；不支持尾帧图与多模态参考。",
    ),
}


class MediaError(RuntimeError):
    """Base class for every media-layer failure."""


class MediaParameterError(MediaError):
    """Raised before a paid request when the parameters violate the model boundaries."""


class MediaProviderError(MediaError):
    """Raised when the provider itself fails (CLI error, transport error, bad payload)."""


def get_model_spec(model: str) -> ModelSpec:
    """Return the capability spec, or raise a clear error for an unknown model."""
    spec = MODEL_SPECS.get(model)
    if spec is None:
        raise MediaParameterError(
            f"不支持的视频模型 {model!r}；当前支持：{'、'.join(SUPPORTED_MODELS)}"
        )
    return spec


def validate_video_params(
    *,
    model: str,
    prompt: str,
    duration: int,
    resolution: str | None = None,
    ratio: str | None = None,
    reference_type: str | None = None,
    has_input_image: bool = False,
    reference_images: Sequence[str] = (),
    reference_videos: Sequence[str] = (),
    reference_audios: Sequence[str] = (),
) -> ModelSpec:
    """Validate one submission against the model boundaries.

    Raises :class:`MediaParameterError` with an actionable Chinese message. Calling this
    before `submit_video` is what keeps a typo from burning a paid generation.
    """
    spec = get_model_spec(model)

    if not prompt or not prompt.strip():
        raise MediaParameterError(f"{model} 的 prompt 不能为空")

    prompt_len = len(prompt)
    if prompt_len > spec.prompt_max_chars:
        raise MediaParameterError(
            f"prompt 长度 {prompt_len} 超过 {model} 的上限 {spec.prompt_max_chars} 字符"
        )

    if not isinstance(duration, int) or isinstance(duration, bool):
        raise MediaParameterError(f"{model} 的 duration 必须是整数，收到 {duration!r}")
    if not spec.duration_allowed(duration):
        allowed = (
            "/".join(str(d) for d in spec.allowed_durations)
            if spec.allowed_durations
            else f"{spec.duration_min}-{spec.duration_max}"
        )
        raise MediaParameterError(
            f"{model} 不接受 duration={duration}，只接受 {allowed} 秒"
        )

    if resolution is not None and resolution not in spec.resolutions:
        raise MediaParameterError(
            f"{model} 不支持分辨率 {resolution!r}，只支持 {'、'.join(spec.resolutions)}"
        )
    if model == MODEL_HAILUO_23 and resolution == "1080P" and duration != 6:
        raise MediaParameterError(
            f"{MODEL_HAILUO_23} 的 1080P 只支持 6 秒，当前 duration={duration}"
        )

    if ratio is not None and ratio not in VALID_RATIOS:
        raise MediaParameterError(
            f"不支持的画面比例 {ratio!r}，可选：{'、'.join(VALID_RATIOS)}"
        )

    has_refs = bool(reference_images or reference_videos or reference_audios)
    if has_refs and not spec.supports_multimodal_refs:
        raise MediaParameterError(
            f"{model} 不支持多模态参考（reference_images / reference_videos / reference_audios）"
        )
    if has_refs and has_input_image:
        raise MediaParameterError(
            f"{model} 的首尾帧图模式不能与多模态参考集合同时使用"
        )

    if reference_type is not None:
        if reference_type not in spec.reference_types:
            raise MediaParameterError(
                f"{model} 不支持 reference_type={reference_type!r}，只支持 "
                f"{'、'.join(spec.reference_types) or '（无）'}"
            )
        if not has_input_image:
            raise MediaParameterError(
                f"reference_type={reference_type!r} 必须同时提供 input_image"
            )
        if reference_type == "subject" and duration != 6:
            raise MediaParameterError(
                f"{MODEL_HAILUO_23} 的 subject（主体参考）模式只支持 6 秒，当前 duration={duration}"
            )

    return spec


def validate_job_request(
    *,
    model: str,
    resolution: str,
    ratio: str,
    durations: Sequence[int],
) -> ModelSpec:
    """Validate the job-level knobs (model/resolution/ratio) and every scene duration."""
    spec = get_model_spec(model)

    if resolution not in spec.resolutions:
        raise MediaParameterError(
            f"{model} 不支持分辨率 {resolution!r}，只支持 {'、'.join(spec.resolutions)}"
        )
    if ratio not in VALID_RATIOS:
        raise MediaParameterError(
            f"不支持的画面比例 {ratio!r}，可选：{'、'.join(VALID_RATIOS)}"
        )
    for index, duration in enumerate(durations, start=1):
        if not spec.duration_allowed(duration):
            allowed = (
                "/".join(str(d) for d in spec.allowed_durations)
                if spec.allowed_durations
                else f"{spec.duration_min}-{spec.duration_max}"
            )
            raise MediaParameterError(
                f"第 {index} 个分镜时长 {duration} 秒不合法：{model} 只接受 {allowed} 秒"
            )
    return spec


@runtime_checkable
class MediaProvider(Protocol):
    """Transport-agnostic media generation contract."""

    def submit_video(
        self,
        *,
        model: str,
        prompt: str,
        duration: int,
        ratio: str | None = None,
        resolution: str | None = None,
        reference_type: str | None = None,
        input_image_url: str | None = None,
        reference_images: Sequence[str | dict] | None = None,
        reference_videos: Sequence[str | dict] | None = None,
        reference_audios: Sequence[str | dict] | None = None,
    ) -> str:
        """Submit one video task and return the provider task id."""
        ...

    def query_video(self, task_id: str, model: str) -> dict:
        """Return {status, node_id, error} for a submitted task."""
        ...

    def generate_image(self, *, prompt: str, aspect_ratio: str) -> str:
        """Generate one image and return its node id."""
        ...

    def get_asset_url(self, node_id: str) -> str:
        """Return a short-lived download URL for a finished asset."""
        ...

    def download(self, url: str, dest_path: str | Path) -> str:
        """Download an asset to `dest_path` and return the local path."""
        ...

    def synthesize_speech(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        speed: float | None = None,
    ) -> str:
        """Optional TTS fallback for models without a native audio track."""
        ...


# --- MiniMax-H3 prompt builder -------------------------------------------------------

DEFAULT_VISUAL_STYLE = "vertical short video, clean tech look, soft key light, shallow depth of field"
DEFAULT_MUSIC = "Light, restrained electronic underscore that stays clear of the voice."

_CUT_TIMESTAMP_RE = re.compile(r"\[Shot (\d+)\] At (\d{2}):(\d{2})\.(\d{3}),")
_DURATION_PROSE_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:-|\s)?\s*(?:seconds?|secs?|min(?:ute)?s?)\b|\d+\s*秒|\d+\s*分钟",
    re.IGNORECASE,
)
# Only the real ratios count: the cut stamps look like "00:04.000" and must not
# be mistaken for an aspect ratio written as prose.
_ASPECT_PROSE_RE = re.compile(
    r"\b(?:in|at|with)\s+(?:9:16|16:9|4:3|3:4|1:1|21:9)\b|画幅",
    re.IGNORECASE,
)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# The H3 soundscape field has to be English, but the storyboard carries Chinese
# ambience notes. A keyword bank keeps the mapping deterministic and offline --
# a full translation would need the LLM and a round trip per shot.
_SOUNDSCAPE_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("键盘", "打字", "keyboard", "typing"), "faint keyboard typing"),
    (("咖啡", "杯子", "coffee", "cup"), "a soft cup clink"),
    (("脚步", "走路", "footstep", "footfalls"), "soft footfalls"),
    (("雨", "rain"), "light rain outdoors"),
    (("风扇", "fan"), "a low fan hum"),
    (("人声", "人群", "聊天", "crowd", "chatter"), "faint background chatter"),
    (("街道", "车流", "城市", "street", "traffic", "city"), "distant city traffic"),
    (("翻页", "翻书", "paper", "page"), "soft paper rustling"),
    (("提示音", "通知", "notification", "chime"), "a short notification chime"),
    (("空调", "室内", "房间", "indoor", "room", "air conditioning"), "a quiet indoor room tone"),
)


@dataclass(frozen=True)
class H3PromptReport:
    """Structural check of a generated H3 prompt."""

    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.errors


def format_cut_timestamp(seconds: float) -> str:
    """Format a cut point as the "MM:SS.mmm" stamp the H3 prompt format expects."""
    if seconds < 0:
        seconds = 0.0
    total_ms = int(round(seconds * 1000))
    minutes, remainder = divmod(total_ms, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{minutes:02d}:{secs:02d}.{millis:03d}"


def _describe_scene(scene: Scene, *, visual_style: str, voiceover: bool) -> str:
    """Render one storyboard shot into the H3 description line."""
    parts: list[str] = []
    visual = (scene.visual_prompt or "").strip()
    parts.append(visual or "Vertical close-up of the presenter addressing the camera.")
    if visual_style:
        parts.append(visual_style)
    if (scene.continuity or "").strip():
        parts.append("Keep the same character, wardrobe and props as the previous shot.")
    narration = (scene.narration or "").strip()
    if narration:
        # The dialogue stays Chinese and unchanged: the model reads the language
        # marker and renders the line with the native audio track.
        spoken = narration if "<d>" in narration else f"<d>[Chinese]{narration}</d>"
        if voiceover:
            parts.append(
                "The presenter (S1) says in an off-screen voiceover: "
                f"{spoken} The on-screen character keeps their lips closed for the whole shot."
            )
        else:
            parts.append(f"The presenter (S1) says: {spoken}")
    text = (scene.on_screen_text or "").strip()
    if text:
        # On-screen text is quoted with English double quotes.
        parts.append(f'On-screen text: "{text}"')
    return " ".join(parts)


def _english_soundscape(scenes: Sequence[Scene]) -> str:
    """Map the storyboard ambience notes onto an English soundscape line."""
    blob = " ".join(f"{s.ambience or ''} {s.sfx or ''}" for s in scenes).lower()
    phrases = [
        phrase for keywords, phrase in _SOUNDSCAPE_RULES if any(key in blob for key in keywords)
    ]
    if not phrases:
        phrases = ["a calm indoor ambience with subtle background movement"]
    head = phrases[0][0].upper() + phrases[0][1:]
    if len(phrases) == 1:
        return head
    return head + " with " + " and ".join(phrases[1:])


def build_h3_prompt(
    scenes: Sequence[Scene],
    *,
    visual_style: str = DEFAULT_VISUAL_STYLE,
    soundscape: str = "",
    music: str = DEFAULT_MUSIC,
    i2va: bool = False,
    voiceover: bool = False,
) -> str:
    """Build a MiniMax-H3 prompt from the storyboard.

    The video module owns this builder on purpose: the content module may still be
    evolving, and a paid generation must never wait on another team's file. The
    format is fixed by the model:

    * the integrated_multimodal_description field starts with [Shot 1] as its very
      first token, every later shot carries a strictly increasing cut stamp;
    * overall_soundscape and non_diegetic_music are English;
    * dialogue stays Chinese inside <d>[Chinese]...</d> and names speaker S1;
    * duration and aspect ratio are never spelled out as prose.
    """
    if not scenes:
        raise MediaParameterError("build_h3_prompt 需要至少一个分镜")

    ordered = sorted(scenes, key=lambda scene: scene.index)
    lines: list[str] = []
    if i2va:
        lines.append("I2VA:")
        lines.append(
            "For the target video, at 0.00 seconds into the target video, "
            "<Picture 1> (from [Shot 1]) is fully referenced."
        )
        lines.append("")

    shots: list[str] = []
    cursor = 0.0
    for position, scene in enumerate(ordered, start=1):
        description = _describe_scene(scene, visual_style=visual_style, voiceover=voiceover)
        if position == 1:
            shots.append(f"[Shot 1] {description}")
        else:
            shots.append(
                f"[Shot {position}] At {format_cut_timestamp(cursor)}, the camera cuts to {description}"
            )
        cursor += max(int(scene.duration), 0)

    lines.append("integrated_multimodal_description: " + shots[0])
    lines.extend(shots[1:])
    lines.append("overall_soundscape: " + (soundscape.strip() or _english_soundscape(ordered)))
    lines.append("non_diegetic_music: " + (music.strip() if music is not None else "N/A"))
    return "\n".join(lines)


def validate_h3_prompt(prompt: str) -> H3PromptReport:
    """Check a prompt against the H3 format rules.

    Errors mean the prompt would be rejected or mis-rendered; warnings are style
    nits (prose durations, sentence counts) that must not fail a paid job.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if "integrated_multimodal_description:" not in prompt:
        errors.append("缺少 integrated_multimodal_description 字段")
        body = prompt
    else:
        body = prompt.split("integrated_multimodal_description:", 1)[1].lstrip()
        if not body.startswith("[Shot 1]"):
            errors.append("integrated_multimodal_description 之后的第一个 token 必须是 [Shot 1]")

    stamps: list[tuple[int, float]] = []
    for match in _CUT_TIMESTAMP_RE.finditer(prompt):
        position = int(match.group(1))
        total = int(match.group(2)) * 60 + int(match.group(3)) + int(match.group(4)) / 1000
        stamps.append((position, total))
    for previous, current in zip(stamps, stamps[1:]):
        if current[0] <= previous[0]:
            errors.append(f"镜头序号必须递增：{previous[0]} -> {current[0]}")
        if current[1] <= previous[1]:
            errors.append(
                f"剪辑时间戳必须严格递增：{previous[1]:.3f}s -> {current[1]:.3f}s"
            )

    for field_name, max_sentences in (
        ("overall_soundscape", 4),
        ("non_diegetic_music", 3),
    ):
        match = re.search(rf"^{field_name}:\s*(.+)$", prompt, re.MULTILINE)
        if match is None:
            errors.append(f"缺少 {field_name} 字段")
            continue
        value = match.group(1)
        if _CJK_RE.search(value):
            errors.append(f"{field_name} 必须是英文")
            continue
        if value.strip() == "N/A":
            continue
        sentences = [part for part in re.split(r"[.!?]+", value) if part.strip()]
        if not 1 <= len(sentences) <= max_sentences:
            warnings.append(f"{field_name} 建议 1-{max_sentences} 句")

    if "<d>" in prompt and "(S1)" not in prompt:
        errors.append("对白必须标注说话人 (S1)")

    # The I2VA header is mandated by the format, so the prose scan only looks at
    # the generated body.
    scanned = body.replace("At 0.00 seconds into the target video", "")
    if _DURATION_PROSE_RE.search(scanned):
        warnings.append("prompt 出现了时长的散文描述，H3 要用剪辑时间戳表达")
    if _ASPECT_PROSE_RE.search(scanned):
        warnings.append("prompt 出现了画幅的散文描述，H3 要用 ratio 参数表达")

    return H3PromptReport(errors=tuple(errors), warnings=tuple(warnings))


# --- fake provider -------------------------------------------------------------------

_FAKE_COLORS = ("0x1f6feb", "0x8250df", "0x2da44e", "0xbf8700", "0xcf222e")


# The fake provider is usually injected as a factory (lambda: FakeMediaProvider()),
# so every request would get a brand new instance. The task registry therefore
# lives outside the instance and is keyed by the work directory: two instances
# pointing at the same directory talk to the same fake backend.
_FAKE_STATES: dict[str, dict[str, Any]] = {}


def _fake_state(work_dir: Path) -> dict[str, Any]:
    key = str(work_dir.resolve())
    state = _FAKE_STATES.get(key)
    if state is None:
        state = {
            "tasks": {},
            "nodes": {},
            "counter": 0,
            "lock": threading.Lock(),
        }
        _FAKE_STATES[key] = state
    return state


@dataclass
class _FakeTask:
    task_id: str
    model: str
    prompt: str
    duration: int
    size: tuple[int, int]
    polls: int = 0
    status: str = "queued"
    node_id: str = ""
    path: str = ""
    error: str = ""


class FakeMediaProvider:
    """Offline stand-in for the Matrix provider.

    Deterministic by design: task ids are derived from the call order and the prompt
    hash, so a test can assert on exact state transitions without any network access.

    A prompt containing `failure_marker` is driven to `failed` instead of
    `succeeded`, which is how the partial-failure path is exercised.
    """

    def __init__(
        self,
        *,
        work_dir: Path | str | None = None,
        failure_marker: str = "[[FAIL]]",
        ffmpeg: str = "ffmpeg",
    ) -> None:
        self.work_dir = Path(work_dir) if work_dir else Path("./data/fake_media")
        self.failure_marker = failure_marker
        self.ffmpeg = ffmpeg
        self._state = _fake_state(self.work_dir)
        self._tasks: dict[str, _FakeTask] = self._state["tasks"]
        self._nodes: dict[str, str] = self._state["nodes"]
        # The job engine submits scenes from a worker pool, so the fake provider
        # has to be safe to call from several threads at once.
        self._lock: threading.Lock = self._state["lock"]

    # -- helpers ------------------------------------------------------------------

    def _next_counter(self) -> int:
        """Hand out the next task number, shared by every instance of this work dir."""
        with self._lock:
            self._state["counter"] += 1
            return self._state["counter"]

    def _prepare_dir(self) -> Path:
        self.work_dir.mkdir(parents=True, exist_ok=True)
        return self.work_dir

    def _run_ffmpeg(self, args: list[str], target: Path) -> Path:
        if not shutil.which(self.ffmpeg):
            raise MediaProviderError(
                f"FakeMediaProvider 需要 ffmpeg 才能生成占位视频，但找不到 {self.ffmpeg!r}"
            )
        cmd = [self.ffmpeg, "-y", *args, str(target)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0 or not target.exists():
            raise MediaProviderError(
                f"ffmpeg 生成占位文件失败（cmd={' '.join(cmd)}）：{proc.stderr.strip()[-400:]}"
            )
        return target

    # -- MediaProvider -------------------------------------------------------------

    def submit_video(
        self,
        *,
        model: str,
        prompt: str,
        duration: int,
        ratio: str | None = None,
        resolution: str | None = None,
        reference_type: str | None = None,
        input_image_url: str | None = None,
        reference_images: Sequence[str | dict] | None = None,
        reference_videos: Sequence[str | dict] | None = None,
        reference_audios: Sequence[str | dict] | None = None,
    ) -> str:
        validate_video_params(
            model=model,
            prompt=prompt,
            duration=duration,
            resolution=resolution,
            ratio=ratio,
            reference_type=reference_type,
            has_input_image=bool(input_image_url),
            reference_images=reference_images or (),
            reference_videos=reference_videos or (),
            reference_audios=reference_audios or (),
        )

        counter = self._next_counter()
        digest = hashlib.sha1(
            f"{model}|{prompt}|{duration}|{resolution}|{ratio}".encode("utf-8")
        ).hexdigest()[:10]
        task_id = f"fake-{model.lower()}-{counter:04d}-{digest}"

        width, height = (360, 640) if ratio != "16:9" else (640, 360)
        task = _FakeTask(
            task_id=task_id,
            model=model,
            prompt=prompt,
            duration=duration,
            size=(width, height),
        )
        self._tasks[task_id] = task
        logger.info("fake provider 接受视频任务 %s（model=%s duration=%s）", task_id, model, duration)
        return task_id

    def query_video(self, task_id: str, model: str) -> dict:
        task = self._tasks.get(task_id)
        if task is None:
            raise MediaProviderError(f"未知的 provider task_id：{task_id}")

        with self._lock:
            task.polls += 1
            if task.polls == 1:
                task.status = "running"
            elif task.polls >= 2:
                if self.failure_marker and self.failure_marker in task.prompt:
                    task.status = "failed"
                    task.error = f"模拟失败：prompt 中含有 {self.failure_marker}"
                else:
                    task.status = "succeeded"
                    task.node_id = f"fake-node-{task_id}"
                    task.path = str(self._materialize_video(task))

        return {
            "status": task.status,
            "node_id": task.node_id,
            "error": task.error,
            "task_id": task.task_id,
        }

    def generate_image(self, *, prompt: str, aspect_ratio: str = "3:4") -> str:
        if not prompt.strip():
            raise MediaParameterError("图片 prompt 不能为空")
        counter = self._next_counter()
        node_id = f"fake-image-{counter:04d}"
        width, height = (1080, 1440) if aspect_ratio == "3:4" else (1024, 1024)
        target = self._prepare_dir() / f"{node_id}.jpg"
        color = _FAKE_COLORS[counter % len(_FAKE_COLORS)]
        self._run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={width}x{height}:d=1",
                "-frames:v",
                "1",
                "-q:v",
                "3",
            ],
            target,
        )
        self._nodes[node_id] = str(target)
        return node_id

    def get_asset_url(self, node_id: str) -> str:
        path = self._nodes.get(node_id)
        if path is None:
            for task in self._tasks.values():
                if task.node_id == node_id:
                    path = task.path
                    break
        if path is None:
            raise MediaProviderError(f"未知的 node_id：{node_id}")
        return Path(path).absolute().as_uri()

    def download(self, url: str, dest_path: str | Path) -> str:
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if url.startswith("file://"):
            # A file URI must be decoded with the OS rules, not sliced by hand:
            # "file:///D:/x" leaves a "/D:/x" remainder on Windows, which Path
            # reads as "\D:\x" on the current drive and the file is never found.
            source = Path(url2pathname(unquote(urlparse(url).path)))
        elif url.startswith("http://") or url.startswith("https://"):
            raise MediaProviderError("FakeMediaProvider 不允许联网下载")
        else:
            source = Path(url)
        if not source.exists():
            raise MediaProviderError(f"待下载的假资源不存在：{source}")
        shutil.copyfile(source, dest)
        return str(dest)

    def synthesize_speech(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        speed: float | None = None,
    ) -> str:
        if not text.strip():
            raise MediaParameterError("TTS 文本不能为空")
        counter = self._next_counter()
        node_id = f"fake-audio-{counter:04d}"
        target = self._prepare_dir() / f"{node_id}.m4a"
        self._run_ffmpeg(
            ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-t", "1", "-c:a", "aac"],
            target,
        )
        self._nodes[node_id] = str(target)
        return node_id

    # -- internals -----------------------------------------------------------------

    def _materialize_video(self, task: _FakeTask) -> Path:
        width, height = task.size
        target = self._prepare_dir() / f"{task.task_id}.mp4"
        color = _FAKE_COLORS[hash(task.task_id) % len(_FAKE_COLORS)]
        self._run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s={width}x{height}:r=30:d={task.duration}",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-an",
            ],
            target,
        )
        self._nodes[task.node_id] = str(target)
        return target


# --- provider registry ----------------------------------------------------------------

_provider: MediaProvider | None = None


def get_provider() -> MediaProvider:
    """Return the process-wide provider (the real Matrix connector by default)."""
    global _provider
    if _provider is None:
        from .matrix_provider import MatrixMediaProvider

        _provider = MatrixMediaProvider()
    return _provider


def set_provider(provider: MediaProvider | None) -> None:
    """Override the process-wide provider. Tests use this to stay offline."""
    global _provider
    _provider = provider


def reset_provider() -> None:
    set_provider(None)
