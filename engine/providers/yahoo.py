"""Yahoo Finance chart adapter.

Unofficial, free, no-key endpoint. Quotes may be delayed and the endpoint is
not a contractual data service. Use cache and disclose the limitation.
Covers equities, ETFs, indices, futures, FX and crypto.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

from ..config import CACHE_TTL
from ..schema import Bar
from .http import CachedClient, ProviderError

BASE = "https://query1.finance.yahoo.com/v8/finance/chart/"


@dataclass
class YahooChart:
    symbol: str
    url: str
    retrieved_at_utc: str
    bars: list[Bar]
    meta: dict
    source_timestamp_utc: str


def chart_url(symbol: str, range_: str = "1y", interval: str = "1d") -> str:
    return (
        BASE
        + quote(symbol, safe="")
        + f"?range={range_}&interval={interval}"
        + "&includePrePost=false&events=div%2Csplit"
    )


def fetch_chart(
    client: CachedClient,
    symbol: str,
    range_: str = "1y",
    interval: str = "1d",
    asset_id: Optional[str] = None,
    related_asset_ids: Optional[list[str]] = None,
    provider_level: Optional[bool] = None,
    asset_level: Optional[bool] = None,
) -> YahooChart:
    url = chart_url(symbol, range_, interval)
    provider_level = (asset_id is None) if provider_level is None else provider_level
    asset_level = (asset_id is not None) if asset_level is None else asset_level
    result = client.get(
        "yahoo",
        url,
        ttl=CACHE_TTL["yahoo"],
        headers={"Accept": "application/json"},
        asset_id=asset_id,
        related_asset_ids=related_asset_ids,
        provider_level=provider_level,
        asset_level=asset_level,
    )
    payload = result.json()
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise ProviderError(f"Yahoo error for {symbol}: {chart['error']}")
    results = chart.get("result") or []
    if not results:
        raise ProviderError(f"Yahoo returned no result for {symbol}")
    item = results[0]
    meta = item.get("meta") or {}
    timestamps = item.get("timestamp") or []
    quote_data = ((item.get("indicators") or {}).get("quote") or [{}])[0]

    opens = quote_data.get("open") or []
    highs = quote_data.get("high") or []
    lows = quote_data.get("low") or []
    closes = quote_data.get("close") or []
    volumes = quote_data.get("volume") or []

    count = min(len(timestamps), len(opens), len(highs), len(lows), len(closes), len(volumes))
    by_date: dict[str, Bar] = {}
    for i in range(count):
        if None in (opens[i], highs[i], lows[i], closes[i]):
            continue
        close = float(closes[i])
        if close <= 0:
            continue
        dt = datetime.fromtimestamp(int(timestamps[i]), tz=timezone.utc)
        date = dt.date().isoformat()
        by_date[date] = Bar(
            date=date,
            open=float(opens[i]),
            high=float(highs[i]),
            low=float(lows[i]),
            close=close,
            volume=float(volumes[i] or 0.0),
        )

    bars = [by_date[key] for key in sorted(by_date)]
    if not bars:
        raise ProviderError(f"Yahoo returned no usable bars for {symbol}")

    market_time = meta.get("regularMarketTime")
    if market_time:
        source_timestamp = datetime.fromtimestamp(int(market_time), tz=timezone.utc).isoformat()
    else:
        source_timestamp = bars[-1].date + "T00:00:00+00:00"

    return YahooChart(
        symbol=symbol,
        url=url,
        retrieved_at_utc=result.retrieved_at_utc,
        bars=bars,
        meta=meta,
        source_timestamp_utc=source_timestamp,
    )


def period_return(bars: list[Bar], days: int) -> Optional[float]:
    """Return from the last bar at or before (last_date - days) to the last bar."""
    if len(bars) < 2:
        return None
    dates = [b.date for b in bars]
    last_date = datetime.fromisoformat(dates[-1]).date()
    target = (last_date - timedelta(days=days)).isoformat()
    index = bisect.bisect_right(dates, target) - 1
    if index < 0:
        return None
    base = bars[index].close
    if base <= 0:
        return None
    return (bars[-1].close / base - 1.0) * 100.0


def all_period_returns(bars: list[Bar]) -> dict[str, Optional[float]]:
    return {
        "change_1d_pct": period_return(bars, 1),
        "change_7d_pct": period_return(bars, 7),
        "change_30d_pct": period_return(bars, 30),
        "change_90d_pct": period_return(bars, 90),
        "change_365d_pct": period_return(bars, 365),
    }
