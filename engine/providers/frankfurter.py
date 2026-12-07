"""Frankfurter adapter for ECB reference FX rates.

Frankfurter is a free wrapper around European Central Bank reference rates.
The underlying source is official, but the wrapper is secondary. Rates are
daily reference values, not executable quotes.
"""

from __future__ import annotations

from typing import Iterable, Optional
from urllib.parse import urlencode

from ..config import CACHE_TTL
from .http import CachedClient, ProviderError

BASE = "https://api.frankfurter.app"


def latest_url(base: str, symbols: Iterable[str]) -> str:
    query = urlencode({"from": base, "to": ",".join(sorted(set(symbols)))})
    return f"{BASE}/latest?{query}"


def fetch_latest(client: CachedClient, base: str, symbols: Iterable[str], related_asset_ids: Optional[list[str]] = None) -> dict:
    symbols = sorted(set(symbols))
    if not symbols:
        return {}
    result = client.get(
        "frankfurter",
        latest_url(base, symbols),
        ttl=CACHE_TTL["frankfurter"],
        headers={"Accept": "application/json"},
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    if not isinstance(payload, dict) or "rates" not in payload:
        raise ProviderError("Frankfurter response has no rates")
    payload["_source_url"] = result.url
    payload["_actual_url"] = result.actual_url
    payload["_retrieved_at_utc"] = result.retrieved_at_utc
    payload["_stale"] = result.stale
    payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
    payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
    return payload


def implied_usd_price(pair: str, rates: dict) -> float | None:
    """Convert ECB quote-per-USD rates into the pair's usual price convention."""
    pair = pair.upper().replace("/", "")
    try:
        if pair == "EURUSD":
            return 1.0 / float(rates["EUR"])
        if pair == "GBPUSD":
            return 1.0 / float(rates["GBP"])
        if pair == "AUDUSD":
            return 1.0 / float(rates["AUD"])
        if pair == "USDJPY":
            return float(rates["JPY"])
        if pair == "USDCHF":
            return float(rates["CHF"])
        if pair == "USDCNY":
            return float(rates["CNY"])
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return None
