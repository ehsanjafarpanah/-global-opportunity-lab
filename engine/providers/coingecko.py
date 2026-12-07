"""CoinGecko free market-data adapter.

The public API is rate limited and can return 429. One markets call covers all
tracked crypto assets. Supply figures are used for float/overhang, not as proof
of value.
"""

from __future__ import annotations

from typing import Iterable, Optional
from urllib.parse import urlencode

from ..config import CACHE_TTL
from .http import CachedClient, ProviderError

BASE = "https://api.coingecko.com/api/v3"


def markets_url(ids: Iterable[str]) -> str:
    query = urlencode({
        "vs_currency": "usd",
        "ids": ",".join(sorted(set(ids))),
        "order": "market_cap_desc",
        "per_page": 250,
        "page": 1,
        "sparkline": "false",
        "price_change_percentage": "7d,30d",
    })
    return f"{BASE}/coins/markets?{query}"


def fetch_markets(client: CachedClient, ids: Iterable[str], related_asset_ids: Optional[list[str]] = None) -> dict[str, dict]:
    ids = sorted(set(ids))
    if not ids:
        return {}
    url = markets_url(ids)
    result = client.get(
        "coingecko",
        url,
        ttl=CACHE_TTL["coingecko"],
        headers={"Accept": "application/json"},
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    if not isinstance(payload, list):
        raise ProviderError("CoinGecko markets response is not a list")
    return {str(item.get("id")): item for item in payload if item.get("id")}
