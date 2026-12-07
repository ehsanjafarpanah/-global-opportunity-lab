"""Reddit archive adapter via Arctic Shift.

Direct Reddit access is blocked from some networks (HTTP 451/403). Arctic Shift
is an independent archive: data can lag and engagement counts are snapshots.
Every Reddit-derived observation is grade C and is a lead, not validation.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional
from urllib.parse import quote

from ..config import CACHE_TTL, REDDIT_POST_LIMIT
from .http import CachedClient, ProviderError

BASE = "https://arctic-shift.photon-reddit.com/api"

POSITIVE = {
    "beat", "beats", "record", "surge", "surges", "upgrade", "upgraded",
    "partnership", "adoption", "approval", "approved", "launch", "launches",
    "growth", "bullish", "accumulate", "accumulation", "buyback", "dividend",
    "contract", "wins", "win", "breakout", "rally", "strong", "profit",
    "outperform", "raise", "raised", "expansion", "integration",
}
NEGATIVE = {
    "miss", "misses", "downgrade", "downgraded", "lawsuit", "hack", "hacked",
    "exploit", "ban", "banned", "delay", "delayed", "layoff", "layoffs",
    "probe", "investigation", "bankruptcy", "dilution", "unlock", "selloff",
    "bearish", "fraud", "weak", "loss", "losses", "underperform", "cut",
    "cuts", "recall", "breach", "crash",
}


def search_url(subreddit: str, limit: int = REDDIT_POST_LIMIT) -> str:
    return (
        f"{BASE}/posts/search?subreddit={quote(subreddit)}"
        f"&limit={limit}&sort=desc"
    )


def fetch_posts(client: CachedClient, subreddit: str, limit: int = REDDIT_POST_LIMIT, related_asset_ids: Optional[list[str]] = None) -> list[dict]:
    result = client.get(
        "reddit",
        search_url(subreddit, limit),
        ttl=CACHE_TTL["reddit"],
        headers={"Accept": "application/json"},
        timeout=40,
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        raise ProviderError(f"Arctic Shift returned no data for r/{subreddit}")
    return data


def post_url(post: dict) -> str:
    permalink = post.get("permalink")
    if permalink:
        return "https://www.reddit.com" + permalink
    return f"https://www.reddit.com/r/{post.get('subreddit', '')}/comments/{post.get('id', '')}/"


def _term_pattern(term: str) -> re.Pattern:
    escaped = re.escape(term)
    if len(term) <= 5 and term.replace(".", "").isalpha():
        return re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE)
    return re.compile(escaped, re.IGNORECASE)


def matches(post: dict, terms: Iterable[str]) -> bool:
    text = f"{post.get('title') or ''} {post.get('selftext') or ''}"
    for term in terms:
        if not term:
            continue
        if _term_pattern(str(term)).search(text):
            return True
    return False


def sentiment(text: str) -> float:
    words = re.findall(r"[a-z]+", (text or "").lower())
    if not words:
        return 0.0
    pos = sum(1 for w in words if w in POSITIVE)
    neg = sum(1 for w in words if w in NEGATIVE)
    if pos + neg == 0:
        return 0.0
    return (pos - neg) / (pos + neg)


def summarize(
    posts: list[dict],
    terms: Iterable[str],
    now: Optional[datetime] = None,
    days: int = 30,
) -> dict:
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=days)).timestamp()
    mid = (now - timedelta(days=days / 2)).timestamp()
    terms = tuple(terms)

    matched = []
    for post in posts:
        created = post.get("created_utc")
        if created is None or float(created) < cutoff:
            continue
        if matches(post, terms):
            matched.append(post)

    recent = [p for p in matched if float(p.get("created_utc", 0)) >= mid]
    prior = [p for p in matched if float(p.get("created_utc", 0)) < mid]
    total_score = sum(int(p.get("score") or 0) for p in matched)
    total_comments = sum(int(p.get("num_comments") or 0) for p in matched)
    authors = {p.get("author") for p in matched if p.get("author")}
    sentiment_values = [sentiment(p.get("title") or "") for p in matched]
    avg_sentiment = sum(sentiment_values) / len(sentiment_values) if sentiment_values else 0.0
    growth = None
    if prior:
        growth = (len(recent) - len(prior)) / len(prior)
    elif recent:
        growth = 1.0

    top = sorted(matched, key=lambda p: (p.get("score") or 0), reverse=True)[:3]
    return {
        "mentions_30d": len(matched),
        "mentions_recent": len(recent),
        "mentions_prior": len(prior),
        "mention_growth": growth,
        "total_score": total_score,
        "total_comments": total_comments,
        "unique_authors": len(authors),
        "avg_sentiment": avg_sentiment,
        "top_posts": [
            {
                "title": p.get("title"),
                "score": p.get("score"),
                "comments": p.get("num_comments"),
                "created_utc": datetime.fromtimestamp(float(p["created_utc"]), tz=timezone.utc).isoformat()
                if p.get("created_utc") else None,
                "url": post_url(p),
            }
            for p in top
        ],
    }
