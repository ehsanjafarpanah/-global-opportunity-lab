"""Technical structure: timing confirmation only, never Discovery."""

from __future__ import annotations

from typing import Optional

from .. import indicators
from ..schema import Asset, Observation
from .base import SignalContext, evidence, make_signal, na


def _pair_currencies(pair: str) -> tuple[Optional[str], Optional[str]]:
    pair = pair.upper().replace("/", "")
    pairs = {
        "EURUSD": ("EUR", "USD"),
        "GBPUSD": ("GBP", "USD"),
        "AUDUSD": ("AUD", "USD"),
        "USDJPY": ("USD", "JPY"),
        "USDCHF": ("USD", "CHF"),
        "USDCNY": ("USD", "CNY"),
    }
    return pairs.get(pair, (None, None))


def evaluate(asset: Asset, obs: Observation, ctx: SignalContext):
    bars = obs.bars
    if len(bars) < 60:
        return na("technical", "Fewer than 60 daily bars; technical timing unavailable.")
    closes = obs.closes()
    price = closes[-1]

    sma50 = indicators.sma(closes, 50)
    sma200 = indicators.sma(closes, 200)
    rsi14 = indicators.rsi(closes, 14)
    bw_pct = indicators.bandwidth_percentile(closes, 120)
    atr_pct = indicators.atr_pct(bars, 14)
    dist_high = indicators.distance_to_high_n(bars, 20)

    if price and sma50 and sma200:
        if price > sma50 > sma200:
            trend = 1.0
        elif price > sma50 and price > sma200:
            trend = 0.8
        elif price > sma200:
            trend = 0.55
        elif price > sma50:
            trend = 0.45
        else:
            trend = 0.15
    else:
        trend = 0.5

    if rsi14 is None:
        momentum = 0.5
    elif 45 <= rsi14 <= 65:
        momentum = 1.0
    elif 35 <= rsi14 < 45:
        momentum = 0.75
    elif 65 < rsi14 <= 70:
        momentum = 0.60
    elif 30 <= rsi14 < 35:
        momentum = 0.50
    elif 70 < rsi14 <= 75:
        momentum = 0.40
    elif rsi14 < 30:
        momentum = 0.30
    else:
        momentum = 0.20

    if bw_pct is None:
        compression = 0.5
    elif bw_pct <= 30:
        compression = 1.0
    elif bw_pct <= 60:
        compression = 0.70
    elif bw_pct <= 80:
        compression = 0.45
    else:
        compression = 0.25

    bench = ctx.benchmark_bars.get(asset.benchmark or "") if asset.benchmark else None
    if bench and len(bench) > 20:
        rs = indicators.relative_strength(closes, [b.close for b in bench], 20)
    else:
        rs = None
    if rs is None:
        rs_score = 0.5
    elif rs >= 3:
        rs_score = 1.0
    elif rs >= 0:
        rs_score = 0.70
    elif rs >= -3:
        rs_score = 0.40
    else:
        rs_score = 0.20

    if dist_high is None:
        breakout = 0.5
    elif dist_high >= -2:
        breakout = 1.0
    elif dist_high >= -5:
        breakout = 0.70
    elif dist_high >= -10:
        breakout = 0.45
    else:
        breakout = 0.25

    score = 100.0 * (
        0.30 * trend + 0.25 * momentum + 0.20 * compression
        + 0.15 * rs_score + 0.10 * breakout
    )

    ev = evidence(
        claim="Daily OHLCV technical structure computed from the free chart feed.",
        source_url=obs.source_url,
        source_name="Yahoo Finance chart (secondary, delayed)",
        grade="B",
        retrieved_at_utc=obs.retrieved_at_utc,
        published_at_utc=obs.as_of_utc,
        value=round(score, 2),
        note="Technical structure is timing confirmation only; it is excluded from Discovery.",
    )
    metrics = {
        "price": price,
        "sma50": sma50,
        "sma200": sma200,
        "rsi14": rsi14,
        "bandwidth_percentile": bw_pct,
        "atr_pct": atr_pct,
        "distance_to_20d_high_pct": dist_high,
        "relative_strength_20d": rs,
        "trend_component": trend,
        "momentum_component": momentum,
        "compression_component": compression,
        "breakout_component": breakout,
    }
    evs = [ev]
    fx_validation = None
    if asset.asset_class == "fx":
        fx = ctx.fx_checks.get(asset.asset_id) or {}
        implied = fx.get("implied_price")
        market_price = obs.price or price
        pair = asset.symbol.replace("/", "").upper()
        base_currency, quote_currency = _pair_currencies(pair)
        if implied and market_price:
            deviation_pct = (market_price - float(implied)) / float(implied) * 100.0
            numeric_deviation_pass = abs(deviation_pct) <= 0.5
            stale = bool(fx.get("stale"))
            independent = bool(fx.get("independent"))
            provider = fx.get("provider", "frankfurter")
            source_url = fx.get("source_url")
            reference_date = fx.get("reference_date")
            passed = numeric_deviation_pass and not stale
            fx_validation = {
                "available": True,
                "independent": independent,
                "provider": provider,
                "source": fx.get("source", "Frankfurter/ECB reference FX"),
                "market_price": market_price,
                "reference_price": float(implied),
                "deviation_pct": deviation_pct,
                "tolerance_pct": 0.5,
                "pass": passed,
                "numeric_deviation_pass": numeric_deviation_pass,
                "reference_date": reference_date,
                "source_url": source_url,
                "retrieval_timestamp": fx.get("actual_retrieved_at_utc") or fx.get("retrieved_at_utc") or fx.get("retrieval_timestamp"),
                "actual_retrieved_at_utc": fx.get("actual_retrieved_at_utc") or fx.get("retrieved_at_utc"),
                "stale": stale,
                "cache_status": fx.get("cache_status", "unknown"),
                "pair": pair,
                "base_currency": base_currency,
                "quote_currency": quote_currency,
                "reference_base_currency": "USD",
                "published_at_utc": reference_date,
            }
            source_verified = bool(provider == "frankfurter" and source_url and reference_date and not stale)
            independent_check = bool(independent and source_verified)
            source_name = "Frankfurter/ECB reference FX"
            claim = (
                "FX reference cross-check: market price vs Frankfurter/ECB "
                "reference; deviation %.3f%% (pass=%s)." % (deviation_pct, passed)
            )
            if independent_check:
                claim = "Independent source " + claim
            evs.append(evidence(
                claim=claim,
                source_url=source_url or "",
                source_name=source_name + (" (independent reference check)" if independent_check else " (reference check; independence not verified)"),
                grade="A" if passed else "B",
                retrieved_at_utc=fx_validation["actual_retrieved_at_utc"] or obs.retrieved_at_utc,
                published_at_utc=reference_date,
                value=deviation_pct,
                note="Reference rate, not executable quote; does not change technical score; cross-check only; independent claim requires verified source.",
                provenance="frankfurter:USD:%s" % (reference_date or ""),
                stale=stale,
                cache_status=fx.get("cache_status", "unknown"),
                actual_retrieved_at_utc=fx_validation["actual_retrieved_at_utc"],
                metadata=fx_validation,
            ))
        else:
            fx_validation = {"available": False, "independent": bool(fx.get("independent"))}
    metrics["fx_validation"] = fx_validation
    metrics["fx_cross_check_available"] = bool(fx_validation and fx_validation.get("available"))
    return make_signal(
        "technical",
        score,
        "medium",
        "Timing context only: trend, RSI, volatility compression, relative strength and breakout proximity.",
        evs,
        metrics,
    )
