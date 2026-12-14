"""内容生成层：热点 → 选题 → 脚本 → 分镜 → MiniMax-H3 prompt。

本包只依赖 app.style（风格库）、app.llm（LLMClient 协议）和 app.schemas（Scene 契约），
不直接碰数据库，方便单测与复用。

模块边界：
- caption      文案规则层（标题公式、3+5+2 标签、正文结构），纯函数
- selector     热点 → 选题（打分 + 重排 + LLM 角度生成）
- scriptwriter 选题 → 脚本（标题/正文/标签/封面）
- storyboard   脚本 → 分镜（List[Scene]，与 video 模块的交接面）
- prompt_builder 分镜 → MiniMax-H3 官方格式 prompt
"""

from __future__ import annotations

import logging
from pathlib import Path
from string import Template
from typing import Any

log = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def load_template(name: str, **values: Any) -> str:
    """读取 app/prompts 下的模板并填充占位符。

    用 string.Template 而不是 str.format：模板里有大段 JSON 示例，花括号会被
    format 当成占位符炸掉；Template 只认 $var，JSON 可以原样写在模板里。
    """
    path = PROMPTS_DIR / name
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        log.warning("prompt 模板缺失，回退为空模板: %s", path)
        raw = "$body"
    return Template(raw).safe_substitute(values)


def __getattr__(name: str) -> Any:
    """惰性导出，避免 __init__ 与子模块互相 import。"""
    exports = {
        "select_topics": ("selector", "select_topics"),
        "score_hotspots": ("selector", "score_hotspots"),
        "TopicDraft": ("selector", "TopicDraft"),
        "write_script": ("scriptwriter", "write_script"),
        "ScriptDraft": ("scriptwriter", "ScriptDraft"),
        "build_storyboard": ("storyboard", "build_storyboard"),
        "allocate_durations": ("storyboard", "allocate_durations"),
        "StoryboardDraft": ("storyboard", "StoryboardDraft"),
        "PROTAGONISTS": ("storyboard", "PROTAGONISTS"),
        "build_h3_prompt": ("prompt_builder", "build_h3_prompt"),
        "build_segment_prompt": ("prompt_builder", "build_segment_prompt"),
        "validate_prompt": ("prompt_builder", "validate_prompt"),
        "max_prompt_chars": ("prompt_builder", "max_prompt_chars"),
        "build_tags": ("caption", "build_tags"),
        "TagSet": ("caption", "TagSet"),
        "build_title": ("caption", "build_title"),
        "validate_title": ("caption", "validate_title"),
        "fix_title": ("caption", "fix_title"),
        "assemble_body": ("caption", "assemble_body"),
        "validate_body": ("caption", "validate_body"),
    }
    if name not in exports:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr = exports[name]
    import importlib

    module = importlib.import_module(f".{module_name}", __name__)
    return getattr(module, attr)
