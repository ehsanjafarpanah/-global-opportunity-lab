"""CFTC Commitments of Traders adapter (primary, free, no key).

The CFTC publishes weekly futures-only positioning for commodities, energy,
FX and Treasury futures. This is genuine institutional positioning data, not a
price/volume proxy, and it is a primary government source (grade A).

Dataset: annual ZIP of the legacy futures-only report.
    https://www.cftc.gov/files/dea/history/deacot{year}.zip

The ZIP contains ``annual.txt`` (about 19 MB for a full year). We download it at
most once per day, parse it once, and cache a compact per-market JSON. Reports
are published on Friday for the prior Tuesday, so the newest data is lagged.

Fields used:
    Open Interest (All)
    Noncommercial Positions-Long (All)
    Noncommercial Positions-Short (All)
    Noncommercial Positions-Spreading (All)
    Commercial Positions-Long (All)
    Commercial Positions-Short (All)
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..config import CACHE_DIR, USER_AGENT
from ..indicators import percentile_rank
from .http import RequestOutcome

REPORT_PAGE = "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"
CACHE_SUBDIR = "cftc"
CACHE_TTL_SECONDS = 24 * 60 * 60
MIN_INTERVAL_HOURS = 12

COL_MARKET = 0
COL_DATE = 2
COL_OI = 7
COL_NC_LONG = 8
COL_NC_SHORT = 9
COL_NC_SPREAD = 10
COL_COMM_LONG = 11
COL_COMM_SHORT = 12


def annual_url(year: int) -> str:
    return f"https://www.cftc.gov/files/dea/history/deacot{year}.zip"


def _cache_path(year: int) -> Path:
    directory = Path(CACHE_DIR) / CACHE_SUBDIR
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"annual_{year}.json"


def _num(value) -> Optional[float]:
    text = str(value or "").replace(",", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_annual_text(text: str) -> dict[str, list[dict]]:
    """Parse the CFTC annual CSV into per-market, date-ascending rows."""
    out: dict[str, list[dict]] = {}
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        return out
    for row in reader:
        if len(row) <= COL_COMM_SHORT:
            continue
        name = (row[COL_MARKET] or "").strip()
        day = (row[COL_DATE] or "").strip()
        oi = _num(row[COL_OI])
        if not name or not day or oi is None or oi <= 0:
            continue
        out.setdefault(name, []).append({
            "date": day,
            "open_interest": oi,
            "noncomm_long": _num(row[COL_NC_LONG]) or 0.0,
            "noncomm_short": _num(row[COL_NC_SHORT]) or 0.0,
            "noncomm_spread": _num(row[COL_NC_SPREAD]) or 0.0,
            "comm_long": _num(row[COL_COMM_LONG]) or 0.0,
            "comm_short": _num(row[COL_COMM_SHORT]) or 0.0,
        })
    for rows in out.values():
        rows.sort(key=lambda r: r["date"])
    return out


def _download(year: int, timeout: int = 120, diagnostic: Optional[list[str]] = None) -> Optional[str]:
    source_url = annual_url(year)
    request = Request(source_url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/zip,application/octet-stream,*/*",
    })
    def note(message: str) -> None:
        if diagnostic is not None:
            diagnostic.append(message)
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        note(f"{type(exc).__name__}: {exc}")
        return None
    if not payload:
        note("CFTC annual dataset returned an empty response")
        return None
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
        name = archive.namelist()[0]
        raw = archive.read(name)
    except (zipfile.BadZipFile, KeyError, OSError, IndexError) as exc:
        note(f"{type(exc).__name__}: {exc}")
        return None
    return raw.decode("latin-1", errors="replace")


def _read_cache(path: Path, diagnostics: Optional[list[dict]] = None) -> Optional[dict]:
    def note(message: str, error_type: str = "CacheError", cache_status: str = "cache_read_error") -> None:
        if diagnostics is not None:
            diagnostics.append({"cache_status": cache_status, "error": message, "error_type": error_type})
    try:
        if not path.exists():
            return None
    except OSError as exc:
        note(f"{type(exc).__name__}: {exc}", type(exc).__name__, "cache_read_error")
        return None
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        note(f"{type(exc).__name__}: {exc}", type(exc).__name__, "cache_read_error")
        return None
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError) as exc:
        note(f"{type(exc).__name__}: {exc}", type(exc).__name__, "cache_parse_error")
        return None
    if not isinstance(payload, dict):
        note("CFTC cached payload is not an object")
        return None
    if _cache_age_hours(payload) is None:
        note("Invalid or missing retrieved_at_utc in CFTC cache", "ValueError")
        return None
    return payload


def _cache_age_hours(payload: dict) -> Optional[float]:
    try:
        retrieved_value = payload["retrieved_at_utc"]
        if not isinstance(retrieved_value, str):
            return None
        retrieved = datetime.fromisoformat(retrieved_value.replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if retrieved.tzinfo is None:
        retrieved = retrieved.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - retrieved).total_seconds() / 3600.0


def _record_outcome(
    client,
    *,
    cache_status: str,
    success: bool,
    error: str = "",
    source_url: str,
    actual_url: Optional[str] = None,
    actual_retrieved_at_utc: str = "",
    retrieved_at_utc: str = "",
    stale: bool = False,
    cache_read_error: str = "",
    cache_write_error: str = "",
    cache_parse_error: str = "",
    error_type: str = "",
    related_asset_ids: Optional[list[str]] = None,
) -> None:
    status = client.status("cftc")
    status.record(RequestOutcome(
        provider="cftc", url=source_url, source_url=source_url,
        attempted=True, success=success, cache_status=cache_status, stale=stale,
        error=error, actual_retrieved_at_utc=actual_retrieved_at_utc,
        retrieved_at_utc=retrieved_at_utc, asset_id=None,
        provider_level=True, asset_level=False, actual_url=actual_url,
        related_asset_ids=list(related_asset_ids or []), cache_read_error=cache_read_error,
        cache_write_error=cache_write_error, cache_parse_error=cache_parse_error,
        error_type=error_type,
    ))


def _meta(
    *,
    source_url: str,
    actual_retrieved_at_utc: str = "",
    retrieved_at_utc: str = "",
    stale: bool,
    cache_status: str,
    attempted: bool = True,
    success: bool,
    error: str = "",
    actual_url: Optional[str] = None,
    cache_read_error: str = "",
    cache_write_error: str = "",
    cache_parse_error: str = "",
    error_type: str = "",
    related_asset_ids: Optional[list[str]] = None,
) -> dict:
    return {
        "actual_retrieved_at_utc": actual_retrieved_at_utc or None,
        "retrieved_at_utc": retrieved_at_utc or None,
        "source_url": source_url,
        "actual_url": actual_url,
        "stale": stale,
        "cache_status": cache_status,
        "attempted": attempted,
        "success": success,
        "error": error,
        "provider_level": True,
        "asset_level": False,
        "asset_id": None,
        "related_asset_ids": list(related_asset_ids or []),
        "cache_read_error": cache_read_error,
        "cache_write_error": cache_write_error,
        "cache_parse_error": cache_parse_error,
        "error_type": error_type,
    }


def fetch_history(client, year: Optional[int] = None, related_asset_ids: Optional[list[str]] = None) -> dict[str, list[dict]]:
    """Return per-market rows + ``__meta__``; failures retain diagnostics; never raises."""
    year = year or date.today().year
    related_asset_ids = list(related_asset_ids or [])
    status = client.status("cftc")
    path = _cache_path(year)
    cache_read_diagnostics: list[dict] = []
    cached = _read_cache(path, cache_read_diagnostics)
    source_url = annual_url(year)

    def emit_cache_diagnostic(diagnostic: dict, kind: str = "cache_read_error") -> None:
        message = diagnostic.get("error", "CFTC cache diagnostic")
        extra = {"cache_read_error": message} if kind == "cache_read_error" else {"cache_write_error": message} if kind == "cache_write_error" else {"cache_parse_error": message}
        _record_outcome(
            client, cache_status=kind, success=False, error=message,
            source_url=source_url, error_type=diagnostic.get("error_type", ""), related_asset_ids=related_asset_ids,
            **extra,
        )
        status.errors.append(message)

    for diagnostic in cache_read_diagnostics:
        emit_cache_diagnostic(diagnostic, diagnostic.get("cache_status", "cache_read_error"))

    if cached:
        age = _cache_age_hours(cached)
        if age is not None and age < MIN_INTERVAL_HOURS:
            status.cache_hits += 1
            status.last_url = source_url
            status.last_retrieved_at_utc = cached.get("retrieved_at_utc", "")
            markets = dict(cached.get("markets") or {})
            markets["__meta__"] = _meta(
                actual_retrieved_at_utc=cached.get("retrieved_at_utc", ""),
                retrieved_at_utc=cached.get("retrieved_at_utc", ""),
                source_url=cached.get("source_url", source_url), actual_url=cached.get("actual_url"),
                stale=False, cache_status="cache", success=True,
                related_asset_ids=related_asset_ids,
            )
            _record_outcome(
                client, cache_status="cache", success=True, source_url=source_url,
                actual_url=cached.get("actual_url"),
                actual_retrieved_at_utc=cached.get("retrieved_at_utc", ""), retrieved_at_utc=cached.get("retrieved_at_utc", ""),
                related_asset_ids=related_asset_ids,
            )
            return markets

    status.calls += 1
    download_diagnostic: list[str] = []
    text = _download(year, diagnostic=download_diagnostic)
    if text:
        markets = parse_annual_text(text)
        now = datetime.now(timezone.utc).isoformat()
        payload = {"retrieved_at_utc": now, "year": year, "source_url": source_url, "markets": markets}
        cache_write_error = ""
        try:
            serialized = json.dumps(payload)
            path.write_text(serialized, encoding="utf-8")
        except (OSError, ValueError, TypeError) as exc:
            cache_write_error = f"{type(exc).__name__}: {exc}"
            status.errors.append(cache_write_error)
            emit_cache_diagnostic({"error": cache_write_error, "error_type": type(exc).__name__}, "cache_write_error")
        status.last_url = source_url
        status.last_retrieved_at_utc = now
        markets["__meta__"] = _meta(
            actual_retrieved_at_utc=now, retrieved_at_utc=now, source_url=source_url,
            stale=False, cache_status="network", success=True, cache_write_error=cache_write_error,
            error_type="CacheWriteError" if cache_write_error else "", related_asset_ids=related_asset_ids,
        )
        _record_outcome(
            client, cache_status="network", success=True, source_url=source_url,
            actual_retrieved_at_utc=now, retrieved_at_utc=now, cache_write_error=cache_write_error,
            error_type="CacheWriteError" if cache_write_error else "", related_asset_ids=related_asset_ids,
        )
        return markets

    failure_reason = download_diagnostic[-1] if download_diagnostic else f"CFTC annual dataset unavailable for {year}"
    status.errors.append(f"CFTC annual dataset unavailable for {year}")
    if failure_reason != f"CFTC annual dataset unavailable for {year}":
        status.errors.append(failure_reason)
    if cached:
        status.stale_fallbacks += 1
        status.last_url = source_url
        status.last_retrieved_at_utc = cached.get("retrieved_at_utc", "")
        markets = dict(cached.get("markets") or {})
        markets["__meta__"] = _meta(
            actual_retrieved_at_utc=cached.get("retrieved_at_utc", ""), retrieved_at_utc=cached.get("retrieved_at_utc", ""),
            source_url=cached.get("source_url", source_url), actual_url=cached.get("actual_url"),
            stale=True, cache_status="stale", success=False, error=failure_reason + "; stale cache used",
            related_asset_ids=related_asset_ids,
        )
        _record_outcome(
            client, cache_status="stale", success=False, stale=True, error=failure_reason + "; stale cache used",
            source_url=source_url, actual_url=cached.get("actual_url"),
            actual_retrieved_at_utc=cached.get("retrieved_at_utc", ""), retrieved_at_utc=cached.get("retrieved_at_utc", ""),
            error_type="ProviderError", related_asset_ids=related_asset_ids,
        )
        return markets

    failure_meta = _meta(
        source_url=source_url, stale=False, cache_status="miss", success=False, error=failure_reason, error_type="ProviderError",
    )
    failure_meta["related_asset_ids"] = related_asset_ids
    _record_outcome(
        client, cache_status="miss", success=False, error=failure_reason,
        source_url=source_url, error_type="ProviderError", related_asset_ids=related_asset_ids,
    )
    return {"__meta__": failure_meta}


def lookup(history: dict[str, list[dict]], names: Iterable[str]) -> Optional[list[dict]]:
    lowered = {key.upper(): key for key in history if key != "__meta__"}
    for name in names:
        key = lowered.get(str(name).strip().upper())
        if key:
            rows = history[key]
            if isinstance(rows, list) and rows:
                return rows
    return None


def match_market(history: dict[str, list[dict]], names: Iterable[str]) -> tuple[Optional[str], Optional[list[dict]]]:
    """Return (actual_matched_market_name, rows). Not the configured name."""
    lowered = {key.upper(): key for key in history if key != "__meta__"}
    for name in names:
        key = lowered.get(str(name).strip().upper())
        if key:
            rows = history[key]
            if isinstance(rows, list) and rows:
                return key, rows
    return None, None


def net_noncommercial(row: dict) -> float:
    return float(row.get("noncomm_long", 0.0)) - float(row.get("noncomm_short", 0.0))


def _publication_date(report_date: Optional[str]) -> Optional[str]:
    """Infer CFTC Friday publication from Tuesday report-as-of date.

    The legacy CSV does not include an explicit release timestamp. CFTC
    publishes legacy COT on Friday after a Tuesday report date; exact time
    and holiday shifts are not modeled. Reported as inference, not an
    official timestamp.
    """
    if not report_date:
        return None
    try:
        return (date.fromisoformat(str(report_date)[:10]) + timedelta(days=3)).isoformat()
    except ValueError:
        return None


def summarize(rows: list[dict], weeks: int = 4, market_name: str = "") -> Optional[dict]:
    """Positioning summary. ``weeks`` is in weekly reports, not calendar days."""
    if not rows:
        return None
    latest = rows[-1]
    oi = float(latest.get("open_interest") or 0.0)
    if oi <= 0:
        return None
    index = max(0, len(rows) - 1 - weeks)
    prior = rows[index]

    net = net_noncommercial(latest)
    prior_net = net_noncommercial(prior)
    net_pct_oi = net / oi * 100.0
    history_pct = [
        net_noncommercial(r) / float(r.get("open_interest") or 1.0) * 100.0
        for r in rows
        if (r.get("open_interest") or 0) > 0
    ]
    percentile = percentile_rank(history_pct, net_pct_oi) if history_pct else None

    prior_oi = float(prior.get("open_interest") or 0.0)
    report_date = latest.get("date")
    publication_date = _publication_date(report_date)
    return {
        "report_date": report_date,
        "publication_date": publication_date,
        "publication_date_source": "inferred_cftc_standard_friday_release" if publication_date else None,
        "publication_date_known": False,
        "retrieval_timestamp": None,
        "actual_market_name": market_name or None,
        "matched_market_name": market_name or None,
        "prior_report_date": prior.get("date"),
        "weeks_available": len(rows),
        "open_interest": oi,
        "open_interest_change_pct": ((oi / prior_oi - 1.0) * 100.0) if prior_oi > 0 else None,
        "noncommercial_net": net,
        "noncommercial_net_pct_oi": net_pct_oi,
        "noncommercial_net_change": net - prior_net,
        "noncommercial_net_change_pct_oi": ((net - prior_net) / oi * 100.0) if oi else None,
        "noncommercial_net_percentile": percentile,
        "commercial_net_pct_oi": (
            (float(latest.get("comm_long", 0.0)) - float(latest.get("comm_short", 0.0)))
            / oi * 100.0
        ),
    }
