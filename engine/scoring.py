"""Four independent score components.

Discovery  - early evidence of a potential opportunity (no technical structure).
Validation - reliability, independence and freshness of the evidence.
Readiness  - entry definition, invalidation, risk/reward and liquidity.
Lateness   - penalty for a move that has already happened.

The components are computed separately. Status is assigned only afterwards so a
high Discovery score cannot hide weak validation or an extended price.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from . import indicators
from .config import (
    DISCOVERY_WEIGHTS,
    DISCOVERY_WEIGHT_TOTAL,
    ENTRY_CANDIDATE_ELIGIBLE,
    FRESHNESS_DAYS,
    GRADE_POINTS,
    LATENESS_BANDS,
    LATENESS_WEIGHTS,
    LIQUIDITY_BANDS,
    MIN_DISCOVERY_COVERAGE,
    READINESS_WEIGHTS,
    STATUS_THRESHOLDS,
    VALIDATION_WEIGHTS,
)
from .schema import Asset, Observation, ScoreResult, SignalResult, clamp, parse_iso, utc_now


def _evidence_provenance_keys(signal: SignalResult) -> set[str]:
    return {item.provenance_key() for item in signal.evidence if item.valid()}


def _shared_cftc_provenance(signals: dict[str, SignalResult], left: str, right: str) -> bool:
    left_keys = {key for key in _evidence_provenance_keys(signals[left]) if key.startswith("cftc:")}
    right_keys = {key for key in _evidence_provenance_keys(signals[right]) if key.startswith("cftc:")}
    return bool(left_keys & right_keys)


def score_discovery(signals: dict[str, SignalResult]) -> tuple[Optional[float], float, list[str]]:
    available = {
        name: sig for name, sig in signals.items()
        if name in DISCOVERY_WEIGHTS and sig.available and sig.score is not None
    }
    missing = [
        name for name in DISCOVERY_WEIGHTS
        if name not in available
    ]
    pair: list[str] = []
    shared_pair_weight = 0.0
    shared_pair_contribution = 0.0
    remaining = list(available)
    if "supply_demand" in available and "institutional" in available and _shared_cftc_provenance(signals, "supply_demand", "institutional"):
        pair = ["supply_demand", "institutional"]
        pair_names = set(pair)
        remaining = [name for name in available if name not in pair_names]
        original_pair_weight = sum(DISCOVERY_WEIGHTS[name] for name in pair)
        # One CFTC report receives one total weight, not +15+15. Both original
        # views are retained inside a provenance-weighted combined score.
        shared_pair_weight = max(DISCOVERY_WEIGHTS[name] for name in pair)
        shared_pair_score = sum(
            float(available[name].score) * DISCOVERY_WEIGHTS[name] for name in pair
        ) / original_pair_weight
        shared_pair_contribution = shared_pair_score * shared_pair_weight

    weight_available = sum(DISCOVERY_WEIGHTS[name] for name in remaining) + (shared_pair_weight if pair else 0.0)
    coverage = weight_available / DISCOVERY_WEIGHT_TOTAL
    if coverage < MIN_DISCOVERY_COVERAGE:
        return None, coverage, missing
    weighted = sum(
        float(available[name].score) * DISCOVERY_WEIGHTS[name] for name in remaining
    ) + (shared_pair_contribution if pair else 0.0)
    return weighted / weight_available, coverage, missing


def _dedup_valid_evidence(signals: dict[str, SignalResult]) -> list:
    """Valid evidence, de-duplicated by shared provenance.

    The same primary record must not be counted twice; for example one CFTC
    report used by both supply_demand and institutional. Duplicate grade,
    primary and freshness contributions are removed. Invalid evidence is
    dropped. Distinct domains/signals are not collapsed unless provenance
    matches.
    """
    seen = set()
    out = []
    for signal in signals.values():
        if not signal.available:
            continue
        for item in signal.evidence:
            if not item.valid():
                continue
            key = item.provenance_key()
            if key in seen:
                continue
            seen.add(key)
            out.append(item)
    return out


def score_validation(
    signals: dict[str, SignalResult],
    coverage: float,
    now: Optional[datetime] = None,
) -> float:
    now = now or utc_now()
    evidence = _dedup_valid_evidence(signals)
    if not evidence:
        return 0.0

    grade = sum(GRADE_POINTS.get(e.grade, 0.0) for e in evidence) / len(evidence)
    domains = {e.source_url.split("/")[2].lower() for e in evidence if "://" in e.source_url}
    independence = min(1.0, len(domains) / 5.0)
    primary = sum(1 for e in evidence if e.grade == "A") / len(evidence)
    freshness = _fresh_ratio_from_evidence(signals, evidence, now)

    score = 100.0 * (
        VALIDATION_WEIGHTS["grade"] * grade
        + VALIDATION_WEIGHTS["independence"] * independence
        + VALIDATION_WEIGHTS["primary_ratio"] * primary
        + VALIDATION_WEIGHTS["freshness"] * freshness
        + VALIDATION_WEIGHTS["coverage"] * coverage
    )
    if len(domains) < 2:
        score = min(score, 40.0)
    if primary == 0:
        score = min(score, 70.0)
    return round(clamp(score), 2)


def _publication_verified(item) -> bool:
    """Publication time must be explicit; inferred/unknown dates cannot prove freshness."""
    if parse_iso(item.published_at_utc or "") is None:
        return False
    metadata = item.metadata or {}
    if metadata.get("publication_date_known") is False:
        return False
    if "publication_date_known" in metadata and metadata.get("publication_date_known") is not True:
        return False
    source = str(
        metadata.get("publication_date_source")
        or metadata.get("published_at_utc_source")
        or metadata.get("publication_source")
        or ""
    ).strip().lower()
    if source in {"inferred", "unknown", "unverified", "unsupported", "n/a", "na", "missing"}:
        return False
    if source.startswith("inferred") or source.startswith("unverified"):
        return False
    return True


def _fresh_ratio_from_evidence(signals: dict[str, SignalResult], evidence: list, now: datetime) -> float:
    owner_window: dict[str, int] = {}
    for name, signal in signals.items():
        window = FRESHNESS_DAYS.get(name, 30)
        for item in signal.evidence:
            owner_window.setdefault(item.provenance_key(), window)
    total = len(evidence)
    if total == 0:
        return 0.0
    fresh = 0
    for item in evidence:
        window = owner_window.get(item.provenance_key(), 30)
        published = parse_iso(item.published_at_utc or "")
        if published is None or published > now:
            continue
        if item.stale or not _publication_verified(item):
            continue
        age_days = (now - published).total_seconds() / 86400.0
        if age_days <= window:
            fresh += 1
    return fresh / total


def _liquidity_score(asset: Asset, obs: Observation) -> tuple[float, Optional[float]]:
    dollar_volume = obs.dollar_volume()
    bands = LIQUIDITY_BANDS.get(asset.asset_class, ((0, 50),))
    if asset.asset_class in ("fx", "index"):
        return 50.0, dollar_volume
    if dollar_volume is None:
        return 10.0, None
    for threshold, score in bands:
        if dollar_volume >= threshold:
            return float(score), dollar_volume
    return 10.0, dollar_volume


def _structure_levels(obs: Observation) -> dict:
    bars = obs.bars
    price = obs.price
    atr14 = indicators.atr(bars, 14) or price * 0.02
    highs = [b.high for b in bars[-20:]] if len(bars) >= 20 else [price]
    lows = [b.low for b in bars[-20:]] if len(bars) >= 20 else [price]
    high20 = max(highs)
    low20 = min(lows)
    stop = max(low20, price - 1.5 * atr14)
    target = max(high20, price + 2.0 * atr14)
    risk = price - stop
    reward = target - price
    rr = reward / risk if risk > 0 else None
    sma50 = indicators.sma(obs.closes(), 50)
    return {
        "price": price,
        "atr14": atr14,
        "high20": high20,
        "low20": low20,
        "stop": stop,
        "target": target,
        "risk_reward": rr,
        "sma50": sma50,
    }


def _rr_score(rr: Optional[float]) -> float:
    if rr is None or rr <= 0:
        return 0.0
    if rr >= 3.0:
        return 100.0
    if rr >= 2.0:
        return 85.0
    if rr >= 1.5:
        return 60.0
    if rr >= 1.0:
        return 35.0
    return 10.0


def score_readiness(
    asset: Asset,
    obs: Observation,
    signals: dict[str, SignalResult],
) -> tuple[Optional[float], str, str, Optional[float], dict]:
    if not obs.bars:
        return None, "", "", None, {"reason": "no OHLCV bars"}

    timing = signals.get("technical")
    timing_score = float(timing.score) if timing and timing.available and timing.score is not None else 50.0
    levels = _structure_levels(obs)
    rr = levels["risk_reward"]

    risk_definition = 100.0 if len(obs.bars) >= 20 and levels["atr14"] else 50.0
    rr_score = _rr_score(rr)
    liquidity, dollar_volume = _liquidity_score(asset, obs)

    score = 100.0 * (
        READINESS_WEIGHTS["timing"] * timing_score / 100.0
        + READINESS_WEIGHTS["risk_definition"] * risk_definition / 100.0
        + READINESS_WEIGHTS["risk_reward"] * rr_score / 100.0
        + READINESS_WEIGHTS["liquidity"] * liquidity / 100.0
    )

    sma50 = levels["sma50"]
    entry = (
        f"Wait for a daily close above {levels['high20']:.4g} on volume >= 1.2x the 20-day average"
        + (f", or a pullback to the 50-day average near {sma50:.4g} that holds" if sma50 else "")
    )
    invalidation = (
        f"Daily close below {levels['stop']:.4g} (20-day low or 1.5x ATR, whichever is closer) "
        "invalidates the setup."
    )
    metrics = {**levels, "liquidity_score": liquidity, "dollar_volume": dollar_volume, "timing_score": timing_score}
    return round(clamp(score), 2), entry, invalidation, rr, metrics


def _band(value: float, points: list[tuple[float, float]]) -> float:
    """Piecewise-linear mapping; points are (input, output) ascending."""
    if value <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if value <= x1:
            if x1 == x0:
                return y1
            return y0 + (value - x0) / (x1 - x0) * (y1 - y0)
    return points[-1][1]


def score_lateness(obs: Observation) -> tuple[Optional[float], str, dict]:
    bars = obs.bars
    if len(bars) < 60:
        return None, "Unknown", {"reason": "fewer than 60 bars"}
    closes = obs.closes()
    r30 = obs.change_30d_pct
    r90 = obs.change_90d_pct
    if r30 is None:
        r30 = _period_return(obs, 30)
    if r90 is None:
        r90 = _period_return(obs, 90)

    dma_period = 200 if len(closes) >= 200 else 50
    dma_distance = indicators.distance_from_sma(closes, dma_period)
    rsi14 = indicators.rsi(closes, 14)
    range_pos = indicators.range_position(closes, 252)

    comp = {
        "return_30d": _band(r30 or 0.0, [(0, 0), (10, 25), (25, 55), (50, 80), (100, 100)]),
        "return_90d": _band(r90 or 0.0, [(0, 0), (20, 30), (50, 60), (100, 100)]),
        "distance_200dma": _band(dma_distance or 0.0, [(0, 0), (10, 20), (25, 50), (60, 100)]),
        "rsi": _band(rsi14 or 50.0, [(70, 0), (80, 40), (90, 100)]),
        "range_position": _band(range_pos if range_pos is not None else 50.0, [(50, 0), (80, 20), (100, 50)]),
    }
    penalty = sum(LATENESS_WEIGHTS[k] * comp[k] for k in LATENESS_WEIGHTS)
    penalty = round(clamp(penalty), 2)
    label = "Extended"
    for ceiling, name in LATENESS_BANDS:
        if penalty < ceiling:
            label = name
            break
    metrics = {
        "return_30d_pct": r30,
        "return_90d_pct": r90,
        "distance_from_dma_pct": dma_distance,
        "dma_period": dma_period,
        "rsi14": rsi14,
        "range_position": range_pos,
        "components": comp,
    }
    return penalty, label, metrics


def _period_return(obs: Observation, days: int) -> Optional[float]:
    from .providers.yahoo import period_return
    return period_return(obs.bars, days)


def _drivers(signals: dict[str, SignalResult]) -> list[str]:
    rows = []
    for name, weight in DISCOVERY_WEIGHTS.items():
        sig = signals.get(name)
        if sig and sig.available and sig.score is not None:
            rows.append((float(sig.score) * weight / DISCOVERY_WEIGHT_TOTAL, name, sig.score))
    rows.sort(reverse=True)
    return [f"{name}: {score:.0f}/100" for _, name, score in rows[:3]]


def _counter_evidence(signals: dict[str, SignalResult], lateness: Optional[float]) -> list[str]:
    out = []
    for name, sig in signals.items():
        if sig.available and sig.score is not None and sig.score < 40:
            out.append(f"{name} is weak ({sig.score:.0f}/100).")
    if lateness is not None and lateness >= 60:
        out.append(f"Lateness penalty is high ({lateness:.0f}/100); much of the move may be done.")
    supply = signals.get("supply_demand")
    if supply and supply.available:
        dilution = supply.metrics.get("share_change_pct")
        if dilution is not None and dilution > 5:
            out.append(f"Share count increased {dilution:.1f}% (dilution risk).")
    return out


def _data_gaps(signals: dict[str, SignalResult]) -> list[str]:
    return [
        f"{name}: {sig.unavailable_reason or 'unavailable'}"
        for name, sig in signals.items()
        if not sig.available
    ]


def aggregate(asset: Asset, obs: Optional[Observation], signals: dict[str, SignalResult]) -> ScoreResult:
    discovery, coverage, _missing = score_discovery(signals)
    validation = score_validation(signals, coverage) if signals else 0.0
    readiness, entry, invalidation, rr, readiness_metrics = (
        score_readiness(asset, obs, signals) if obs else (None, "", "", None, {})
    )
    lateness, lateness_label, _lateness_metrics = (
        score_lateness(obs) if obs else (None, "Unknown", {})
    )
    opportunity = None
    if discovery is not None:
        opportunity = discovery if lateness is None else discovery * (1.0 - lateness / 100.0)

    gates = []
    if not asset.valid():
        gates.append("AMBIGUOUS_IDENTITY")
    if obs is None or not obs.valid():
        gates.append("MISSING_OR_INVALID_OBSERVATION")
    else:
        age_days = None
        parsed = parse_iso(obs.as_of_utc)
        if parsed:
            age_days = (utc_now() - parsed).total_seconds() / 86400.0
        if age_days is not None and age_days > 4:
            gates.append("STALE_OBSERVATION")
        if readiness_metrics.get("dollar_volume") is not None and readiness_metrics["dollar_volume"] < 1e6:
            gates.append("LOW_LIQUIDITY")
    if lateness is not None and lateness >= STATUS_THRESHOLDS["extended_lateness"]:
        gates.append("EXTENDED_PRICE")
    if validation < 40:
        gates.append("INSUFFICIENT_VALIDATION")
    if readiness is None:
        gates.append("NO_ENTRY_STRUCTURE")

    if obs is None or not obs.valid() or discovery is None:
        status = "Insufficient Data"
    elif lateness is not None and lateness >= STATUS_THRESHOLDS["extended_lateness"]:
        status = "Extended"
    elif (
        discovery >= STATUS_THRESHOLDS["research_priority_discovery"]
        and validation >= STATUS_THRESHOLDS["research_priority_validation"]
        and readiness is not None
        and readiness >= STATUS_THRESHOLDS["research_priority_readiness"]
        and (lateness is None or lateness < STATUS_THRESHOLDS["research_priority_max_lateness"])
    ):
        status = "Research Priority"
    elif (
        discovery >= STATUS_THRESHOLDS["watchlist_discovery"]
        and validation >= STATUS_THRESHOLDS["watchlist_validation"]
    ):
        status = "Watchlist"
    else:
        status = "Monitor"

    if validation >= 70 and coverage >= 0.60:
        confidence = "high"
    elif validation >= 50 and coverage >= 0.45:
        confidence = "medium"
    else:
        confidence = "low"

    blocking = {"AMBIGUOUS_IDENTITY", "MISSING_OR_INVALID_OBSERVATION",
                "STALE_OBSERVATION", "LOW_LIQUIDITY", "INSUFFICIENT_VALIDATION",
                "EXTENDED_PRICE", "NO_ENTRY_STRUCTURE"}
    blocked = bool(set(gates) & blocking)
    eligible = bool(
        status == "Research Priority"
        and confidence != "low"
        and not blocked
        and discovery is not None
        and discovery >= ENTRY_CANDIDATE_ELIGIBLE["discovery"]
        and validation >= ENTRY_CANDIDATE_ELIGIBLE["validation"]
        and readiness is not None
        and readiness >= ENTRY_CANDIDATE_ELIGIBLE["readiness"]
        and lateness is not None
        and lateness < ENTRY_CANDIDATE_ELIGIBLE["max_lateness"]
        and lateness < STATUS_THRESHOLDS["research_priority_max_lateness"]
    )

    return ScoreResult(
        discovery=discovery,
        validation=validation,
        readiness=readiness,
        lateness_penalty=lateness,
        opportunity=opportunity,
        coverage_pct=coverage * 100.0,
        lateness_label=lateness_label,
        status=status,
        confidence=confidence,
        drivers=_drivers(signals),
        counter_evidence=_counter_evidence(signals, lateness),
        data_gaps=_data_gaps(signals),
        entry_condition=entry,
        invalidation=invalidation,
        risk_reward=rr,
        entry_candidate_eligible=eligible,
        gates=gates,
    )
