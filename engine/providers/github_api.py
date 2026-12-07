"""GitHub public API adapter for developer activity.

Unauthenticated limits: 60 REST calls/hour and roughly 10 search calls/minute.
Responses are cached for 12 hours. Commit search counts activity, not quality.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from ..config import CACHE_TTL
from .http import CachedClient, ProviderError

BASE = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}


def repo_url(repo: str) -> str:
    return f"{BASE}/repos/{repo}"


def commit_search_url(repo: str, since: str) -> str:
    from urllib.parse import quote
    query = f"repo:{repo} committer-date:>={since}"
    return f"{BASE}/search/commits?q={quote(query)}&per_page=1"


def release_url(repo: str) -> str:
    return f"{BASE}/repos/{repo}/releases/latest"


def fetch_repo(client: CachedClient, repo: str, related_asset_ids: Optional[list[str]] = None) -> dict:
    result = client.get("github", repo_url(repo), ttl=CACHE_TTL["github"], headers=HEADERS, related_asset_ids=related_asset_ids, provider_level=True, asset_level=False)
    payload = result.json()
    if not isinstance(payload, dict):
        raise ProviderError("GitHub repo response is not an object")
    payload["_source_url"] = result.url
    payload["_actual_url"] = result.actual_url
    payload["_retrieved_at_utc"] = result.retrieved_at_utc
    payload["_stale"] = result.stale
    payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
    payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
    return payload


def fetch_commit_count(client: CachedClient, repo: str, since: str, related_asset_ids: Optional[list[str]] = None) -> Optional[int]:
    result = client.get("github", commit_search_url(repo, since), ttl=CACHE_TTL["github"], headers=HEADERS, related_asset_ids=related_asset_ids, provider_level=True, asset_level=False)
    payload = result.json()
    if isinstance(payload, dict) and "total_count" in payload:
        return int(payload["total_count"])
    return None


def fetch_latest_release(client: CachedClient, repo: str, related_asset_ids: Optional[list[str]] = None, on_error=None) -> Optional[dict]:
    try:
        result = client.get("github", release_url(repo), ttl=CACHE_TTL["github"], headers=HEADERS, related_asset_ids=related_asset_ids, provider_level=True, asset_level=False)
    except ProviderError as exc:
        if on_error is not None:
            on_error(exc)
        return None
    payload = result.json()
    if isinstance(payload, dict) and payload.get("tag_name"):
        payload["_source_url"] = result.url
        payload["_actual_url"] = result.actual_url
        payload["_retrieved_at_utc"] = result.retrieved_at_utc
        payload["_stale"] = result.stale
        payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
        payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
        return payload
    return None


def fetch_activity(client: CachedClient, repo: str, days: int = 30, include_release: bool = True, related_asset_ids: Optional[list[str]] = None) -> dict:
    since = (date.today() - timedelta(days=days)).isoformat()
    repo_data = fetch_repo(client, repo, related_asset_ids)
    commits = fetch_commit_count(client, repo, since, related_asset_ids)
    release_errors = []
    release = fetch_latest_release(client, repo, related_asset_ids, on_error=release_errors.append) if include_release else None
    return {
        "repo": repo,
        "repo_url": repo_data.get("_source_url", repo_url(repo)),
        "actual_url": repo_data.get("_actual_url"),
        "stars": repo_data.get("stargazers_count"),
        "forks": repo_data.get("forks_count"),
        "open_issues": repo_data.get("open_issues_count"),
        "pushed_at": repo_data.get("pushed_at"),
        "commits_30d": commits,
        "latest_release": release.get("tag_name") if release else None,
        "release_published_at": release.get("published_at") if release else None,
        "release_url": release.get("_source_url") if release else None,
        "release_actual_url": release.get("_actual_url") if release else None,
        "release_check": {
            "attempted": include_release,
            "success": bool(release) if include_release else None,
            "cache_status": release.get("_cache_status", "unknown") if release else "miss",
            "stale": bool(release.get("_stale")) if release else False,
            "error": str(release_errors[0]) if release_errors else ("" if release else "No release returned; absence vs provider failure is recorded in provider_status"),
            "source_url": release_url(repo),
            "actual_url": release.get("_actual_url") if release else None,
            "actual_retrieved_at_utc": release.get("_retrieved_at_utc") if release else None,
            "retrieved_at_utc": release.get("_retrieved_at_utc") if release else None,
        },
        "search_url": commit_search_url(repo, since),
        "_retrieved_at_utc": repo_data.get("_retrieved_at_utc"),
        "_actual_retrieved_at_utc": repo_data.get("_retrieved_at_utc"),
        "_stale": bool(repo_data.get("_stale")) or bool(release.get("_stale") if release else False),
        "_cache_status": repo_data.get("_cache_status", "unknown"),
        "_release_retrieved_at_utc": release.get("_retrieved_at_utc") if release else None,
    }
