"""Discourse governance-forum adapter.

Governance forums are primary sources for protocol-level catalysts. The adapter
reads public JSON endpoints and matches topics to configured asset terms.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional
from urllib.parse import quote

from ..config import CACHE_TTL
from .http import CachedClient, ProviderError


def latest_url(host: str) -> str:
    return f"https://{host}/latest.json?order=created"


def topic_url(host: str, topic: dict) -> str:
    slug = topic.get("slug") or ""
    topic_id = topic.get("id")
    if slug:
        return f"https://{host}/t/{quote(slug)}/{topic_id}"
    return f"https://{host}/t/{topic_id}"


def fetch_topics(client: CachedClient, host: str, related_asset_ids: Optional[list[str]] = None) -> list[dict]:
    result = client.get(
        "governance",
        latest_url(host),
        ttl=CACHE_TTL["governance"],
        headers={"Accept": "application/json"},
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    topics = ((payload.get("topic_list") or {}).get("topics") or [])
    if not isinstance(topics, list):
        raise ProviderError(f"Discourse returned no topics for {host}")
    return topics


def summarize(
    topics: list[dict],
    terms: Iterable[str],
    host: str,
    days: int = 30,
    now: Optional[datetime] = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    terms = tuple(t.lower() for t in terms if t)
    matched = []
    for topic in topics:
        title = (topic.get("title") or "").lower()
        if not any(term in title for term in terms):
            continue
        created = topic.get("created_at")
        if created:
            try:
                parsed = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if parsed < cutoff:
                    continue
            except ValueError:
                pass
        matched.append(topic)

    executed = sum(1 for t in matched if "executed" in (t.get("title") or "").lower())
    return {
        "topics_30d": len(matched),
        "executed_30d": executed,
        "topics": [
            {
                "title": t.get("title"),
                "created_at": t.get("created_at"),
                "posts": t.get("posts_count"),
                "views": t.get("views"),
                "url": topic_url(host, t),
            }
            for t in matched[:5]
        ],
    }
