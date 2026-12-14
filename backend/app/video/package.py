"""Publish package: the zip a human uploads to Xiaohongshu by hand.

Everything the account owner needs lands in one archive: the video, the cover, the
copy, the tags and a Chinese publishing guide with the recommended time slots.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import zipfile
from pathlib import Path
from typing import Sequence

from ..style.profiles import get_profile

log = logging.getLogger(__name__)

VIDEO_NAME = "video.mp4"
COVER_NAME = "cover.jpg"
CAPTION_NAME = "caption.txt"
TAGS_NAME = "tags.txt"
TITLE_NAME = "title.txt"
NOTES_NAME = "发布说明.md"

DEFAULT_TIME_SLOTS = [
    "工作日 18:00-22:00（用户活跃高峰，初期曝光率更高）",
    "周末 10:00-12:00 或 20:00-23:00",
]


class PackageError(RuntimeError):
    """Raised when the export archive cannot be built."""


def suggest_time_slots(style_profile_id: str | None = None) -> list[str]:
    """Recommended publishing windows, taken from the style profile."""
    profile = get_profile(style_profile_id)
    slots = [slot for slot in profile.best_time_slots if "工作日" in slot or "周末" in slot]
    return slots or list(DEFAULT_TIME_SLOTS)


def next_publish_at(
    style_profile_id: str | None = None, *, now: dt.datetime | None = None
) -> str:
    """The next concrete publish moment as YYYY-MM-DD HH:MM."""
    moment = now or dt.datetime.now()
    weekday = moment.weekday() < 5
    slots = [(18, 0), (20, 0)] if weekday else [(10, 0), (20, 30)]
    for hour, minute in slots:
        candidate = moment.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > moment:
            return candidate.strftime("%Y-%m-%d %H:%M")
    tomorrow = moment + dt.timedelta(days=1)
    hour, minute = slots[0]
    return tomorrow.replace(
        hour=hour, minute=minute, second=0, microsecond=0
    ).strftime("%Y-%m-%d %H:%M")


def slugify(title: str, *, max_length: int = 40) -> str:
    """Filesystem-safe slug that keeps Chinese characters readable."""
    cleaned = re.sub(r"[\\/:*?\"<>|\r\n\t]+", " ", title or "")
    cleaned = re.sub(r"\s+", "-", cleaned.strip())
    cleaned = cleaned.strip(".-")
    return cleaned[:max_length] or "xhs-package"


def build_release_notes(
    *,
    title: str,
    tags: Sequence[str],
    slots: Sequence[str],
    scheduled_at: str,
    warnings: Sequence[str] = (),
) -> str:
    """The Chinese publishing guide that ships inside the archive."""
    lines: list[str] = []
    lines.append(f"# 发布说明｜{title or '未命名视频'}")
    lines.append("")
    lines.append("## 建议发布时间段")
    for slot in slots:
        lines.append(f"- {slot}")
    lines.append(f"- 下一次建议发布时间：{scheduled_at}")
    lines.append("- 频率建议：每周 2-3 篇稳定更新，胜过偶尔爆一篇")
    lines.append("")
    lines.append("## 发布步骤 checklist")
    lines.append("- [ ] 打开小红书 App，点底部「+」选择「上传视频」")
    lines.append(f"- [ ] 选择本包中的 {VIDEO_NAME}（竖屏 9:16，不要再套模板）")
    lines.append(f"- [ ] 封面用 {COVER_NAME}，标题压在画面上 1/3，比例裁成 3:4")
    lines.append(f"- [ ] 标题复制 {TITLE_NAME} 的内容，前 10 个字必须带核心关键词")
    lines.append(f"- [ ] 正文复制 {CAPTION_NAME} 的内容，保留换行，不要再删行")
    lines.append(f"- [ ] 话题从 {TAGS_NAME} 逐行复制，一次贴 5-10 个即可")
    lines.append("- [ ] 检查字幕有没有被界面遮住，底部 15% 不要放文字")
    lines.append("- [ ] 在上面的建议时间段发布，发布后 30 分钟内回复前 5 条评论")
    lines.append("")
    lines.append("## 注意事项")
    lines.append("- 封面决定点不进来，标题和文案排在第二，先改封面再改文案")
    lines.append("- 标签按 3 个核心 + 5 个长尾 + 2 个热点来配，不要堆无关热词")
    lines.append("- AI 生成的画面不等于实测，数字和结论必须真实，不能编造引用")
    lines.append("- 视频里的台词和字幕要一致，否则完播率会被拉低")
    lines.append("- 发布后数据差先换封面和标题重发一次，不要直接删稿")
    lines.append("- 搬运他人素材必须标注来源，原创声明按需开启")
    if warnings:
        lines.append("")
        lines.append("## 本次出片提示")
        for warning in warnings:
            lines.append(f"- {warning}")
    lines.append("")
    return "\n".join(lines)


def build_package_zip(
    *,
    title: str,
    body: str,
    tags: Sequence[str],
    video_path: str,
    cover_path: str,
    out_dir: Path | str,
    style_profile_id: str | None = None,
    warnings: Sequence[str] = (),
    scheduled_at: str | None = None,
) -> str:
    """Write the export archive and return its path.

    The archive name carries the date and the title slug so a person can tell
    several exports apart at a glance.
    """
    source = Path(video_path)
    if not source.exists():
        raise PackageError(f"成片文件不存在，无法打包：{video_path}")

    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.date.today().strftime("%Y%m%d")
    archive = target_dir / f"{stamp}-{slugify(title)}.zip"

    slots = suggest_time_slots(style_profile_id)
    when = scheduled_at or next_publish_at(style_profile_id)
    notes = build_release_notes(
        title=title, tags=tags, slots=slots, scheduled_at=when, warnings=warnings
    )
    tag_lines = "\n".join(f"#{str(tag).strip().lstrip('#')}" for tag in tags if str(tag).strip())

    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(source, VIDEO_NAME)
        cover = Path(cover_path)
        if cover.exists():
            bundle.write(cover, COVER_NAME)
        bundle.writestr(CAPTION_NAME, body or "")
        bundle.writestr(TAGS_NAME, tag_lines + "\n")
        bundle.writestr(TITLE_NAME, title or "")
        bundle.writestr(NOTES_NAME, notes)

    log.info("出片包已生成：%s", archive)
    return str(archive)

