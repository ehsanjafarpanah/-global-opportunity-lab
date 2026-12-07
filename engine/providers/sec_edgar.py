"""SEC EDGAR free adapter.

SEC requires a descriptive User-Agent. Filings are primary evidence. Company
facts are large, so they are cached for seven days and requested only when a
CIK is configured.
"""

from __future__ import annotations

from typing import Iterable, Optional

from ..config import CACHE_TTL, SEC_USER_AGENT
from .http import CachedClient, ProviderError

BASE = "https://data.sec.gov"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data"

MATERIAL_FORMS = {"8-K", "8-K/A", "10-Q", "10-K", "10-K/A", "S-1", "S-1/A", "424B1", "424B2", "424B3", "424B4", "424B5"}


def cik_int(cik: str) -> str:
    return str(int(str(cik).lstrip("0") or "0"))


def submissions_url(cik: str) -> str:
    return f"{BASE}/submissions/CIK{str(cik).zfill(10)}.json"


def companyfacts_url(cik: str) -> str:
    return f"{BASE}/api/xbrl/companyfacts/CIK{str(cik).zfill(10)}.json"


def filing_url(cik: str, accession: str, primary_document: str) -> str:
    accession_clean = str(accession).replace("-", "")
    return f"{ARCHIVES}/{cik_int(cik)}/{accession_clean}/{primary_document}"


def fetch_submissions(client: CachedClient, cik: str, asset_id: Optional[str] = None, related_asset_ids: Optional[list[str]] = None) -> dict:
    result = client.get(
        "sec",
        submissions_url(cik),
        ttl=CACHE_TTL["sec"],
        headers={"User-Agent": SEC_USER_AGENT, "Accept": "application/json"},
        asset_id=asset_id,
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    if not isinstance(payload, dict):
        raise ProviderError("SEC submissions response is not an object")
    payload["_source_url"] = result.url
    payload["_actual_url"] = result.actual_url
    payload["_retrieved_at_utc"] = result.retrieved_at_utc
    payload["_stale"] = result.stale
    payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
    payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
    return payload


def fetch_companyfacts(client: CachedClient, cik: str, asset_id: Optional[str] = None, related_asset_ids: Optional[list[str]] = None) -> dict:
    result = client.get(
        "sec_fundamentals",
        companyfacts_url(cik),
        ttl=CACHE_TTL["sec_fundamentals"],
        headers={"User-Agent": SEC_USER_AGENT, "Accept": "application/json"},
        timeout=60,
        asset_id=asset_id,
        related_asset_ids=related_asset_ids,
        provider_level=True,
        asset_level=False,
    )
    payload = result.json()
    if not isinstance(payload, dict):
        raise ProviderError("SEC companyfacts response is not an object")
    payload["_source_url"] = result.url
    payload["_actual_url"] = result.actual_url
    payload["_retrieved_at_utc"] = result.retrieved_at_utc
    payload["_stale"] = result.stale
    payload["_cache_status"] = "stale" if result.stale else ("cache" if result.from_cache else "network")
    payload["_actual_retrieved_at_utc"] = result.retrieved_at_utc
    return payload


def recent_filings(submissions: dict, limit: int = 40) -> list[dict]:
    recent = ((submissions.get("filings") or {}).get("recent") or {})
    forms = recent.get("form") or []
    dates = recent.get("filingDate") or []
    accessions = recent.get("accessionNumber") or []
    documents = recent.get("primaryDocument") or []
    descriptions = recent.get("primaryDocDescription") or []
    out = []
    for i in range(min(limit, len(forms), len(dates), len(accessions), len(documents))):
        out.append({
            "form": forms[i],
            "filing_date": dates[i],
            "accession": accessions[i],
            "primary_document": documents[i],
            "description": descriptions[i] if i < len(descriptions) else "",
        })
    return out


def material_filings(submissions: dict, days: int, limit: int = 40) -> list[dict]:
    from datetime import date, timedelta
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    return [
        f for f in recent_filings(submissions, limit)
        if f["filing_date"] >= cutoff and f["form"] in MATERIAL_FORMS
    ]


def _annual_values(facts: dict, tags: Iterable[str], unit: str = "USD") -> list[tuple[str, float]]:
    """Annual values across US-GAAP and IFRS namespaces.

    SEC companyfacts uses `us-gaap` for US filers and `ifrs-full` for
    foreign private issuers filing IFRS (e.g. TSM). We search namespaces in
    order and use verified taxonomy tags only; no fabricated mapping.
    """
    facts_map = facts.get("facts") or {}
    namespaces = []
    for ns in ("us-gaap", "ifrs-full", "srt"):
        node = facts_map.get(ns)
        if isinstance(node, dict) and node:
            namespaces.append(node)
    dei = facts_map.get("dei")
    if not namespaces and isinstance(dei, dict) and dei:
        namespaces.append(dei)
    for source in namespaces:
        for tag in tags:
            node = source.get(tag)
            if not node:
                continue
            values = (node.get("units") or {}).get(unit) or []
            annual = {}
            for item in values:
                if item.get("form") not in ("10-K", "10-K/A", "20-F", "40-F"):
                    continue
                if item.get("fp") not in ("FY", None):
                    continue
                end = item.get("end")
                val = item.get("val")
                if end and val is not None:
                    annual[end] = float(val)
            if annual:
                return sorted(annual.items())
    return []


def annual_metric(facts: dict, tags: Iterable[str], unit: str = "USD", years: int = 2) -> list[tuple[str, float]]:
    values = _annual_values(facts, tags, unit)
    return values[-years:] if values else []


def shares_outstanding(facts: dict) -> list[tuple[str, float]]:
    node = ((facts.get("facts") or {}).get("dei") or {}).get("EntityCommonStockSharesOutstanding")
    if not node:
        return []
    values = node.get("units") or {}
    rows = []
    for unit_values in values.values():
        for item in unit_values:
            if item.get("end") and item.get("val") is not None:
                rows.append((item["end"], float(item["val"])))
    dedup = {}
    for end, value in rows:
        dedup[end] = value
    return sorted(dedup.items())


def latest_two(series: list[tuple[str, float]]) -> tuple[Optional[float], Optional[float]]:
    if not series:
        return None, None
    latest = series[-1][1]
    previous = series[-2][1] if len(series) > 1 else None
    return latest, previous
