"""End-to-end discovery pipeline.

The pipeline is deliberately boring: acquire, normalize, evaluate, score,
write. Every run gets a new timestamped directory; historical runs are never
overwritten.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

from . import indicators
from .config import (
    DISCLAIMER,
    GROUPS,
    RUN_DIR,
    VERSION,
)
from .providers import CachedClient, ProviderError, cftc, coingecko, defillama, frankfurter, github_api, governance, reddit_archive, sec_edgar, yahoo
from .registry import benchmarks_for, filter_assets
from .schema import Asset, Bar, Candidate, Observation, SignalResult, iso, utc_now
from .scoring import aggregate
from .signals import SIGNAL_MODULES, SignalContext, na

SIGNAL_CATEGORIES = (
    "fundamental", "flows", "supply_demand", "valuation",
    "institutional", "social", "catalyst", "technical",
)

CANDIDATE_FIELDS = [
    "run_id", "asset_id", "symbol", "name", "asset_class", "group", "venue",
    "quote_currency", "as_of_utc", "retrieved_at_utc", "price",
    "change_1d_pct", "change_7d_pct", "change_30d_pct", "change_90d_pct",
    "change_365d_pct", "dollar_volume_24h", "market_cap_usd",
    "discovery_score", "validation_score", "readiness_score",
    "lateness_penalty", "opportunity_score", "signal_coverage_pct",
    "lateness_label", "status", "confidence", "entry_candidate_eligible",
    "primary_evidence_count", "evidence_domains", "evidence_urls",
    "drivers", "counter_evidence", "data_gaps", "entry_condition",
    "invalidation", "risk_reward", "gates", "source_url", "data_grade",
]

SIGNAL_FIELDS = [
    "run_id", "asset_id", "symbol", "category", "available", "score",
    "confidence", "rationale", "unavailable_reason", "metrics_json",
    "evidence_count", "evidence_urls",
]


@dataclass
class EngineConfig:
    groups: tuple[str, ...] = ()
    asset_ids: tuple[str, ...] = ()
    limit: Optional[int] = None
    offline: bool = False
    fixtures_path: Optional[Path] = None
    include_sec: bool = True
    include_social: bool = True
    include_github: bool = True
    include_governance: bool = True
    include_cftc: bool = True
    output_dir: Optional[Path] = None
    run_label: str = "engine"
    now: Optional[datetime] = None


@dataclass
class AssetData:
    asset: Asset
    observation: Optional[Observation]
    context: SignalContext
    errors: list[str] = field(default_factory=list)


@dataclass
class RunResult:
    run_id: str
    run_dir: Path
    candidates: list[Candidate]
    meta: dict
    provider_status: dict


def _fixture_path(config: EngineConfig) -> Path:
    if config.fixtures_path:
        return Path(config.fixtures_path)
    from .config import FIXTURE_DIR
    return FIXTURE_DIR / "market_fixtures.json"


def _observation_from_fixture(asset: Asset, item: dict) -> Observation:
    bars = [Bar.from_dict(b) for b in item.get("bars", [])]
    price = float(item.get("price") or (bars[-1].close if bars else 0))
    return Observation(
        asset_id=asset.asset_id,
        as_of_utc=str(item.get("as_of_utc") or iso(utc_now())),
        retrieved_at_utc=str(item.get("retrieved_at_utc") or iso(utc_now())),
        price=price,
        currency=str(item.get("currency") or asset.quote_currency),
        provider="fixture",
        source_url=str(item.get("source_url") or f"https://fixtures.local/{asset.asset_id}"),
        bars=bars,
        change_1d_pct=item.get("change_1d_pct"),
        change_7d_pct=item.get("change_7d_pct"),
        change_30d_pct=item.get("change_30d_pct"),
        change_90d_pct=item.get("change_90d_pct"),
        change_365d_pct=item.get("change_365d_pct"),
        volume_24h_usd=item.get("volume_24h_usd"),
        market_cap_usd=item.get("market_cap_usd"),
        circulating_supply=item.get("circulating_supply"),
        total_supply=item.get("total_supply"),
        max_supply=item.get("max_supply"),
        extras=dict(item.get("extras") or {}),
    )


def _load_fixtures(config: EngineConfig, assets: list[Asset]) -> tuple[dict[str, AssetData], dict]:
    path = _fixture_path(config)
    payload = json.loads(path.read_text(encoding="utf-8"))
    data = payload.get("assets") or {}
    context_payload = payload.get("context") or {}
    benchmark_payload = payload.get("benchmarks") or {}

    benchmark_bars = {
        symbol: [Bar.from_dict(b) for b in bars]
        for symbol, bars in benchmark_payload.items()
    }
    out = {}
    for asset in assets:
        item = data.get(asset.asset_id)
        if not item:
            ctx = SignalContext(retrieved_at_utc=iso(utc_now()), benchmark_bars=benchmark_bars)
            out[asset.asset_id] = AssetData(asset, None, ctx, ["No fixture data for asset."])
            continue
        obs = _observation_from_fixture(asset, item)
        ctx = SignalContext(
            retrieved_at_utc=obs.retrieved_at_utc,
            defillama_fees=context_payload.get("defillama_fees") or {},
            defillama_protocol=context_payload.get("defillama_protocol") or {},
            coingecko=context_payload.get("coingecko") or {},
            sec_submissions=context_payload.get("sec_submissions") or {},
            sec_facts=context_payload.get("sec_facts") or {},
            github=context_payload.get("github") or {},
            social=context_payload.get("social") or {},
            governance=context_payload.get("governance") or {},
            benchmark_bars=benchmark_bars,
            fx_checks=context_payload.get("fx_checks") or {},
            social_api_url=context_payload.get("social_api_url") or "",
            cftc=context_payload.get("cftc") or {},
        )
        out[asset.asset_id] = AssetData(asset, obs, ctx, [])
    return out, payload


def _build_observation(asset: Asset, chart: yahoo.YahooChart, cg: Optional[dict]) -> Observation:
    changes = yahoo.all_period_returns(chart.bars)
    price = float(chart.meta.get("regularMarketPrice") or chart.bars[-1].close)
    last_volume = chart.bars[-1].volume if chart.bars else None
    dollar_volume = (last_volume * price) if last_volume else None

    market_cap = None
    circ = None
    total = None
    max_supply = None
    if cg:
        market_cap = cg.get("market_cap")
        circ = cg.get("circulating_supply")
        total = cg.get("total_supply")
        max_supply = cg.get("max_supply")

    return Observation(
        asset_id=asset.asset_id,
        as_of_utc=chart.source_timestamp_utc,
        retrieved_at_utc=chart.retrieved_at_utc,
        price=price,
        currency=str(chart.meta.get("currency") or asset.quote_currency),
        provider="yahoo",
        source_url=chart.url,
        bars=chart.bars,
        change_1d_pct=changes["change_1d_pct"],
        change_7d_pct=changes["change_7d_pct"],
        change_30d_pct=changes["change_30d_pct"],
        change_90d_pct=changes["change_90d_pct"],
        change_365d_pct=changes["change_365d_pct"],
        volume_24h_usd=dollar_volume,
        market_cap_usd=market_cap,
        circulating_supply=circ,
        total_supply=total,
        max_supply=max_supply,
        extras={"yahoo_meta": {
            "exchange": chart.meta.get("exchangeName"),
            "shortName": chart.meta.get("shortName"),
            "chartPreviousClose": chart.meta.get("chartPreviousClose"),
        }},
    )


def _note_failure(
    failures,
    provider,
    asset_id,
    source_url,
    error,
    *,
    actual_url: Optional[str] = None,
    cache_status: str = "unknown",
    stale: bool = False,
    actual_retrieved_at_utc: str = "",
    retrieved_at_utc: str = "",
    provider_level: Optional[bool] = None,
    asset_level: Optional[bool] = None,
    related_asset_ids: Optional[list[str]] = None,
    category: str = "",
    error_type: str = "",
    scope: str = "",
):
    provider_level = (asset_id is None) if provider_level is None else provider_level
    asset_level = (asset_id is not None) if asset_level is None else asset_level
    related = list(related_asset_ids or [])
    if asset_id and asset_id not in related:
        related.append(asset_id)
    failures.append({
        "provider": provider,
        "asset_id": asset_id,
        "source_url": source_url or None,
        "actual_url": actual_url,
        "attempted": True,
        "success": False,
        "cache_status": cache_status or "unknown",
        "stale": bool(stale),
        "error": str(error),
        "actual_retrieved_at_utc": actual_retrieved_at_utc or None,
        "retrieved_at_utc": retrieved_at_utc or None,
        "provider_level": bool(provider_level),
        "asset_level": bool(asset_level),
        "related_asset_ids": related,
        "category": category or None,
        "error_type": error_type or type(error).__name__,
        "scope": scope or ("asset" if asset_id else "provider"),
    })


def _note_failure_from_request(
    failures,
    client: CachedClient,
    provider: str,
    asset_id: Optional[str],
    source_url: str,
    error,
    related_asset_ids: Optional[list[str]] = None,
    category: str = "",
):
    outcomes = list(client.status(provider).outcomes)
    matching = []
    requested_related = set(related_asset_ids or [])
    for outcome in reversed(outcomes):
        source_match = outcome.source_url == source_url or outcome.url == source_url
        related_match = bool(requested_related & set(outcome.related_asset_ids))
        asset_match = outcome.asset_id in requested_related if outcome.asset_id else False
        if not (source_match or related_match or asset_match):
            continue
        matching.append(outcome)
        break
    latest = matching[0] if matching else None
    related = list(related_asset_ids or [])
    if latest is not None:
        related.extend(latest.related_asset_ids)
    _note_failure(
        failures, provider, asset_id, (latest.source_url or source_url) if latest else source_url, error,
        actual_url=latest.actual_url if latest else None,
        cache_status=latest.cache_status if latest else "unknown",
        stale=latest.stale if latest else False,
        actual_retrieved_at_utc=latest.actual_retrieved_at_utc if latest else "",
        retrieved_at_utc=latest.retrieved_at_utc if latest else "",
        provider_level=latest.provider_level if latest else (asset_id is None),
        asset_level=latest.asset_level if latest else (asset_id is not None),
        related_asset_ids=related,
        category=category,
        error_type=type(error).__name__,
    )


def _latest_retrieved(client, fallback):
    times = [st.last_retrieved_at_utc for st in client.statuses.values() if st.last_retrieved_at_utc]
    return max(times) if times else fallback


def _fetch_context_online(
    assets: list[Asset],
    config: EngineConfig,
    client: CachedClient,
    now: datetime,
    failures: Optional[list] = None,
) -> tuple[dict[str, dict], dict[str, dict], dict[str, dict], dict[str, dict], dict[str, dict], dict[str, dict], dict[str, dict], dict[str, dict], str, dict]:
    fees: dict[str, dict] = {}
    protocols: dict[str, dict] = {}
    cg: dict[str, dict] = {}
    sec_submissions: dict[str, dict] = {}
    sec_facts: dict[str, dict] = {}
    github: dict[str, dict] = {}
    social: dict[str, dict] = {}
    gov: dict[str, dict] = {}
    fx_checks: dict[str, dict] = {}
    social_api_url = ""
    if failures is None:
        failures = []

    crypto_assets = [a for a in assets if a.asset_class == "crypto" and a.coingecko_id]
    crypto_ids = [a.coingecko_id for a in crypto_assets if a.coingecko_id]
    crypto_related = [a.asset_id for a in crypto_assets]
    if crypto_ids:
        try:
            cg = coingecko.fetch_markets(client, crypto_ids, crypto_related)
        except ProviderError as exc:
            source_url = coingecko.markets_url(crypto_ids)
            _note_failure_from_request(
                failures, client, "coingecko", None, source_url, exc,
                related_asset_ids=crypto_related,
            )
            cg = {}

    defillama_related: dict[str, list[str]] = {}
    for asset in assets:
        if asset.defillama_slug:
            defillama_related.setdefault(asset.defillama_slug, []).append(asset.asset_id)
    for slug in sorted(defillama_related):
        related = defillama_related[slug]
        try:
            fees[slug] = {
                "fees": defillama.fetch_fees(client, slug, "dailyFees", related),
                "revenue": defillama.fetch_fees(client, slug, "dailyRevenue", related),
            }
        except ProviderError as exc:
            # Which sub-request failed is preserved in CachedClient/provider_failures;
            # retain this provider-level fallback without inventing a URL suffix.
            source_url = defillama.fees_url(slug, "dailyFees")
            _note_failure_from_request(failures, client, "defillama", None, source_url, exc, related_asset_ids=related)
        try:
            protocols[slug] = defillama.fetch_protocol(client, slug, related)
        except ProviderError as exc:
            _note_failure_from_request(failures, client, "defillama", None, defillama.protocol_url(slug), exc, related_asset_ids=related)

    if config.include_sec:
        sec_related: dict[str, list[str]] = {}
        for asset in assets:
            if asset.asset_class == "equity" and asset.sec_cik:
                sec_related.setdefault(asset.sec_cik, []).append(asset.asset_id)
        for cik in sorted(sec_related):
            related = sec_related[cik]
            try:
                submissions = sec_edgar.fetch_submissions(client, cik, related_asset_ids=related)
                sec_submissions[cik] = submissions
            except ProviderError as exc:
                _note_failure_from_request(failures, client, "sec", None, sec_edgar.submissions_url(cik), exc, related_asset_ids=related)
                continue
            try:
                sec_facts[cik] = sec_edgar.fetch_companyfacts(client, cik, related_asset_ids=related)
            except ProviderError as exc:
                _note_failure_from_request(failures, client, "sec_fundamentals", None, sec_edgar.companyfacts_url(cik), exc, related_asset_ids=related)

    if config.include_github:
        github_related: dict[str, list[str]] = {}
        for asset in assets:
            if asset.asset_class != "crypto":
                continue
            for repo in asset.github_repos:
                github_related.setdefault(repo, []).append(asset.asset_id)
        for repo in sorted(github_related):
            related = github_related[repo]
            try:
                github[repo] = github_api.fetch_activity(client, repo, related_asset_ids=related)
            except ProviderError as exc:
                _note_failure_from_request(
                    failures, client, "github", None, github_api.repo_url(repo), exc,
                    related_asset_ids=related,
                )

    if config.include_governance:
        governance_related: dict[str, list[str]] = {}
        for asset in assets:
            if asset.governance_host:
                governance_related.setdefault(asset.governance_host, []).append(asset.asset_id)
        for host in sorted(governance_related):
            related = governance_related[host]
            try:
                topics = governance.fetch_topics(client, host, related)
            except ProviderError as exc:
                _note_failure_from_request(failures, client, "governance", None, governance.latest_url(host), exc, related_asset_ids=related)
                continue
            for asset in assets:
                if asset.governance_host != host:
                    continue
                summary = governance.summarize(topics, asset.reddit_terms_normalized(), host, 30, now)
                gov[host] = summary
                gov[f"{host}:{asset.asset_id}"] = summary

    if config.include_social:
        all_posts: list[dict] = []
        from .config import SOCIAL_SUBREDDITS
        social_related = [a.asset_id for a in assets]
        for subreddit in SOCIAL_SUBREDDITS:
            try:
                posts = reddit_archive.fetch_posts(client, subreddit, related_asset_ids=social_related)
                all_posts.extend(posts)
            except ProviderError as exc:
                _note_failure_from_request(
                    failures, client, "reddit", None, reddit_archive.search_url(subreddit), exc,
                    related_asset_ids=social_related,
                )
                continue
        if all_posts:
            social_api_url = reddit_archive.search_url(SOCIAL_SUBREDDITS[0])
        for asset in assets:
            summary = reddit_archive.summarize(all_posts, asset.reddit_terms_normalized(), now, 30)
            social[asset.asset_id] = summary

    fx_assets = [a for a in assets if a.asset_class == "fx"]
    if fx_assets:
        fx_related = [a.asset_id for a in fx_assets]
        try:
            rates = frankfurter.fetch_latest(client, "USD", ("EUR", "GBP", "AUD", "JPY", "CHF", "CNY"), fx_related)
            for asset in fx_assets:
                pair = asset.symbol.replace("/", "").upper()
                implied = frankfurter.implied_usd_price(pair, rates.get("rates") or {})
                if implied:
                    fx_checks[asset.asset_id] = {
                        "implied_price": implied,
                        "reference_date": rates.get("date"),
                        "source_url": rates.get("_source_url"),
                        "actual_url": rates.get("_actual_url"),
                        "actual_retrieved_at_utc": rates.get("_retrieved_at_utc"),
                        "retrieved_at_utc": rates.get("_retrieved_at_utc"),
                        "retrieval_timestamp": rates.get("_retrieved_at_utc"),
                        "stale": bool(rates.get("_stale")),
                        "cache_status": rates.get("_cache_status", "unknown"),
                        "provider": "frankfurter",
                        "source": "Frankfurter/ECB reference FX",
                        "independent": True,
                    }
        except ProviderError as exc:
            _note_failure_from_request(
                failures, client, "frankfurter", None,
                frankfurter.latest_url("USD", ("EUR", "GBP", "AUD", "JPY", "CHF", "CNY")), exc,
                related_asset_ids=fx_related,
            )

    return fees, protocols, cg, sec_submissions, sec_facts, github, social, gov, social_api_url, fx_checks


def _benchmark_bars(
    assets: list[Asset],
    client: Optional[CachedClient],
    offline: bool,
    fixtures: Optional[dict],
    failures: Optional[list] = None,
) -> dict[str, list[Bar]]:
    out: dict[str, list[Bar]] = {}
    if offline and fixtures:
        for symbol, bars in (fixtures.get("benchmarks") or {}).items():
            out[symbol] = [Bar.from_dict(b) for b in bars]
        return out
    if client is None:
        return out
    related = [a.asset_id for a in assets]
    for symbol in benchmarks_for(assets):
        try:
            chart = yahoo.fetch_chart(
                client, symbol, "1y", related_asset_ids=related,
                provider_level=True, asset_level=False,
            )
            out[symbol] = chart.bars
        except ProviderError as exc:
            if failures is not None:
                _note_failure_from_request(
                    failures, client, "yahoo", None, yahoo.chart_url(symbol, "1y"), exc,
                    related_asset_ids=related, category="benchmark",
                )
    return out


def _signals_for(asset: Asset, obs: Optional[Observation], ctx: SignalContext, failures: Optional[list] = None) -> dict[str, SignalResult]:
    signals: dict[str, SignalResult] = {}
    for name, module in SIGNAL_MODULES.items():
        if obs is None:
            signals[name] = na(name, "No valid observation for this asset.")
            continue
        try:
            signals[name] = module.evaluate(asset, obs, ctx)
        except Exception as exc:  # keep one bad provider from killing a run
            if failures is not None:
                _note_failure(
                    failures, "signal", asset.asset_id, obs.source_url if obs else "",
                    f"{name}: {type(exc).__name__}: {exc}",
                    cache_status="unknown", stale=False,
                    actual_retrieved_at_utc=obs.retrieved_at_utc if obs else "",
                    retrieved_at_utc=ctx.retrieved_at_utc,
                    provider_level=False, asset_level=True, category=name,
                    error_type=type(exc).__name__,
                )
            signals[name] = na(name, f"Signal error: {type(exc).__name__}: {exc}")
    return signals


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _join(values: list[str]) -> str:
    return " | ".join(str(v) for v in values if str(v))


def _candidate_row(run_id: str, candidate: Candidate) -> dict:
    asset = candidate.asset
    obs = candidate.observation
    scores = candidate.scores
    evidence = candidate.all_evidence()
    domains = sorted(candidate.evidence_domains())
    grades = sorted({e.grade for e in evidence})
    return {
        "run_id": run_id,
        "asset_id": asset.asset_id,
        "symbol": asset.symbol,
        "name": asset.name,
        "asset_class": asset.asset_class,
        "group": asset.group,
        "venue": asset.venue,
        "quote_currency": asset.quote_currency,
        "as_of_utc": obs.as_of_utc if obs else "",
        "retrieved_at_utc": obs.retrieved_at_utc if obs else "",
        "price": obs.price if obs else "",
        "change_1d_pct": obs.change_1d_pct if obs else "",
        "change_7d_pct": obs.change_7d_pct if obs else "",
        "change_30d_pct": obs.change_30d_pct if obs else "",
        "change_90d_pct": obs.change_90d_pct if obs else "",
        "change_365d_pct": obs.change_365d_pct if obs else "",
        "dollar_volume_24h": obs.dollar_volume() if obs else "",
        "market_cap_usd": obs.market_cap_usd if obs else "",
        "discovery_score": scores.discovery,
        "validation_score": scores.validation,
        "readiness_score": scores.readiness,
        "lateness_penalty": scores.lateness_penalty,
        "opportunity_score": scores.opportunity,
        "signal_coverage_pct": scores.coverage_pct,
        "lateness_label": scores.lateness_label,
        "status": scores.status,
        "confidence": scores.confidence,
        "entry_candidate_eligible": scores.entry_candidate_eligible,
        "primary_evidence_count": candidate.primary_evidence_count(),
        "evidence_domains": _join(domains),
        "evidence_urls": _join([e.source_url for e in evidence]),
        "drivers": _join(scores.drivers),
        "counter_evidence": _join(scores.counter_evidence),
        "data_gaps": _join(scores.data_gaps),
        "entry_condition": scores.entry_condition,
        "invalidation": scores.invalidation,
        "risk_reward": scores.risk_reward,
        "gates": _join(scores.gates),
        "source_url": obs.source_url if obs else "",
        "data_grade": "/".join(grades),
    }


def _signal_rows(run_id: str, candidate: Candidate) -> list[dict]:
    rows = []
    for name in SIGNAL_CATEGORIES:
        sig = candidate.signals.get(name)
        if sig is None:
            continue
        rows.append({
            "run_id": run_id,
            "asset_id": candidate.asset.asset_id,
            "symbol": candidate.asset.symbol,
            "category": name,
            "available": sig.available,
            "score": sig.score,
            "confidence": sig.confidence,
            "rationale": sig.rationale,
            "unavailable_reason": sig.unavailable_reason,
            "metrics_json": json.dumps(sig.metrics, sort_keys=True, default=str),
            "evidence_count": len(sig.evidence),
            "evidence_urls": _join([e.source_url for e in sig.evidence]),
        })
    return rows


def _coverage_matrix(candidates: list[Candidate]) -> list[dict]:
    groups = sorted({c.asset.group for c in candidates})
    rows = []
    for category in SIGNAL_CATEGORIES:
        row = {"signal": category}
        for group in groups:
            members = [c for c in candidates if c.asset.group == group]
            available = sum(1 for c in members if c.signals.get(category) and c.signals[category].available)
            row[group] = f"{available}/{len(members)}" if members else "-"
        rows.append(row)
    return rows


def _event_matches_asset(event: dict, asset_id: str) -> bool:
    if event.get("asset_id") == asset_id:
        return True
    related = event.get("related_asset_ids") or []
    if asset_id in related:
        return True
    # RequestOutcome.to_dict uses related_asset_ids; legacy provider failures
    # may carry a single id. No IDs are inferred from URLs or symbols.
    return event.get("asset_id") == asset_id or event.get("asset_id") in {asset_id}


def _build_asset_status(
    assets: list[Asset],
    candidates: list[Candidate],
    provider_status: dict,
    provider_failures: list,
    signal_failures: list,
    errors: dict,
) -> list[dict]:
    by_asset = {c.asset.asset_id: c for c in candidates}
    requests = [
        outcome
        for status in provider_status.values()
        for outcome in (status.get("outcomes") or [])
    ]
    provider_failure_rows = list(provider_failures or [])
    signal_failure_rows = list(signal_failures or [])
    rows = []
    for asset in assets:
        asset_id = asset.asset_id
        candidate = by_asset.get(asset_id)
        obs = candidate.observation if candidate else None
        matching_requests = [e for e in requests if _event_matches_asset(e, asset_id)]
        matching_provider_failures = [e for e in provider_failure_rows if _event_matches_asset(e, asset_id)]
        matching_signal_failures = [e for e in signal_failure_rows if _event_matches_asset(e, asset_id)]
        asset_errors = list(errors.get(asset_id, []) or [])
        matching = matching_requests + matching_provider_failures + matching_signal_failures
        matching_failed = [e for e in matching if e.get("attempted", True) and not e.get("success", True)]
        matching_errors = [
            str(e.get("error")) for e in matching if e.get("error")
        ] + [str(e) for e in asset_errors] + [
            str(e.get("unavailable_reason")) for e in matching_signal_failures if e.get("unavailable_reason")
        ]
        observation_available = obs is not None
        attempted = bool(matching or obs or asset_errors)
        success = None if not attempted else bool(observation_available and not matching_failed and not matching_errors)
        latest = matching_requests[-1] if matching_requests else None
        for event in reversed(matching_requests):
            latest = event
            break
        provider = obs.provider if obs else (latest or {}).get("provider") or (matching_provider_failures[-1].get("provider") if matching_provider_failures else None)
        source_url = obs.source_url if obs else None
        if not source_url and latest:
            source_url = latest.get("source_url") or latest.get("url")
        if not source_url and matching_provider_failures:
            source_url = matching_provider_failures[-1].get("source_url")
        actual_url = None
        retrieved_at_utc = obs.retrieved_at_utc if obs else None
        actual_retrieved_at_utc = obs.retrieved_at_utc if obs else None
        stale = None if not matching else any(bool(e.get("stale")) for e in matching)
        cache_status = (latest or {}).get("cache_status", "unknown")
        if latest:
            actual_url = latest.get("actual_url")
            retrieved_at_utc = latest.get("retrieved_at_utc") or retrieved_at_utc
            actual_retrieved_at_utc = latest.get("actual_retrieved_at_utc") or actual_retrieved_at_utc
            cache_status = latest.get("cache_status", cache_status)
            provider = latest.get("provider") or provider
            source_url = latest.get("source_url") or source_url
        signals = (candidate.signals if candidate else {}) or {}
        signals_total = len(SIGNAL_CATEGORIES)
        signals_available = sum(1 for name in SIGNAL_CATEGORIES if signals.get(name) and signals[name].available)
        unavailable_reasons = [signals[name].unavailable_reason for name in SIGNAL_CATEGORIES if signals.get(name) and not signals[name].available]
        data_gaps = list(candidate.scores.data_gaps) if candidate else list(asset_errors)
        rows.append({
            "asset_id": asset_id,
            "symbol": asset.symbol,
            "name": asset.name,
            "asset_class": asset.asset_class,
            "group": asset.group,
            "observation_available": observation_available,
            "attempted": attempted,
            "success": success,
            "stale": stale,
            "cache_status": cache_status or "unknown",
            "error": "; ".join(matching_errors) or None,
            "provider": provider,
            "source_url": source_url,
            "actual_url": actual_url,
            "retrieved_at_utc": retrieved_at_utc,
            "actual_retrieved_at_utc": actual_retrieved_at_utc,
            "provider_level": False,
            "asset_level": True,
            "scope": "asset",
            "related_asset_ids": [asset_id],
            "signals_total": signals_total,
            "signals_available": signals_available,
            "unavailable_reasons": unavailable_reasons,
            "data_gaps": data_gaps,
            "provider_failures": matching_provider_failures,
            "signal_failures": matching_signal_failures,
            "errors": asset_errors,
        })
    return rows


def _partial_failure(provider_failures: list, signal_failures: list, errors: dict, provider_status: dict, asset_status: list[dict]) -> bool:
    provider_diagnostic = any(
        status.get("failure_count", 0)
        or status.get("errors", [])
        or status.get("stale_count", 0)
        or status.get("stale_fallbacks", 0)
        or status.get("cache_read_error_count", 0)
        or status.get("cache_write_error_count", 0)
        or status.get("cache_parse_error_count", 0)
        or any(
            outcome.get("cache_read_error")
            or outcome.get("cache_write_error")
            or outcome.get("cache_parse_error")
            or outcome.get("cache_status") in {"cache_read_error", "cache_write_error", "cache_parse_error", "network_parse_error"}
            for outcome in (status.get("outcomes") or [])
        )
        for status in provider_status.values()
    )
    asset_diagnostic = any(
        item.get("attempted") and item.get("success") is False
        for item in asset_status
    )
    return bool(provider_failures or signal_failures or errors or provider_diagnostic or asset_diagnostic)


def _render_report(run_id: str, started: datetime, finished: datetime, candidates: list[Candidate], config: EngineConfig, provider_status: dict, asset_status: Optional[list[dict]] = None) -> str:
    ordered = sorted(
        candidates,
        key=lambda c: (c.scores.opportunity if c.scores.opportunity is not None else -1),
        reverse=True,
    )
    status_counts: dict[str, int] = {}
    for c in candidates:
        status_counts[c.scores.status] = status_counts.get(c.scores.status, 0) + 1

    lines = [
        f"# Multi-Asset Discovery Engine - Run {run_id}",
        "",
        f"- Started (UTC): {started.isoformat()}",
        f"- Finished (UTC): {finished.isoformat()}",
        f"- Engine version: {VERSION}",
        f"- Mode: {'offline fixtures' if config.offline else 'live free sources'}",
        f"- Assets evaluated: {len(candidates)}",
        f"- Groups: {', '.join(sorted({c.asset.group for c in candidates}))}",
        "",
        "> Research support only. No buy or sell recommendation. Scores rank research "
        "attention; they are not probabilities of profit.",
        "",
        "## Status summary",
        "",
    ]
    for status, count in sorted(status_counts.items()):
        lines.append(f"- {status}: {count}")

    lines += [
        "",
        "## Ranked candidates",
        "",
        "| Rank | Asset | Group | Discovery | Validation | Readiness | Lateness | Opportunity | Status |",
        "|---:|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for i, c in enumerate(ordered, 1):
        s = c.scores
        fmt = lambda v: f"{v:.0f}" if v is not None else "N/A"
        lines.append(
            f"| {i} | {c.asset.symbol} ({c.asset.name}) | {c.asset.group} "
            f"| {fmt(s.discovery)} | {fmt(s.validation)} | {fmt(s.readiness)} "
            f"| {fmt(s.lateness_penalty)} | {fmt(s.opportunity)} | {s.status} |"
        )

    priorities = [c for c in ordered if c.scores.status == "Research Priority"]
    lines += ["", "## Research priorities", ""]
    if not priorities:
        lines.append("No asset met all Research Priority thresholds in this run.")
    for c in priorities:
        s = c.scores
        lines += [
            f"### {c.asset.symbol} - {c.asset.name}",
            "",
            f"- Group: {c.asset.group}; venue: {c.asset.venue}; quote: {c.asset.quote_currency}",
            f"- Discovery {s.discovery:.1f} / Validation {s.validation:.1f} / Readiness {s.readiness:.1f} / Lateness {s.lateness_penalty:.1f}",
            f"- Drivers: {_join(s.drivers) or 'N/A'}",
            f"- Counter-evidence: {_join(s.counter_evidence) or 'none flagged'}",
            f"- Entry condition: {s.entry_condition or 'N/A'}",
            f"- Invalidation: {s.invalidation or 'N/A'}",
            f"- Estimated risk/reward: {s.risk_reward:.2f}" if s.risk_reward is not None else "- Estimated risk/reward: N/A",
            f"- Data gaps: {_join(s.data_gaps) or 'none'}",
            "",
        ]

    extended = [c for c in ordered if c.scores.lateness_label in ("Late", "Extended")]
    lines += ["", "## Lateness watch", ""]
    if not extended:
        lines.append("No asset was flagged Late or Extended in this run.")
    else:
        lines.append("| Asset | 30d % | 90d % | Lateness | Label |")
        lines.append("|---|---:|---:|---:|---|")
        for c in extended:
            obs = c.observation
            lines.append(
                f"| {c.asset.symbol} | {obs.change_30d_pct if obs else 'N/A'} "
                f"| {obs.change_90d_pct if obs else 'N/A'} "
                f"| {c.scores.lateness_penalty:.0f} | {c.scores.lateness_label} |"
            )

    lines += ["", "## Signal coverage by group", ""]
    matrix = _coverage_matrix(candidates)
    groups = sorted({c.asset.group for c in candidates})
    lines.append("| Signal | " + " | ".join(groups) + " |")
    lines.append("|---|" + "|".join("---" for _ in groups) + "|")
    for row in matrix:
        lines.append("| " + row["signal"] + " | " + " | ".join(row[g] for g in groups) + " |")

    lines += [
        "",
        "## Data gaps",
        "",
        "Gaps are explicit. A missing signal is not scored as zero.",
        "",
    ]
    gap_counts: dict[str, int] = {}
    for c in candidates:
        for gap in c.scores.data_gaps:
            gap_counts[gap] = gap_counts.get(gap, 0) + 1
    for gap, count in sorted(gap_counts.items(), key=lambda x: (-x[1], x[0]))[:20]:
        lines.append(f"- ({count}) {gap}")

    lines += [
        "",
        "## Provider status",
        "",
        "| Provider | Calls | Cache hits | Stale fallbacks | Errors |",
        "|---|---:|---:|---:|---|",
    ]
    for name, status in sorted(provider_status.items()):
        lines.append(
            f"| {name} | {status.get('calls', 0)} | {status.get('cache_hits', 0)} "
            f"| {status.get('stale_fallbacks', 0)} | {len(status.get('errors', []))} |"
        )

    lines += ["", "## Per-asset provider observability", ""]
    rendered_asset_status = list(asset_status or [])
    if rendered_asset_status:
        lines += [
            "| Asset | Observation | Attempted | Success | Stale | Cache | Provider | Error |",
            "|---|---:|---:|---:|---:|---|---|---|",
        ]
        for item in rendered_asset_status:
            lines.append(
                f"| {item['asset_id']} | {item['observation_available']} | {item['attempted']} "
                f"| {item['success'] if item['success'] is not None else 'n/a'} | {item['stale'] if item['stale'] is not None else 'n/a'} "
                f"| {item['cache_status']} | {item.get('provider') or 'n/a'} "
                f"| {(item.get('error') or 'n/a').replace(chr(10), ' ').replace(chr(124), '\\\\|')} |"
            )
    else:
        lines.append("No per-asset provider outcomes were recorded; unknown is not zero.")
    lines += [
        "",
        "## Method",
        "",
        "- Discovery Score: weighted average of seven non-technical signal families; weights "
        "renormalized over available signals; suppressed below 30% coverage.",
        "- Validation Score: source grade, domain independence, primary-source ratio, freshness and coverage.",
        "- Readiness Score: technical timing, defined invalidation, structural risk/reward and liquidity.",
        "- Lateness Filter: 30d/90d return, distance from the long moving average, RSI and range position.",
        "- Technical structure is timing confirmation only and is excluded from Discovery.",
        "- Status is assigned after scoring; automation never emits Entry Candidate.",
        "",
        "## Limitations",
        "",
        "- Free providers can be delayed, rate-limited or unavailable; cached data may be stale.",
        "- Yahoo Finance is an unofficial endpoint, not a contractual data feed.",
        "- DefiLlama and CoinGecko are secondary aggregators with their own definitions.",
        "- Reddit is accessed through an archive and is grade C; X/Twitter is unavailable.",
        "- Commodity inventories, futures curves, CFTC positioning, ETF creation data and "
        "central-bank calendars are not integrated in this version.",
        "- Scoring thresholds are initial research priors, not calibrated probabilities.",
        "",
        f"_{DISCLAIMER}_",
        "",
    ]
    return "\n".join(lines)


def run_engine(config: Optional[EngineConfig] = None) -> RunResult:
    config = config or EngineConfig()
    started = config.now or utc_now()
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    run_id = f"{started.strftime('%Y%m%d_%H%M%S')}_{config.run_label}"
    run_dir = Path(config.output_dir) if config.output_dir else RUN_DIR / f"run_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=True)

    assets = filter_assets(config.groups, config.asset_ids, config.limit)
    if not assets:
        raise ValueError("No assets matched the requested groups/IDs.")
    requested_assets = list(assets)

    client = CachedClient()
    errors: dict[str, list[str]] = {}
    provider_failures: list = []
    signal_failures: list = []

    if config.offline:
        data, fixtures = _load_fixtures(config, assets)
        # In fixture mode only the assets with fixture data are meaningful.
        assets = [a for a in assets if data.get(a.asset_id) and data[a.asset_id].observation]
        if not assets:
            raise ValueError("Offline mode: no requested asset has fixture data.")
    else:
        fixtures = None
        fees, protocols, cg, sec_sub, sec_facts, github, social, gov, social_api_url, fx_checks = _fetch_context_online(
            assets, config, client, started, provider_failures
        )
        bench = _benchmark_bars(assets, client, False, None, provider_failures)
        cftc_data = {}
        if config.include_cftc:
            cftc_related = [a.asset_id for a in requested_assets if a.cftc_markets or a.asset_class in {"commodity", "fx", "rate", "etf"}]
            cftc_source = cftc.annual_url(date.today().year)
            try:
                cftc_data = cftc.fetch_history(client, related_asset_ids=cftc_related)
                cftc_meta = cftc_data.get("__meta__") if isinstance(cftc_data, dict) else None
                if isinstance(cftc_meta, dict) and cftc_meta.get("success") is False:
                    _note_failure(
                        provider_failures, "cftc", None, cftc_meta.get("source_url") or cftc_source,
                        cftc_meta.get("error") or "CFTC returned no data",
                        actual_url=cftc_meta.get("actual_url"),
                        cache_status=cftc_meta.get("cache_status", "unknown"),
                        stale=bool(cftc_meta.get("stale")),
                        actual_retrieved_at_utc=cftc_meta.get("actual_retrieved_at_utc") or "",
                        retrieved_at_utc=cftc_meta.get("retrieved_at_utc") or "",
                        provider_level=cftc_meta.get("provider_level", True),
                        asset_level=cftc_meta.get("asset_level", False),
                        related_asset_ids=cftc_related, category="cftc",
                        error_type=cftc_meta.get("error_type", "ProviderError"),
                    )
                elif not cftc_data or (len(cftc_data) == 1 and isinstance(cftc_meta, dict) and not cftc_meta.get("success", True)):
                    _note_failure(
                        provider_failures, "cftc", None, cftc_source, "CFTC returned no data",
                        cache_status="miss", provider_level=True, asset_level=False,
                        related_asset_ids=cftc_related, category="cftc",
                    )
            except ProviderError as exc:
                _note_failure_from_request(
                    provider_failures, client, "cftc", None, cftc_source, exc,
                    related_asset_ids=cftc_related, category="cftc",
                )
                cftc_data = {}
        data = {}
        for asset in assets:
            asset_errors = []
            cg_item = cg.get(asset.coingecko_id or "") if asset.coingecko_id else None
            try:
                chart = yahoo.fetch_chart(
                    client, asset.provider_symbol, "1y", asset_id=asset.asset_id,
                    provider_level=False, asset_level=True,
                )
                obs = _build_observation(asset, chart, cg_item)
            except ProviderError as exc:
                asset_errors.append(f"Market data: {exc}")
                _note_failure_from_request(
                    provider_failures, client, "yahoo", asset.asset_id,
                    yahoo.chart_url(asset.provider_symbol, "1y"), exc,
                    category="market_data",
                )
                obs = None
            ctx = SignalContext(
                retrieved_at_utc=_latest_retrieved(client, iso(started)),
                defillama_fees=fees,
                defillama_protocol=protocols,
                coingecko=cg,
                sec_submissions=sec_sub,
                sec_facts=sec_facts,
                github=github,
                social=social,
                governance=gov,
                benchmark_bars=bench,
                fx_checks=fx_checks,
                social_api_url=social_api_url,
                cftc=cftc_data,
            )
            data[asset.asset_id] = AssetData(asset, obs, ctx, asset_errors)
            if asset_errors:
                errors[asset.asset_id] = asset_errors

    candidates: list[Candidate] = []
    for asset in assets:
        item = data.get(asset.asset_id)
        if item is None:
            ctx = SignalContext(retrieved_at_utc=iso(started))
            item = AssetData(asset, None, ctx, ["No data bundle."])
        signals = _signals_for(asset, item.observation, item.context, signal_failures)
        scores = aggregate(asset, item.observation, signals)
        if item.errors:
            scores.data_gaps = list(scores.data_gaps) + item.errors
        candidates.append(Candidate(asset, item.observation, signals, scores))

    finished = utc_now()
    provider_status = {name: status.to_dict() for name, status in client.statuses.items()}
    asset_status = _build_asset_status(
        requested_assets, candidates, provider_status, provider_failures, signal_failures, errors,
    )

    candidate_rows = [_candidate_row(run_id, c) for c in candidates]
    signal_rows = [row for c in candidates for row in _signal_rows(run_id, c)]
    evidence_rows = [
        {
            "run_id": run_id,
            "asset_id": c.asset.asset_id,
            "symbol": c.asset.symbol,
            "category": category,
            **e.to_dict(),
        }
        for c in candidates
        for category, sig in c.signals.items()
        for e in sig.evidence
    ]

    _write_csv(run_dir / "candidates.csv", candidate_rows, CANDIDATE_FIELDS)
    _write_csv(run_dir / "signals.csv", signal_rows, SIGNAL_FIELDS)
    with (run_dir / "evidence.jsonl").open("w", encoding="utf-8") as handle:
        for row in evidence_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    observations = {
        c.asset.asset_id: c.observation.to_dict()
        for c in candidates if c.observation is not None
    }
    (run_dir / "observations.json").write_text(
        json.dumps(observations, indent=2), encoding="utf-8"
    )

    meta = {
        "engine_version": VERSION,
        "run_id": run_id,
        "started_at_utc": started.isoformat(),
        "finished_at_utc": finished.isoformat(),
        "mode": "offline" if config.offline else "live",
        "config": {
            "groups": list(config.groups),
            "asset_ids": list(config.asset_ids),
            "limit": config.limit,
            "include_sec": config.include_sec,
            "include_social": config.include_social,
            "include_github": config.include_github,
            "include_governance": config.include_governance,
            "include_cftc": config.include_cftc,
        },
        "asset_count": len(candidates),
        "status_counts": {
            status: sum(1 for c in candidates if c.scores.status == status)
            for status in sorted({c.scores.status for c in candidates})
        },
        "group_counts": {
            group: sum(1 for c in candidates if c.asset.group == group)
            for group in GROUPS
            if any(c.asset.group == group for c in candidates)
        },
        "provider_status": provider_status,
        "asset_status": asset_status,
        "errors": errors,
        "provider_failures": provider_failures,
        "signal_failures": signal_failures,
        "partial_failure": _partial_failure(provider_failures, signal_failures, errors, provider_status, asset_status),
        "outputs": [
            "candidates.csv", "signals.csv", "evidence.jsonl",
            "observations.json", "report.md", "run_meta.json",
        ],
        "disclaimer": DISCLAIMER,
    }
    (run_dir / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (run_dir / "report.md").write_text(
        _render_report(run_id, started, finished, candidates, config, provider_status, asset_status),
        encoding="utf-8",
    )

    return RunResult(
        run_id=run_id,
        run_dir=run_dir,
        candidates=candidates,
        meta=meta,
        provider_status=provider_status,
    )
