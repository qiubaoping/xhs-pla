"""Tests for hotspot ingestion.

Nothing here touches the network: feeds and API responses are supplied as local
fixtures, and the fetcher is monkeypatched where a refresh is exercised.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.ingest import pipeline
from app.ingest.dedupe import dedupe_items, title_similarity
from app.ingest.fetcher import (
    RawItem,
    parse_feed,
    parse_github_search,
    parse_hn_algolia,
)
from app.ingest.normalize import (
    canonical_url,
    extract_keywords,
    external_id_for,
    normalize_title,
    to_hotspot,
)
from app.ingest.ranker import score_item
from app.ingest.sources import Source, select_sources

RSS_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Demo Feed</title>
  <item>
    <title>OpenAI ships a new reasoning model</title>
    <link>https://example.com/a?utm_source=rss&amp;utm_campaign=x</link>
    <description>A short summary about reasoning models.</description>
    <guid>demo-guid-1</guid>
    <pubDate>Mon, 08 Dec 2026 10:00:00 +0000</pubDate>
    <author>Demo Author</author>
  </item>
  <item>
    <title>Another entry about AI inference cost</title>
    <link>https://example.com/b</link>
    <description>Cost drops are discussed here.</description>
    <guid>demo-guid-2</guid>
    <pubDate>2026-12-09T08:30:00Z</pubDate>
  </item>
</channel></rss>
"""

ATOM_FIXTURE = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom Demo</title>
  <entry>
    <title>Quantum bits</title>
    <link rel="alternate" href="https://example.com/atom-1"/>
    <id>atom-1</id>
    <summary>Entry summary</summary>
    <updated>2026-12-10T06:00:00Z</updated>
    <author><name>Atom Author</name></author>
  </entry>
</feed>
"""

HN_FIXTURE = {
    "hits": [
        {
            "objectID": "12345",
            "title": "Show HN: A local AI agent runtime",
            "url": "https://example.com/hn",
            "points": 320,
            "num_comments": 44,
            "author": "hnuser",
            "created_at": "2026-12-11T09:00:00Z",
            "story_text": "<p>Some story text</p>",
        }
    ]
}

GITHUB_FIXTURE = {
    "items": [
        {
            "full_name": "acme/ai-toolkit",
            "html_url": "https://github.com/acme/ai-toolkit",
            "description": "A toolkit for AI workflows",
            "stargazers_count": 1500,
            "forks_count": 40,
            "created_at": "2026-12-01T00:00:00Z",
            "owner": {"login": "acme"},
        }
    ]
}

SOURCE = Source(
    key="demo",
    name="Demo Feed",
    url="https://example.com/feed",
    lang="en",
    kind="rss",
    weight=8.0,
)


# --- parsing ---------------------------------------------------------------


def test_parse_rss_2_0() -> None:
    items = parse_feed(RSS_FIXTURE)
    assert len(items) == 2
    assert items[0].title == "OpenAI ships a new reasoning model"
    assert items[0].guid == "demo-guid-1"
    assert items[0].author == "Demo Author"


def test_parse_atom() -> None:
    items = parse_feed(ATOM_FIXTURE)
    assert len(items) == 1
    assert items[0].title == "Quantum bits"
    assert items[0].url == "https://example.com/atom-1"
    assert items[0].author == "Atom Author"


def test_parse_dates_in_both_formats() -> None:
    items = parse_feed(RSS_FIXTURE)
    assert items[0].published_at == datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
    assert items[1].published_at == datetime(2026, 12, 9, 8, 30, tzinfo=timezone.utc)


def test_parse_malformed_feed_raises() -> None:
    from app.ingest.fetcher import FetchError

    with pytest.raises(FetchError):
        parse_feed("<rss><channel><item>")


def test_parse_hn_payload() -> None:
    items = parse_hn_algolia(HN_FIXTURE)
    assert len(items) == 1
    assert items[0].guid == "hn:12345"
    assert items[0].extra["points"] == 320


def test_parse_github_payload() -> None:
    items = parse_github_search(GITHUB_FIXTURE)
    assert len(items) == 1
    assert items[0].guid == "gh:acme/ai-toolkit"
    assert items[0].extra["stars"] == 1500


# --- normalization ---------------------------------------------------------


def test_canonical_url_strips_tracking_params() -> None:
    url = "https://WWW.Example.com/post/?utm_source=rss&utm_campaign=x&id=7#frag"
    assert canonical_url(url) == "https://example.com/post?id=7"


def test_normalize_title_strips_punctuation() -> None:
    assert normalize_title("Hello, World! 你好") == "helloworld你好"


def test_external_id_is_stable() -> None:
    item = RawItem(title="T", url="https://example.com/x", guid="g1")
    first = external_id_for(SOURCE, item)
    assert first == external_id_for(SOURCE, RawItem(title="other", url="", guid="g1"))
    without_guid = external_id_for(SOURCE, RawItem(title="T", url="https://example.com/x"))
    assert without_guid == external_id_for(SOURCE, RawItem(title="T", url="https://example.com/x"))


def test_to_hotspot_maps_fields() -> None:
    item = RawItem(
        title="OpenAI ships reasoning model",
        url="https://example.com/a",
        summary="Reasoning models are here.",
        published_at=datetime(2026, 12, 8, tzinfo=timezone.utc),
        guid="g1",
    )
    hotspot = to_hotspot(SOURCE, item)
    assert hotspot.external_id == "demo:g1"
    assert hotspot.source == "demo"
    assert hotspot.lang == "en"
    assert hotspot.status == "new"
    assert "openai" in hotspot.keywords


def test_extract_keywords_english() -> None:
    keywords = extract_keywords("OpenAI ships a new reasoning model for developers")
    assert "openai" in keywords
    assert "the" not in keywords


def test_extract_keywords_chinese() -> None:
    keywords = extract_keywords("国产大模型开源，推理成本大幅下降")
    assert any("大模型" in k or "推理" in k or "开源" in k for k in keywords)


# --- dedupe ----------------------------------------------------------------


def test_title_similarity_detects_near_duplicates() -> None:
    assert title_similarity("OpenAI ships a new model", "OpenAI ships a new model.") > 0.9
    assert title_similarity("OpenAI ships a model", "Anthropic releases a chatbot") < 0.5


def test_dedupe_items_collapses_same_url() -> None:
    items = [
        RawItem(title="First", url="https://example.com/x?utm_source=a"),
        RawItem(title="Second", url="https://example.com/x"),
    ]
    result = dedupe_items(items, SOURCE)
    assert len(result.kept) == 1
    assert len(result.duplicates) == 1


def test_dedupe_items_collapses_near_identical_titles() -> None:
    items = [
        RawItem(title="OpenAI ships a new reasoning model", url="https://example.com/a"),
        RawItem(title="OpenAI ships a new reasoning model!", url="https://example.com/b"),
    ]
    result = dedupe_items(items, SOURCE)
    assert len(result.kept) == 1


# --- ranking ---------------------------------------------------------------


def _item(published_at: datetime, points: int = 0) -> RawItem:
    return RawItem(
        title="AI model release",
        url="https://example.com/x",
        published_at=published_at,
        extra={"points": points},
    )


def test_fresher_item_scores_higher() -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    fresh, _, _ = score_item(SOURCE, _item(now - timedelta(hours=1)), now=now)
    old, _, _ = score_item(SOURCE, _item(now - timedelta(days=7)), now=now)
    assert fresh > old


def test_engagement_raises_score() -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    quiet, _, _ = score_item(SOURCE, _item(now - timedelta(hours=2), points=1), now=now)
    loud, _, _ = score_item(SOURCE, _item(now - timedelta(hours=2), points=500), now=now)
    assert loud > quiet


def test_score_breakdown_has_four_components() -> None:
    _, _, breakdown = score_item(SOURCE, _item(datetime.now(timezone.utc)))
    assert set(breakdown) == {"freshness", "authority", "engagement", "relevance"}


def test_relevance_detects_ai_terms() -> None:
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    ai, _, _ = score_item(SOURCE, RawItem(title="OpenAI releases a model", published_at=now), now=now)
    other, _, _ = score_item(SOURCE, RawItem(title="Weather report", published_at=now), now=now)
    assert ai > other


# --- source registry -------------------------------------------------------


def test_registry_has_both_languages() -> None:
    assert len(select_sources(lang="zh")) > 0
    assert len(select_sources(lang="en")) > 0
    assert len(select_sources(lang="all")) > len(select_sources(lang="en"))


def test_disabled_sources_are_excluded() -> None:
    keys = {s.key for s in select_sources(lang="all")}
    assert "anthropic" not in keys
    assert "openai" in keys


def test_unknown_keys_are_ignored() -> None:
    assert select_sources(keys=["does-not-exist"]) == []


# --- pipeline --------------------------------------------------------------


def test_refresh_creates_and_updates(monkeypatch, db) -> None:
    items = [
        RawItem(
            title="OpenAI ships a new reasoning model",
            url="https://example.com/a",
            summary="Reasoning models.",
            published_at=datetime.now(timezone.utc),
            guid="g1",
        )
    ]

    def fake_fetch(source, **kwargs):
        return list(items)

    monkeypatch.setattr(pipeline, "fetch_source", fake_fetch)

    first = pipeline.refresh_hotspots(db, keys=["openai"])
    assert first["created"] == 1
    assert first["updated"] == 0

    second = pipeline.refresh_hotspots(db, keys=["openai"])
    assert second["created"] == 0
    assert second["updated"] == 1


def test_refresh_survives_a_failing_source(monkeypatch, db) -> None:
    from app.ingest.fetcher import FetchError

    def fake_fetch(source, **kwargs):
        if source.key == "openai":
            raise FetchError("boom")
        return [RawItem(title="ok", url="https://example.com/z", guid="z1")]

    monkeypatch.setattr(pipeline, "fetch_source", fake_fetch)
    summary = pipeline.refresh_hotspots(db, keys=["openai", "techcrunch_ai"])
    assert "openai" in summary["failed_sources"]
    assert summary["created"] == 1


# --- API -------------------------------------------------------------------


def test_hotspots_api(client, db) -> None:
    from app.models import Hotspot

    db.add(
        Hotspot(
            external_id="api-1",
            title="API seeded hotspot",
            url="https://example.com/api",
            source="demo",
            source_name="Demo",
            lang="en",
            heat_score=70.0,
            status="new",
        )
    )
    db.commit()

    listing = client.get("/api/hotspots", params={"lang": "en"})
    assert listing.status_code == 200, listing.text
    assert listing.json()["total"] >= 1

    stats = client.get("/api/hotspots/stats")
    assert stats.status_code == 200
    assert stats.json()["total"] >= 1


def test_hotspot_select_creates_topic(client, db) -> None:
    from app.models import Hotspot, Topic

    db.add(
        Hotspot(
            external_id="api-2",
            title="Selectable hotspot",
            source="demo",
            source_name="Demo",
            lang="zh",
            heat_score=50.0,
            status="new",
        )
    )
    db.commit()
    hotspot_id = db.query(Hotspot).filter(Hotspot.external_id == "api-2").one().id

    resp = client.post(f"/api/hotspots/{hotspot_id}/select")
    assert resp.status_code == 200, resp.text
    topic_id = resp.json()["topic_id"]
    assert db.query(Topic).filter(Topic.id == topic_id).count() == 1


def test_hotspot_patch_updates_status(client, db) -> None:
    from app.models import Hotspot

    db.add(
        Hotspot(
            external_id="api-3",
            title="Patchable",
            source="demo",
            source_name="Demo",
            lang="en",
            heat_score=10.0,
            status="new",
        )
    )
    db.commit()
    hotspot_id = db.query(Hotspot).filter(Hotspot.external_id == "api-3").one().id

    resp = client.patch(f"/api/hotspots/{hotspot_id}", json={"status": "ignored"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "ignored"


def test_hotspot_missing_returns_404(client) -> None:
    resp = client.post("/api/hotspots/999999/select")
    assert resp.status_code == 404
