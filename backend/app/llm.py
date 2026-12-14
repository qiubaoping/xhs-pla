from __future__ import annotations

import json
import logging
import re
from typing import Any, Protocol

import httpx

from .config import get_settings

log = logging.getLogger(__name__)


class LLMClient(Protocol):
    def chat(self, system: str, user: str, *, temperature: float = 0.7, max_tokens: int = 4096) -> str:
        """Return raw assistant text."""
        ...

    def chat_json(self, system: str, user: str, *, temperature: float = 0.3) -> dict[str, Any]:
        """Return a parsed JSON object; raises ValueError when the model does not emit valid JSON."""
        ...


def extract_json(text: str) -> dict[str, Any]:
    """Pull the first JSON object out of a model response.

    Models wrap JSON in ```json fences or prefix prose often enough that a bare
    json.loads() is too brittle to rely on.
    """
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    start = cleaned.find("{")
    if start == -1:
        raise ValueError(f"no JSON object in response: {text[:200]!r}")
    depth = 0
    in_str = False
    esc = False
    for i, ch in enumerate(cleaned[start:], start):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(cleaned[start : i + 1])
    raise ValueError(f"unbalanced JSON in response: {text[:200]!r}")


class HttpLLMClient:
    """OpenAI-compatible chat completions client."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def chat(self, system: str, user: str, *, temperature: float = 0.7, max_tokens: int = 4096) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()
                return data["choices"][0]["message"]["content"]
            except Exception as exc:  # network hiccups and 5xx are worth one more try
                last_err = exc
                log.warning("llm call failed (attempt %s/3): %s", attempt + 1, exc)
        raise RuntimeError(f"LLM request failed after 3 attempts: {last_err}")

    def chat_json(self, system: str, user: str, *, temperature: float = 0.3) -> dict[str, Any]:
        raw = self.chat(system, user, temperature=temperature)
        return extract_json(raw)


class MockLLMClient:
    """Offline deterministic LLM.

    The mock keys off a `mock_kind` marker inside the user prompt so each call site
    gets a structurally valid answer without a network round trip.
    """

    def chat(self, system: str, user: str, *, temperature: float = 0.7, max_tokens: int = 4096) -> str:
        return json.dumps(self._dispatch(user), ensure_ascii=False)

    def chat_json(self, system: str, user: str, *, temperature: float = 0.3) -> dict[str, Any]:
        return self._dispatch(user)

    def _dispatch(self, user: str) -> dict[str, Any]:
        low = user.lower()
        if "mock_kind=topic" in low:
            return {
                "title": "AI 热点速览：这条到底值不值得跟？",
                "angle": "不讲新闻，讲这条新闻对普通人的实际影响。",
                "hook": "三句话说清楚它为什么跟你有关。",
                "why_now": "热度正在爬升，现在入场还有窗口期。",
                "audience": "想用 AI 提效但不想看技术细节的职场人",
                "keywords": ["AI", "效率", "工具"],
                "heat_score": 80.0,
            }
        if "mock_kind=script" in low:
            return {
                "title": "这条 AI 消息，跟你有关系吗？",
                "body": "正文占位：这里写三段式的口语正文。\n\n第一段抛结论，第二段给理由，第三段引导评论。",
                "tags": ["AI", "人工智能", "AI工具", "效率提升", "职场", "科技"],
                "cover_title": "这条 AI 消息",
                "cover_subtitle": "跟你有关系吗",
                "cover_prompt": "一张竖版封面，深色科技感背景，中央留白，标题醒目",
                "scenes": [
                    {
                        "index": 1,
                        "duration": 8,
                        "narration": "这条消息，可能跟你每天的工作有关。",
                        "on_screen_text": "先说结论",
                        "visual_prompt": "竖屏，桌面特写，笔记本电脑亮着代码界面，暖色台灯，浅景深",
                        "ambience": "安静的室内环境音，远处轻微键盘声",
                        "sfx": "轻微的提示音",
                        "continuity": "固定主角：28 岁女性，黑色短发，米白色针织衫",
                        "b_roll_note": "开场钩子，节奏要快",
                    },
                    {
                        "index": 2,
                        "duration": 9,
                        "narration": "第一件事是它能省下多少时间，第二件事是它稳不稳定。",
                        "on_screen_text": "两点说清楚",
                        "visual_prompt": "竖屏，中景，主角手指向屏幕上的两栏对比表格，镜头缓慢推进",
                        "ambience": "室内环境音",
                        "sfx": "",
                        "continuity": "延续第 1 镜的主角与服装",
                        "b_roll_note": "信息密度段",
                    },
                ],
            }
        if "mock_kind=scene" in low:
            return {
                "scenes": [
                    {
                        "index": 1,
                        "duration": 7,
                        "narration": "这句是自动生成的占位口播。",
                        "on_screen_text": "重点",
                        "visual_prompt": "竖屏，简洁科技感画面",
                        "ambience": "轻微环境音",
                        "sfx": "",
                        "continuity": "",
                        "b_roll_note": "",
                    }
                ]
            }
        return {"result": "mock", "echo": user[:200]}


def get_llm() -> LLMClient:
    settings = get_settings()
    if settings.llm_backend == "http":
        if not settings.llm_api_key:
            raise RuntimeError("LLM_BACKEND=http but LLM_API_KEY is empty")
        return HttpLLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout)
    return MockLLMClient()