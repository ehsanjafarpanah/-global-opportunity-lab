"""DefiLlama free adapter for protocol fees, revenue and TVL.

DefiLlama is a secondary aggregator. Its definitions are standardized and may
differ from a protocol's own accounting.
"""

from __future__ import annotations

from typing import Optional

from ..config import CACHE_TTL
from .http import CachedClient, ProviderError

BASE = "https://api.llama.fi"


def fees_url(slug: str, data_type: str = "dailyRevenue") -> str:
    return f"{BASE}/summary/fees/{slug}?dataType={data_type}"


def protocol_url(slug: str) -> str:
    return f"{BASE}/protocol/{slug}"


def fetch_fees(client: CachedClient, slug: str, data_type: str = "dailyRevenue", related_asset_ids: Optional[list[str]] = None) -> dict:
    result = client.get(
        "defillama",
        fees_url(slug, data_type),
        ttl=CACHE_TTL["defillama"],
        headers={"Accept": "application/json"},
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    if not isinstance(payload, dict):
        raise ProviderError("DefiLlama fees response is not an object")
    payload["_source_url"] = result.url
    payload["_actual_url"] = result.actual_url
    payload["_retrieved_at_utc"] = result.retrieved_at_utc
    payload["_stale"] = result.stale
    payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
    payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
    return payload


def fetch_protocol(client: CachedClient, slug: str, related_asset_ids: Optional[list[str]] = None) -> dict:
    result = client.get(
        "defillama",
        protocol_url(slug),
        ttl=CACHE_TTL["defillama"],
        headers={"Accept": "application/json"},
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    if not isinstance(payload, dict):
        raise ProviderError("DefiLlama protocol response is not an object")
    payload["_source_url"] = result.url
    payload["_actual_url"] = result.actual_url
    payload["_retrieved_at_utc"] = result.retrieved_at_utc
    payload["_stale"] = result.stale
    payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
    payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
    return payload


def series(payload: dict, key: str = "totalDataChart") -> list[tuple[int, float]]:
    raw = payload.get(key)
    if isinstance(raw, str):
        import json
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    if not isinstance(raw, list):
        return []
    out = []
    for row in raw:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            try:
                out.append((int(row[0]), float(row[1])))
            except (TypeError, ValueError):
                continue
    return out


def sum_last_days(points: list[tuple[int, float]], days: int, offset: int = 0) -> Optional[float]:
    if len(points) < days + offset:
        return None
    window = points[-(days + offset): len(points) - offset if offset else None]
    return sum(value for _, value in window)


def change_over_days(points: list[tuple[int, float]], days: int) -> Optional[float]:
    current = sum_last_days(points, days)
    previous = sum_last_days(points, days, offset=days)
    if current is None or previous in (None, 0):
        return None
    return (current - previous) / previous * 100.0


def latest_value(points: list[tuple[int, float]]) -> Optional[tuple[int, float]]:
    return points[-1] if points else None


def tvl_series(protocol: dict) -> list[tuple[int, float]]:
    raw = protocol.get("tvl") or []
    out = []
    for row in raw:
        if isinstance(row, dict):
            try:
                out.append((int(row["date"]), float(row["totalLiquidityUSD"])))
            except (KeyError, TypeError, ValueError):
                continue
    return out


def tvl_change(protocol: dict, days: int = 30) -> Optional[float]:
    points = tvl_series(protocol)
    if len(points) < 2:
        return None
    latest = points[-1][1]
    target = points[-min(len(points), days + 1)][1]
    if target == 0:
        return None
    return (latest / target - 1.0) * 100.0
