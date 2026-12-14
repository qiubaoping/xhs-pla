"""Registry of AI hotspot sources.

Every entry here was probed against the live network before being added, and the
probe result is recorded in `note`. Sources that fail are kept but disabled rather
than deleted, so the reason a source is missing from a run stays visible instead of
silently shrinking coverage.

The probe findings that shaped this registry:

* Anthropic publishes no RSS feed (both /rss.xml and /news/rss.xml return 404).
* export.arxiv.org rejects requests with 403; rss.arxiv.org serves the same feeds.
* marktechpost.com is behind a bot wall and answers 403.
* huggingface.co/blog/feed.xml and news.google.com were unreachable from this host.
* news.ycombinator.com/rss is unreachable; hnrss.org serves the same content.
* 机器之心 and 36氪 return HTML pages at their /rss and /feed paths, not feeds.
* deepmind.google serves its feed gzip-encoded, so the HTTP client must decompress it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class Source:
    """One upstream feed or API that can yield hotspots."""

    key: str
    name: str
    url: str
    lang: str
    kind: str
    weight: float
    enabled: bool = True
    note: str = ""
    homepage: str = ""
    # Minimum AI-relevance a title must reach to enter the pool. General-purpose
    # tech feeds carry plenty of non-AI news, so they need a higher bar than
    # feeds that are already AI-only.
    min_relevance: float = 0.0
    # Sources that publish an archive rather than a feed of recent news need a
    # shorter window than the default.
    max_age_days: int | None = None


# --- English ---------------------------------------------------------------
EN_SOURCES: tuple[Source, ...] = (
    Source(
        key="openai",
        name="OpenAI News",
        url="https://openai.com/news/rss.xml",
        lang="en",
        kind="rss",
        weight=9.5,
        note="probe: HTTP 200, RSS 2.0, ~1450 entries (full archive, not recent news)",
        max_age_days=14,
        homepage="https://openai.com/news/",
    ),
    Source(
        key="deepmind",
        name="Google DeepMind Blog",
        url="https://deepmind.google/blog/rss.xml",
        lang="en",
        kind="rss",
        weight=9.0,
        note="probe: HTTP 200 but gzip-encoded body; client must decompress",
        homepage="https://deepmind.google/blog/",
    ),
    Source(
        key="google_ai",
        name="Google AI Blog",
        url="https://blog.google/technology/ai/rss/",
        lang="en",
        kind="rss",
        weight=8.0,
        note="probe: HTTP 200, Atom, 20 entries",
        homepage="https://blog.google/technology/ai/",
    ),
    Source(
        key="techcrunch_ai",
        name="TechCrunch AI",
        url="https://techcrunch.com/category/artificial-intelligence/feed/",
        lang="en",
        kind="rss",
        weight=8.0,
        note="probe: HTTP 200, RSS, 20 entries",
        homepage="https://techcrunch.com/category/artificial-intelligence/",
    ),
    Source(
        key="verge",
        name="The Verge",
        url="https://www.theverge.com/rss/index.xml",
        lang="en",
        kind="rss",
        weight=7.5,
        note="probe: HTTP 200, Atom, 10 entries (category feed path is blocked)",
        min_relevance=0.35,
        homepage="https://www.theverge.com/ai-artificial-intelligence",
    ),
    Source(
        key="arxiv_ai",
        name="arXiv cs.AI",
        url="https://rss.arxiv.org/rss/cs.AI",
        lang="en",
        kind="rss",
        weight=8.5,
        note="probe: HTTP 200 via rss.arxiv.org; export.arxiv.org answers 403",
        max_age_days=14,
        homepage="https://arxiv.org/list/cs.AI/recent",
    ),
    Source(
        key="arxiv_lg",
        name="arXiv cs.LG",
        url="https://rss.arxiv.org/rss/cs.LG",
        lang="en",
        kind="rss",
        weight=8.0,
        note="probe: HTTP 200 via rss.arxiv.org",
        max_age_days=14,
        homepage="https://arxiv.org/list/cs.LG/recent",
    ),
    Source(
        key="bair",
        name="Berkeley AI Research",
        url="https://bair.berkeley.edu/blog/feed.xml",
        lang="en",
        kind="rss",
        weight=6.5,
        note="probe: HTTP 200, Atom, 6 entries",
        homepage="https://bair.berkeley.edu/blog/",
    ),
    Source(
        key="hn",
        name="Hacker News (AI)",
        url="https://hn.algolia.com/api/v1/search_by_date?query=AI&tags=story&numericFilters=points%3E80&hitsPerPage=50",
        lang="en",
        kind="hn_algolia",
        weight=8.0,
        note="probe: HTTP 200 JSON; engagement signal (points) is available here",
        max_age_days=7,
        homepage="https://news.ycombinator.com/",
    ),
    Source(
        key="github_trending",
        name="GitHub Trending (AI repos)",
        url="https://api.github.com/search/repositories?q=stars:%3E300+created:%3E{since}&sort=stars&order=desc&per_page=50",
        lang="en",
        kind="github_search",
        weight=7.0,
        note="probe: HTTP 200 JSON; star count is the engagement signal",
        max_age_days=14,
        homepage="https://github.com/trending",
    ),
    Source(
        key="anthropic",
        name="Anthropic News",
        url="https://www.anthropic.com/news",
        lang="en",
        kind="html",
        weight=9.0,
        enabled=False,
        note="disabled: Anthropic publishes no RSS feed (/rss.xml and /news/rss.xml both 404)",
        homepage="https://www.anthropic.com/news",
    ),
    Source(
        key="huggingface",
        name="Hugging Face Blog",
        url="https://huggingface.co/blog/feed.xml",
        lang="en",
        kind="rss",
        weight=7.0,
        enabled=False,
        note="disabled: connection unreachable from this host",
        homepage="https://huggingface.co/blog",
    ),
    Source(
        key="marktechpost",
        name="MarkTechPost",
        url="https://marktechpost.com/feed/",
        lang="en",
        kind="rss",
        weight=5.5,
        enabled=False,
        note="disabled: bot wall returns HTTP 403",
        homepage="https://marktechpost.com/",
    ),
)

# --- Chinese ---------------------------------------------------------------
ZH_SOURCES: tuple[Source, ...] = (
    Source(
        key="qbitai",
        name="量子位",
        url="https://www.qbitai.com/feed",
        lang="zh",
        kind="rss",
        weight=9.0,
        note="probe: HTTP 200, RSS, 10 entries",
        homepage="https://www.qbitai.com/",
    ),
    Source(
        key="infoq_cn",
        name="InfoQ 中文",
        url="https://www.infoq.cn/feed",
        lang="zh",
        kind="rss",
        weight=7.5,
        note="probe: HTTP 200, Atom, 20 entries",
        homepage="https://www.infoq.cn/",
    ),
    Source(
        key="ithome",
        name="IT之家",
        url="https://www.ithome.com/rss/",
        lang="zh",
        kind="rss",
        weight=6.5,
        note="probe: HTTP 200, RSS, 60 entries; general tech feed, filtered by AI relevance",
        min_relevance=0.5,
        homepage="https://www.ithome.com/",
    ),
    Source(
        key="sspai",
        name="少数派",
        url="https://sspai.com/feed",
        lang="zh",
        kind="rss",
        weight=6.0,
        note="probe: HTTP 200, RSS, 10 entries; efficiency tools angle",
        min_relevance=0.3,
        homepage="https://sspai.com/",
    ),
    Source(
        key="jiqizhixin",
        name="机器之心",
        url="https://www.jiqizhixin.com/rss",
        lang="zh",
        kind="html",
        weight=9.0,
        enabled=False,
        note="disabled: returns an HTML page instead of a feed",
        homepage="https://www.jiqizhixin.com/",
    ),
    Source(
        key="36kr",
        name="36氪",
        url="https://36kr.com/feed",
        lang="zh",
        kind="html",
        weight=6.0,
        enabled=False,
        note="disabled: returns an HTML page instead of a feed",
        homepage="https://36kr.com/",
    ),
    Source(
        key="xinzhiyuan",
        name="新智元",
        url="https://www.xinzhiyuan.com/rss",
        lang="zh",
        kind="rss",
        weight=8.0,
        enabled=False,
        note="disabled: connection unreachable from this host",
        homepage="https://www.xinzhiyuan.com/",
    ),
)

ALL_SOURCES: tuple[Source, ...] = EN_SOURCES + ZH_SOURCES

_BY_KEY: dict[str, Source] = {s.key: s for s in ALL_SOURCES}


def resolved_url(source: Source, now: datetime | None = None) -> str:
    """Expand the placeholders a source URL may carry.

    The GitHub trending query needs a real cutoff date, otherwise the search API
    rejects it with a 422.
    """
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=14)).date().isoformat()
    return source.url.replace("{since}", since).replace("{today}", now.date().isoformat())


def get_source(key: str) -> Source | None:
    return _BY_KEY.get(key)


def select_sources(
    lang: str = "all",
    keys: list[str] | None = None,
    include_disabled: bool = False,
) -> list[Source]:
    """Resolve the sources a refresh should hit.

    `lang` accepts "all", "zh" or "en". `keys` restricts to an explicit subset;
    unknown keys are ignored so a stale UI selection cannot break a refresh.
    """
    if keys:
        chosen = [_BY_KEY[k] for k in keys if k in _BY_KEY]
    else:
        chosen = list(ALL_SOURCES)

    if lang in ("zh", "en"):
        chosen = [s for s in chosen if s.lang == lang]

    if not include_disabled:
        chosen = [s for s in chosen if s.enabled]

    return chosen
