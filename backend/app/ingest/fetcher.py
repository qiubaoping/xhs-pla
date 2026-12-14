"""HTTP fetching plus standards-only RSS/Atom and JSON parsing.

No third-party feed library is used: RSS 2.0, Atom and the two JSON APIs are parsed
with the standard library only. Every fetch is bounded by a timeout and a small
number of retries, and a failing source never aborts the run.
"""

from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

from .sources import Source

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; xhs-pla/0.1; +https://github.com/qiubaoping/xhs-pla)"
DEFAULT_TIMEOUT = 20.0
MAX_ATTEMPTS = 3

_ATOM_NS = "{http://www.w3.org/2005/Atom}"
_DC_NS = "{http://purl.org/dc/elements/1.1/}"
_CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
_TAG_RE = re.compile(r"<[^>]+>")


class FetchError(RuntimeError):
    """Raised when a source cannot be fetched or parsed."""


@dataclass
class RawItem:
    """A normalized-but-source-agnostic feed entry."""

    title: str
    url: str = ""
    summary: str = ""
    content: str = ""
    author: str = ""
    published_at: datetime | None = None
    guid: str = ""
    extra: dict[str, Any] | None = None


def fetch_text(url: str, timeout: float = DEFAULT_TIMEOUT) -> str:
    """Fetch a URL, retrying transient failures, and return the decoded body."""
    last: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with httpx.Client(
                timeout=timeout,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
            ) as client:
                resp = client.get(url)
                resp.raise_for_status()
                return resp.text
        except Exception as exc:
            last = exc
            log.warning("fetch failed (%s/%s) %s: %s", attempt, MAX_ATTEMPTS, url, exc)
    raise FetchError(f"failed to fetch {url} after {MAX_ATTEMPTS} attempts: {last}")


def fetch_json(url: str, timeout: float = DEFAULT_TIMEOUT) -> Any:
    body = fetch_text(url, timeout=timeout)
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise FetchError(f"invalid JSON from {url}: {exc}") from exc


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", text)).strip()


def _parse_date(value: str | None) -> datetime | None:
    """Parse RFC822 and ISO8601 timestamps into an aware UTC datetime."""
    if not value:
        return None
    raw = value.strip()
    # RFC822, the RSS default, needs email.utils rather than fromisoformat.
    from email.utils import parsedate_to_datetime

    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        parsed = None
    if parsed is None:
        candidate = raw.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _text_of(node: ET.Element, *paths: str) -> str:
    for path in paths:
        found = node.find(path)
        if found is not None:
            if found.text and found.text.strip():
                return found.text.strip()
            # Atom <content src=...> style entries carry the payload in an attribute.
            for value in found.attrib.values():
                if value:
                    return value
    return ""


def parse_feed(xml_text: str) -> list[RawItem]:
    """Parse an RSS 2.0 or Atom document into RawItem objects.

    Namespaces are stripped before matching so RSS 1.0 (RDF) and Atom feeds work
    with the same code path.
    """
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        raise FetchError(f"malformed feed XML: {exc}") from exc

    tag = root.tag.split("}")[-1]
    entries: list[ET.Element] = []
    if tag == "rss":
        channel = root.find("channel")
        if channel is not None:
            entries = channel.findall("item")
    elif tag == "feed":
        entries = root.findall(f"{_ATOM_NS}entry") or root.findall("entry")
    elif tag == "RDF":
        ns = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
        items = root.findall(f"{ns}item")
        entries = items or root.findall("item")

    items: list[RawItem] = []
    for entry in entries:
        title = _clean(_text_of(entry, "title", f"{_ATOM_NS}title"))
        if not title:
            continue
        link = _text_of(entry, "link")
        if not link:
            for node in entry.findall(f"{_ATOM_NS}link"):
                rel = node.attrib.get("rel", "alternate")
                if rel == "alternate" and node.attrib.get("href"):
                    link = node.attrib["href"]
                    break
        if not link:
            link = entry.findtext("guid", "") or ""

        summary = _clean(
            _text_of(entry, "description", f"{_ATOM_NS}summary", f"{_ATOM_NS}content")
        )
        content = _clean(_text_of(entry, f"{_CONTENT_NS}encoded", f"{_ATOM_NS}content"))
        author = _clean(
            _text_of(entry, f"{_DC_NS}creator", "author", f"{_ATOM_NS}author/{_ATOM_NS}name")
        )
        if not author:
            author_node = entry.find(f"{_ATOM_NS}author")
            if author_node is not None:
                author = _clean(author_node.findtext(f"{_ATOM_NS}name", ""))

        published = _parse_date(
            _text_of(entry, "pubDate", f"{_DC_NS}date", f"{_ATOM_NS}published", f"{_ATOM_NS}updated")
        )
        guid = _text_of(entry, "guid", f"{_ATOM_NS}id")

        items.append(
            RawItem(
                title=title,
                url=link.strip(),
                summary=summary,
                content=content or summary,
                author=author,
                published_at=published,
                guid=guid.strip(),
            )
        )
    return items


def parse_hn_algolia(payload: Any) -> list[RawItem]:
    """Turn a Hacker News Algolia search response into RawItem objects."""
    hits = payload.get("hits", []) if isinstance(payload, dict) else []
    items: list[RawItem] = []
    for hit in hits:
        title = _clean(hit.get("title") or hit.get("story_title"))
        if not title:
            continue
        story_id = hit.get("objectID", "")
        url = hit.get("url") or hit.get("story_url") or f"https://news.ycombinator.com/item?id={story_id}"
        points = hit.get("points")
        comments = hit.get("num_comments")
        items.append(
            RawItem(
                title=title,
                url=url,
                summary=_clean(hit.get("story_text")) or f"{points or 0} points, {comments or 0} comments",
                content=_clean(hit.get("story_text")),
                author=_clean(hit.get("author")),
                published_at=_parse_date(hit.get("created_at")),
                guid=f"hn:{story_id}",
                extra={"points": points or 0, "comments": comments or 0},
            )
        )
    return items


def parse_github_search(payload: Any) -> list[RawItem]:
    """Turn a GitHub repository search response into RawItem objects."""
    repos = payload.get("items", []) if isinstance(payload, dict) else []
    items: list[RawItem] = []
    for repo in repos:
        full_name = repo.get("full_name", "")
        if not full_name:
            continue
        stars = repo.get("stargazers_count", 0)
        items.append(
            RawItem(
                title=full_name,
                url=repo.get("html_url", ""),
                summary=_clean(repo.get("description")),
                content=_clean(repo.get("description")),
                author=_clean(repo.get("owner", {}).get("login")),
                published_at=_parse_date(repo.get("created_at")),
                guid=f"gh:{full_name}",
                extra={"stars": stars, "forks": repo.get("forks_count", 0)},
            )
        )
    return items


def fetch_source(
    source: Source,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    url: str | None = None,
) -> list[RawItem]:
    """Fetch and parse one source. Raises FetchError when the source is unusable.

    `url` overrides the registered URL, which is how date-dependent queries
    such as the GitHub trending search get a real cutoff date.
    """
    target = url or source.url
    if source.kind == "hn_algolia":
        return parse_hn_algolia(fetch_json(target, timeout=timeout))
    if source.kind == "github_search":
        return parse_github_search(fetch_json(target, timeout=timeout))
    if source.kind == "html":
        raise FetchError(f"source {source.key} has no feed endpoint (html fallback not implemented)")
    return parse_feed(fetch_text(target, timeout=timeout))
