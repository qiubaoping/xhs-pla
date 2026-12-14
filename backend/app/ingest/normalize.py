"""Turn raw feed entries into hotspot rows.

The interesting part is keyword extraction: English and Chinese need different
strategies, and the AI-relevant vocabulary has to be recognised by name because
model and company names are exactly the tokens worth surfacing to an editor.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

from ..models import Hotspot
from .fetcher import RawItem
from .sources import Source

# Tokens that look like news but carry no editorial signal.
EN_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "for", "with", "at",
    "by", "from", "as", "is", "are", "was", "were", "be", "been", "being", "it", "its",
    "this", "that", "these", "those", "we", "you", "they", "he", "she", "i", "our",
    "your", "their", "new", "now", "how", "why", "what", "when", "who", "can", "will",
    "just", "more", "most", "also", "into", "about", "after", "over", "than", "has",
    "have", "had", "not", "but", "s", "t", "says", "said", "new",
}

ZH_STOPWORDS = {
    "我们", "你们", "他们", "这个", "那个", "什么", "怎么", "为了", "因为", "所以",
    "但是", "而且", "如果", "就是", "可以", "已经", "还有", "并且", "以及", "这些",
    "那些", "这样", "那样", "一个", "进行", "通过", "表示", "认为", "目前", "记者",
    "报道", "来源", "编辑", "点击", "关注", "更多", "分享", "本文", "相关",
}

# Model and company names worth surfacing even when they are rare tokens.
AI_VOCAB = {
    "gpt", "chatgpt", "openai", "anthropic", "claude", "gemini", "google", "deepmind",
    "llama", "meta", "mistral", "cohere", "groq", "qwen", "tongyi", "deepseek",
    "doubao", "kimi", "moonshot", "zhipu", "glm", "minimax", "hailuo", "ernie",
    "wenxin", "yi", "baichuan", "minicpm", "internlm", "step", "sora", "runway",
    "midjourney", "stable-diffusion", "diffusers", "comfyui", "cursor", "copilot",
    "vllm", "ollama", "langchain", "llamaindex", "mcp", "rag", "agent", "agents",
    "transformer", "diffusion", "multimodal", "lora", "finetune", "inference",
    "gpu", "tpu", "hbm", "cuda", "triton", "vllm", "benchmark", "reasoning",
    "openai", "模型", "大模型", "智能体", "多模态", "推理", "开源", "算力", "训练",
    "微调", "提示词", "提示工程", "agent", "智能", "生成式", "人工智能", "机器学习",
    "深度学习", "神经网络", "向量", "知识库", "工作流", "自动化",
}

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-\.]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "spm", "from", "share_source", "share_medium", "ref", "referrer",
}


def canonical_url(url: str) -> str:
    """Strip tracking parameters so the same article from two feeds collapses."""
    if not url:
        return ""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

    parts = urlsplit(url)
    query = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", netloc, path, urlencode(sorted(query)), ""))


def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation and whitespace so titles can be compared."""
    lowered = title.lower()
    lowered = re.sub(r"[^\w\u4e00-\u9fff]+", "", lowered)
    return lowered


def extract_keywords(text: str, limit: int = 12) -> list[str]:
    """Pull editorial keywords out of a headline plus summary.

    English uses token frequency with a stopword list; Chinese uses 2-4 character
    n-grams because there is no whitespace to split on. Names from the AI
    vocabulary always survive the cut even when they are rare.
    """
    if not text:
        return []
    lowered = text.lower()
    scores: dict[str, float] = {}

    for token in _WORD_RE.findall(lowered):
        if token in EN_STOPWORDS or len(token) < 2:
            continue
        scores[token] = scores.get(token, 0.0) + 2.0
        if token in AI_VOCAB:
            scores[token] += 6.0

    for run in _CJK_RE.findall(text):
        for size in (4, 3, 2):
            for i in range(len(run) - size + 1):
                gram = run[i : i + size]
                if gram in ZH_STOPWORDS:
                    continue
                scores[gram] = scores.get(gram, 0.0) + (size - 1) * 0.6
                if gram in AI_VOCAB:
                    scores[gram] += 6.0

    if not scores:
        return []

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    keywords: list[str] = []
    for term, _score in ranked:
        # Drop n-grams already covered by a longer kept term.
        if any(term in kept and term != kept for kept in keywords):
            continue
        keywords.append(term)
        if len(keywords) >= limit:
            break
    return keywords


def extract_tags(keywords: list[str], limit: int = 8) -> list[str]:
    """Keep only the tags that map onto the AI vocabulary, plus the top keywords."""
    tags: list[str] = []
    for keyword in keywords:
        if keyword in AI_VOCAB and keyword not in tags:
            tags.append(keyword)
    for keyword in keywords:
        if len(tags) >= limit:
            break
        if keyword not in tags:
            tags.append(keyword)
    return tags[:limit]


def external_id_for(source: Source, item: RawItem) -> str:
    """Build a stable identifier so the same story is never inserted twice."""
    if item.guid:
        return f"{source.key}:{item.guid}"[:128]
    basis = canonical_url(item.url) or item.title
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()
    return f"{source.key}:{digest}"[:128]


def to_hotspot(source: Source, item: RawItem) -> Hotspot:
    """Map a raw feed entry onto an unsaved Hotspot row."""
    summary = item.summary or item.content or ""
    keywords = extract_keywords(f"{item.title} {summary}")
    return Hotspot(
        external_id=external_id_for(source, item),
        title=item.title[:512],
        url=item.url[:1024],
        source=source.key,
        source_name=source.name,
        lang=source.lang,
        summary=summary[:4000],
        content=(item.content or summary)[:8000],
        author=item.author[:128],
        published_at=item.published_at or datetime.now(timezone.utc),
        fetched_at=datetime.now(timezone.utc),
        keywords=keywords,
        tags=extract_tags(keywords),
        status="new",
    )
