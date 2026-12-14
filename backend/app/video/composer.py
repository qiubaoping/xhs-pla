"""FFmpeg composition: normalise every shot, concat, burn subtitles, pull a cover.

The composed video is the delivery artefact, so every failure names the shot it
belongs to and the exact ffmpeg invocation that broke -- a silent half-rendered mp4
is worse than an explicit error.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from ..schemas import Scene
from .subtitle import find_cjk_font, write_srt

log = logging.getLogger(__name__)

DEFAULT_RATIO = "9:16"
DEFAULT_RESOLUTION = "768P"

# Short edge of the frame per resolution bucket.
RESOLUTION_SHORT_SIDE = {"480P": 480, "768P": 768, "1080P": 1080, "2K": 1440}
ASPECTS = {
    "9:16": (9, 16),
    "16:9": (16, 9),
    "4:3": (4, 3),
    "3:4": (3, 4),
    "1:1": (1, 1),
    "21:9": (21, 9),
}
FONT_FAMILY = "Noto Sans CJK SC"
FFMPEG_TIMEOUT = 900

# ffmpeg turns an SRT into ASS with a fixed low PlayRes, so libass scales the
# text up: on a 768 wide frame one character advances roughly 3.1 px per font size
# unit, and the bottom margin is scaled by the frame height. Both values are
# measured, because guessing them makes an 18 character line run off the sides of
# a vertical frame or hide behind the Xiaohongshu UI.
REFERENCE_ADVANCE = 3.1
REFERENCE_WIDTH = 768
ASS_PLAYRES_Y = 288
SUBTITLE_MAX_WIDTH_RATIO = 0.88
SUBTITLE_MAX_CHARS = 18
# Xiaohongshu covers the lower band of a 9:16 frame with its own UI.
SUBTITLE_BOTTOM_MARGIN_RATIO = 0.19


class ComposeError(RuntimeError):
    """Raised when ffmpeg cannot produce the deliverable."""


@dataclass(frozen=True)
class ShotClip:
    """One rendered shot on disk."""

    index: int
    path: str
    duration: int = 0


@dataclass
class ComposeResult:
    video_path: str
    cover_path: str
    subtitle_path: str = ""
    duration: float = 0.0
    warnings: list[str] = field(default_factory=list)


def target_size(ratio: str = DEFAULT_RATIO, resolution: str = DEFAULT_RESOLUTION) -> tuple[int, int]:
    """Frame size for a ratio/resolution pair, e.g. 768x1366 for 9:16 at 768P."""
    short = RESOLUTION_SHORT_SIDE.get((resolution or "").upper(), 768)
    ratio_w, ratio_h = ASPECTS.get(ratio or DEFAULT_RATIO, ASPECTS[DEFAULT_RATIO])
    if ratio_w <= ratio_h:
        width = short
        height = math.ceil(short * ratio_h / ratio_w)
    else:
        height = short
        width = math.ceil(short * ratio_w / ratio_h)
    return _even(width), _even(height)


def _even(value: int) -> int:
    # yuv420p needs even dimensions.
    return value if value % 2 == 0 else value + 1


def _run(cmd: list[str], label: str, timeout: int = FFMPEG_TIMEOUT) -> None:
    """Run an ffmpeg command and turn a failure into a message that names the culprit."""
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        lines = [line for line in (proc.stderr or "").strip().splitlines() if line.strip()]
        summary = lines[-1] if lines else (proc.stdout or "").strip()[-200:]
        raise ComposeError(
            f"{label} 失败（exit={proc.returncode}）：cmd={' '.join(cmd)}；ffmpeg: {summary}"
        )


def probe_duration(path: Path | str) -> float:
    """Duration of a media file in seconds; 0.0 when ffprobe cannot tell."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        return 0.0
    try:
        return float((proc.stdout or "0").strip())
    except ValueError:
        return 0.0


def normalize_shot(
    source: Path | str,
    dest: Path | str,
    size: tuple[int, int],
    duration: float,
    label: str,
) -> Path:
    """Scale/crop one shot to the delivery size and give it a silent stereo track.

    Every shot has to end up with identical stream parameters, otherwise the concat
    demuxer refuses to stitch them.
    """
    width, height = size
    target = Path(dest)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(source),
        "-f",
        "lavfi",
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-t",
        f"{max(float(duration), 0.1):.3f}",
        "-vf",
        (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps=30"
        ),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(target),
    ]
    _run(cmd, label)
    return target


def concat_shots(parts: Sequence[Path | str], dest: Path | str) -> Path:
    """Join the normalised shots into one file."""
    target = Path(dest)
    listing = target.parent / "concat.txt"
    listing.write_text(
        "".join(f"file '{Path(part).resolve()}'\n" for part in parts), encoding="utf-8"
    )
    copy_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(listing),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(target),
    ]
    proc = subprocess.run(copy_cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT)
    if proc.returncode == 0 and target.exists():
        return target
    # Fall back to a re-encode: a stray difference in the stream headers would
    # otherwise lose the whole video.
    _run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(listing),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(target),
        ],
        "拼接分镜",
    )
    return target


def subtitle_font_size(size: tuple[int, int]) -> int:
    """Font size that keeps the longest caption inside the frame."""
    width = size[0]
    scale = REFERENCE_ADVANCE * (width / REFERENCE_WIDTH)
    advance = max(scale * SUBTITLE_MAX_CHARS, 1.0)
    font_size = int(round((width * SUBTITLE_MAX_WIDTH_RATIO) / advance))
    return max(10, min(font_size, 40))


def subtitle_margin_v(size: tuple[int, int]) -> int:
    """Bottom margin in ASS units, so the caption clears the app UI."""
    return int(round(SUBTITLE_BOTTOM_MARGIN_RATIO * ASS_PLAYRES_Y))


def _escape_filter_path(path: str) -> str:
    """Escape a path for use inside an ffmpeg filtergraph argument."""
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def burn_subtitles(
    video: Path | str,
    subtitle: Path | str,
    dest: Path | str,
    font_path: str | None,
    font_size: int = 12,
    margin_v: int = 260,
) -> tuple[Path, list[str]]:
    """Burn the SRT into the video.

    A missing font degrades to "no subtitles" instead of killing the render: the
    video itself is still worth more than the caption.
    """
    warnings: list[str] = []
    if not font_path:
        warnings.append(
            "找不到 Noto CJK 字体，已跳过字幕烧录：成片没有字幕，但不影响出片"
        )
        return Path(video), warnings

    escaped = _escape_filter_path(str(Path(subtitle).resolve()))
    style = (
        f"FontName={FONT_FAMILY},Fontsize={font_size},Outline=2,Shadow=1,"
        f"Alignment=2,MarginV={margin_v}"
    )
    target = Path(dest)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video),
            "-vf",
            f"subtitles='{escaped}':force_style='{style}'",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(target),
        ],
        "烧录字幕",
    )
    return target, warnings


def mux_audio(video: Path | str, audio: Path | str, dest: Path | str) -> Path:
    """Replace the silent track with a generated voice-over."""
    target = Path(dest)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(target),
        ],
        "混音（配音兜底）",
    )
    return target


def extract_cover(video: Path | str, dest: Path | str, at: float = 0.5) -> Path:
    """Pull a still frame for the cover image."""
    target = Path(dest)
    try:
        _run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{max(at, 0.0):.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(target),
            ],
            "抽取封面",
        )
    except ComposeError:
        _run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(target),
            ],
            "抽取封面（回退到首帧）",
        )
    return target


def compose(
    shots: Sequence[ShotClip],
    scenes: Sequence[Scene],
    out_dir: Path | str,
    *,
    ratio: str = DEFAULT_RATIO,
    resolution: str = DEFAULT_RESOLUTION,
    burn: bool = True,
) -> ComposeResult:
    """Turn the rendered shots into the delivery video plus its cover.

    The scenes argument must be the scenes that made it into the shots argument
    (same order), so the subtitle timeline matches the picture.
    """
    if not shots:
        raise ComposeError("没有可用的分镜视频，无法合成")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    parts_dir = out / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    size = target_size(ratio, resolution)
    parts: list[Path] = []
    for shot in shots:
        source = Path(shot.path)
        if not source.exists():
            raise ComposeError(f"第 {shot.index} 镜的视频文件不存在：{source}")
        duration = shot.duration or probe_duration(source)
        dest = parts_dir / f"scene-{shot.index:02d}.mp4"
        normalize_shot(
            str(source), dest, size, duration, f"第 {shot.index} 镜归一化到 {size[0]}x{size[1]}"
        )
        parts.append(dest)

    video = out / "video.mp4"
    concat_shots(parts, video)

    warnings: list[str] = []
    subtitle_path = ""
    if burn:
        subtitle = out / "subtitles.srt"
        write_srt(subtitle, scenes)
        subtitle_path = str(subtitle)
        burned, burn_warnings = burn_subtitles(
            video,
            subtitle,
            out / "video.subtitled.mp4",
            find_cjk_font(),
            font_size=subtitle_font_size(size),
            margin_v=subtitle_margin_v(size),
        )
        warnings.extend(burn_warnings)
        if burned != video:
            shutil.move(str(burned), str(video))

    cover = out / "cover.jpg"
    extract_cover(video, cover)
    return ComposeResult(
        video_path=str(video),
        cover_path=str(cover),
        subtitle_path=subtitle_path,
        duration=probe_duration(video),
        warnings=warnings,
    )

