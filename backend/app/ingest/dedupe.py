"""Deduplication across feeds.

The same story routinely arrives from three different feeds with three different
headlines. Two signals catch them: an identical canonical URL, and a near-identical
normalized title.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from .fetcher import RawItem
from .normalize import canonical_url, normalize_title
from .sources import Source

TITLE_SIMILARITY_THRESHOLD = 0.85

_STOP_WORDS = {
    "the", "a", "an", "and", "of", "to", "in", "on", "for", "with", "new", "is", "are",
}


@dataclass
class DedupeResult:
    kept: list[RawItem]
    duplicates: list[RawItem]


def _tokens(title: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", title.lower()) if t not in _STOP_WORDS}


def title_similarity(a: str, b: str) -> float:
    """Combine character similarity with token overlap.

    Character similarity alone confuses short Chinese titles, and token overlap
    alone fails on Chinese because there are no spaces. Taking the maximum of the
    two handles both languages.
    """
    na, nb = normalize_title(a), normalize_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0

    char_ratio = SequenceMatcher(None, na, nb).ratio()

    ta, tb = _tokens(a), _tokens(b)
    if ta and tb:
        jaccard = len(ta & tb) / len(ta | tb)
    else:
        jaccard = 0.0

    return max(char_ratio, jaccard)


def dedupe_items(items: list[RawItem], source: Source) -> DedupeResult:
    """Remove duplicates inside a single source's batch.

    `source` is used to keep the strongest copy: when two entries collide, the one
    with more text wins, because a truncated headline carries less editorial signal.
    """
    kept: list[RawItem] = []
    duplicates: list[RawItem] = []
    by_url: dict[str, int] = {}

    for item in items:
        url = canonical_url(item.url)
        if url and url in by_url:
            duplicates.append(item)
            continue

        duplicate_of = None
        for index, existing in enumerate(kept):
            if title_similarity(existing.title, item.title) >= TITLE_SIMILARITY_THRESHOLD:
                duplicate_of = index
                break

        if duplicate_of is None:
            kept.append(item)
            if url:
                by_url[url] = len(kept) - 1
        else:
            existing = kept[duplicate_of]
            if len(item.content) > len(existing.content):
                kept[duplicate_of] = item
                if url:
                    by_url[url] = duplicate_of
            duplicates.append(existing if len(item.content) > len(existing.content) else item)

    return DedupeResult(kept=kept, duplicates=duplicates)
