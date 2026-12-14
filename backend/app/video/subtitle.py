"""Subtitle generation for the composed video.

The storyboard drives the timing: scene *i* starts where scene *i-1* ended, so the burned
subtitles always line up with the shot that produced them.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from ..schemas import Scene

# Xiaohongshu overlays its own UI on the lower ~15% of a 9:16 frame, so captions sit
# above that band.
DEFAULT_MARGIN_V = 120


@dataclass(frozen=True)
class SubtitleCue:
    """One subtitle line group with an absolute timeline position."""

    index: int
    start: float
    end: float
    text: str


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as the "HH:MM:SS,mmm" timestamp SRT expects."""
    if seconds < 0:
        seconds = 0.0
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_ass_timestamp(seconds: float) -> str:
    """Format seconds as the "H:MM:SS.cc" timestamp ASS expects."""
    if seconds < 0:
        seconds = 0.0
    total_cs = int(round(seconds * 100))
    hours, remainder = divmod(total_cs, 360_000)
    minutes, remainder = divmod(remainder, 6000)
    secs, centis = divmod(remainder, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{centis:02d}"


def wrap_caption(text: str, max_chars: int = 18, max_lines: int = 3) -> str:
    """Break a caption into short lines.

    Vertical-video captions read badly when they run the full width of the frame, so long
    narration is wrapped and finally truncated rather than spilling off screen.
    """
    clean = " ".join((text or "").split())
    if not clean:
        return ""
    if len(clean) <= max_chars:
        return clean

    lines: list[str] = []
    remaining = clean
    while remaining and len(lines) < max_lines:
        if len(remaining) <= max_chars:
            lines.append(remaining)
            remaining = ""
            break
        window = remaining[:max_chars]
        cut = max(window.rfind("，"), window.rfind("。"), window.rfind("、"), window.rfind(" "))
        if cut < max_chars // 3:
            cut = max_chars
        lines.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()

    if remaining:
        lines[-1] = lines[-1][: max_chars - 1] + "…"
    return "\n".join(line for line in lines if line)


def build_cues(scenes: Sequence[Scene]) -> list[SubtitleCue]:
    """Build the subtitle timeline from the storyboard."""
    cues: list[SubtitleCue] = []
    cursor = 0.0
    for scene in scenes:
        duration = max(int(scene.duration), 0)
        text = (scene.narration or "").strip() or (scene.on_screen_text or "").strip()
        if text:
            cues.append(
                SubtitleCue(
                    index=len(cues) + 1,
                    start=cursor,
                    end=cursor + duration,
                    text=text,
                )
            )
        cursor += duration
    return cues


def render_srt(cues: Iterable[SubtitleCue]) -> str:
    """Render cues as an SRT document."""
    blocks: list[str] = []
    for cue in cues:
        blocks.append(
            f"{cue.index}\n"
            f"{format_srt_timestamp(cue.start)} --> {format_srt_timestamp(cue.end)}\n"
            f"{wrap_caption(cue.text)}\n"
        )
    return "\n".join(blocks)


def render_ass(
    cues: Iterable[SubtitleCue],
    *,
    width: int = 768,
    height: int = 1366,
    font_name: str = "Noto Sans CJK SC",
    font_size: int = 48,
    margin_v: int = DEFAULT_MARGIN_V,
) -> str:
    """Render cues as an ASS document with the vertical-video look baked in."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{max(font_size // 12, 2)},1,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for cue in cues:
        text = wrap_caption(cue.text).replace("\n", "\\N")
        lines.append(
            f"Dialogue: 0,{format_ass_timestamp(cue.start)},{format_ass_timestamp(cue.end)},"
            f"Default,,0,0,0,,{text}\n"
        )
    return "".join(lines)


def write_srt(path: Path | str, scenes: Sequence[Scene]) -> str:
    """Write the SRT file for a storyboard and return its path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_srt(build_cues(scenes)), encoding="utf-8")
    return str(target)




FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)


def find_cjk_font() -> str | None:
    """Locate a CJK-capable font file, or None when the machine has none.

    Without a CJK font libass draws every Chinese glyph as a tofu box, which is
    worse than shipping the video without subtitles, so the composer asks first.
    """
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    fc_match = shutil.which("fc-match")
    if not fc_match:
        return None
    try:
        proc = subprocess.run(
            [fc_match, "-f", "%{file}", "Noto Sans CJK SC"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    path = (proc.stdout or "").strip()
    if proc.returncode == 0 and path and Path(path).exists():
        return path
    return None


def write_ass(
    path: Path | str,
    scenes: Sequence[Scene],
    *,
    width: int = 768,
    height: int = 1366,
    font_name: str = "Noto Sans CJK SC",
) -> str:
    """Write the ASS file for a storyboard and return its path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_ass(build_cues(scenes), width=width, height=height, font_name=font_name),
        encoding="utf-8",
    )
    return str(target)
