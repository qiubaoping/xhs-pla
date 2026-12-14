from __future__ import annotations

import hashlib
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
    gets a structurally valid answer without a network round trip. Answers vary with a
    hash of the prompt, otherwise every hotspot would produce an identical topic and
    the workbench would look broken rather than empty.
    """

    def chat(self, system: str, user: str, *, temperature: float = 0.7, max_tokens: int = 4096) -> str:
        return json.dumps(self._dispatch(user), ensure_ascii=False)

    def chat_json(self, system: str, user: str, *, temperature: float = 0.3) -> dict[str, Any]:
        return self._dispatch(user)

    @staticmethod
    def _seed(user: str) -> int:
        return int(hashlib.sha1((user or "").encode("utf-8")).hexdigest()[:8], 16)

    @staticmethod
    def _topic_title(user: str) -> str:
        """Pull the source headline out of the prompt so the mock can refer to it."""
        match = re.search(r"(?:标题|热点|标题：|topic_title)\s*[:：]\s*(.+)", user)
        if match:
            line = match.group(1).strip().splitlines()[0]
            return line[:40]
        return "这条 AI 消息"

    def _dispatch(self, user: str) -> dict[str, Any]:
        low = user.lower()
        if "mock_kind=topic" in low:
            return self._topic(user)
        if "mock_kind=script" in low:
            return self._script(user)
        if "mock_kind=scene" in low:
            return self._scene(user)
        return {"result": "mock", "echo": user[:200]}

    def _topic(self, user: str) -> dict[str, Any]:
        seed = self._seed(user)
        event = self._topic_title(user)
        angles = [
            ("不讲新闻，讲这条消息对普通人的实际影响。", "先说结论：跟你有没有关系，取决于你是不是要交作业。"),
            ("从一次踩坑切进去，讲清楚它到底省不省事。", "先说结论：省时间是真的，但有前提条件。"),
            ("把它翻译成明天就能用的一个动作。", "先说结论：值得试，但别一上来就压核心流程。"),
        ]
        angle, hook = angles[seed % len(angles)]
        return {
            "title": f"{event[:18]}，跟你有什么关系？",
            "angle": angle,
            "hook": hook,
            "why_now": "热度正在爬升，现在入场还有窗口期。",
            "audience": "想用 AI 提效但不想看技术细节的职场人",
            "keywords": ["AI", "效率", "工具"],
            "heat_score": 80.0,
        }

    def _script(self, user: str) -> dict[str, Any]:
        seed = self._seed(user)
        event = self._topic_title(user)
        bodies = [
            [
                f"先说结论：{event[:20]}，这件事值得你花两分钟看完。",
                "为什么是现在：热度刚起来，同行还在观望。",
                "第一，它真正改变的是你最烦的那一步，不是炫技。",
                "第二，别指望它替你做判断，判断还是你的活。",
                "先收藏，等你真要动手那天再翻出来照着做。",
                "你现在最想拿AI替掉手头哪一步？",
            ],
            [
                f"先说结论：{event[:20]}，最该改的不是工具，是流程。",
                "为什么是现在：已经有团队跑出结果了。",
                "第一，先把重复的那一步交给它，别整段流程一起上。",
                "第二，出错的责任要提前说清楚，不然没人敢用。",
                "先收藏起来，真要用的时候再翻出来。",
                "你已经在用哪一类AI工具？评论区说说。",
            ],
        ]
        body_lines = bodies[seed % len(bodies)]
        return {
            "title": f"{event[:16]}，跟你有什么关系？",
            "body": "\n\n".join(body_lines),
            "tags": ["AI", "人工智能", "AI工具", "效率提升", "职场", "科技", "AI教程", "AI用法", "AI热点", "AI速递"],
            "cover_title": "这条AI消息",
            "cover_subtitle": "跟你有关系吗",
            "cover_prompt": "竖版 3:4 封面，深色科技感背景，上三分之一是醒目的中文字标题，中间三分之一是关键数字，下三分之一留白，极简干净不要花哨元素",
            "scenes": [],
        }

    def _scene(self, user: str) -> dict[str, Any]:
        seed = self._seed(user)
        narrations = [
            "先说结论，这条消息跟你有关。",
            "第一件事是它能省下多少时间。",
            "第二件事是它稳不稳定。",
            "所以要先拿一件小事试一周。",
            "先收藏，你最想替掉哪一步？",
        ]
        count = 5
        try:
            match = re.search(r"镜头数[：:]\s*(\d+)", user)
            if match:
                count = max(1, min(10, int(match.group(1))))
        except (TypeError, ValueError):
            pass
        offset = seed % max(1, len(narrations))
        scenes = []
        for index in range(count):
            scenes.append(
                {
                    "index": index + 1,
                    "duration": 9,
                    "narration": narrations[(offset + index) % len(narrations)],
                    "on_screen_text": ["先说结论", "关键一点", "为什么是现在", "怎么试", "你用哪个？"][index % 5],
                    "visual_prompt": "",
                    "ambience": "",
                    "sfx": "",
                    "continuity": "",
                    "b_roll_note": "",
                }
            )
        return {"scenes": scenes}


def get_llm() -> LLMClient:
    settings = get_settings()
    if settings.llm_backend == "http":
        if not settings.llm_api_key:
            raise RuntimeError("LLM_BACKEND=http but LLM_API_KEY is empty")
        return HttpLLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout)
    return MockLLMClient()