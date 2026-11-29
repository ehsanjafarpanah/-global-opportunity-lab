import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
SCAN_DIR = ROOT / "data" / "scans"

BASE_URL = "https://api.coinpaprika.com/v1"
TICKER_URL = f"{BASE_URL}/tickers?quotes=USD"
TAGS_URL = f"{BASE_URL}/tags?additional_fields=coins"

STABLE_TAG_ID = "stablecoin"
WRAPPED_TAG_ID = "wrapped-token"

# Manually verified CoinPaprika ticker IDs that were missing from
# the stablecoin tag membership but appeared in the ticker endpoint.
# Keep this list ID-based; do not exclude assets by symbol alone.
STABLECOIN_ID_ALIASES = {
    "usdc-usd-coin",
    "euroc-euro-coin",
    "usdp-paxos-standard-token",
    "usdt-tether-usd-wormhole",
    "usdc-usd-coin-wormhole",
}

# These symbols are used only to flag records for manual taxonomy review.
# They are NOT automatically excluded. This avoids false positives such as
# FXS/Frax (prev. FXS), whose identity must be verified by canonical ID.
STABLECOIN_REVIEW_SYMBOLS = {
    "USDC", "USDT", "USDS", "DAI", "USDE", "USDD", "TUSD",
    "FDUSD", "PYUSD", "USDP", "GUSD", "EURC", "EURT", "UST",
    "USTC", "FRAX",
}


def utc_now():
    return datetime.now(timezone.utc)


def parse_timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (ValueError, TypeError):
        return None


def fetch_json(url):
    request = Request(
        url,
        headers={"User-Agent": "GlobalOpportunityLab/2.1"}
    )
    with urlopen(request, timeout=40) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP status {response.status}: {url}")
        return json.loads(response.read().decode("utf-8"))


def number_or_none(value):
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def get_tag_coin_ids(tags):
    if not isinstance(tags, list):
        raise RuntimeError("Invalid CoinPaprika tags response.")

    found = {}

    for tag in tags:
        if not isinstance(tag, dict):
            continue

        tag_id = str(tag.get("id", "")).lower()
        tag_name = str(tag.get("name", "")).strip().lower()

        if tag_id == STABLE_TAG_ID or tag_name == "stablecoin":
            key = STABLE_TAG_ID
        elif tag_id == WRAPPED_TAG_ID or tag_name in (
            "wrapped token", "wrapped-token"
        ):
            key = WRAPPED_TAG_ID
        else:
            continue

        coins = tag.get("coins")
        if not isinstance(coins, list):
            raise RuntimeError(
                f"Tag {key} has no usable coins list; taxonomy incomplete."
            )

        ids = set()
        for coin in coins:
            if isinstance(coin, str):
                coin_id = coin
            elif isinstance(coin, dict):
                coin_id = coin.get("id")
            else:
                coin_id = None

            if coin_id:
                ids.add(str(coin_id))

        found[key] = ids

    missing = {STABLE_TAG_ID, WRAPPED_TAG_ID} - set(found)
    if missing:
        raise RuntimeError(
            "Required taxonomy tags missing: " + ", ".join(sorted(missing))
        )

    if not found[STABLE_TAG_ID] or not found[WRAPPED_TAG_ID]:
        raise RuntimeError("Taxonomy returned an unexpectedly empty tag.")

    return found[STABLE_TAG_ID], found[WRAPPED_TAG_ID]


def classify_momentum(change_24h, change_7d):
    if change_24h is None or change_7d is None:
        return "INSUFFICIENT_CHANGE_DATA"
    if change_24h > 0 and change_7d > 0:
        return "POSITIVE_MOMENTUM"
    if change_24h > 0 and change_7d < 0:
        return "POSSIBLE_REBOUND"
    if change_24h < 0 and change_7d < 0:
        return "SELL_PRESSURE"
    return "MIXED_OR_FLAT"


def validate_args(args):
    if args.min_volume < 0:
        raise ValueError("--min-volume cannot be negative.")
    if args.max_age_minutes <= 0:
        raise ValueError("--max-age-minutes must be greater than zero.")
    if args.anomaly_threshold <= 0:
        raise ValueError("--anomaly-threshold must be greater than zero.")


def main():
    parser = argparse.ArgumentParser(
        description="Global Opportunity Lab - Crypto Scanner V2.1"
    )
    parser.add_argument("--min-volume", type=float, default=10_000_000)
    parser.add_argument("--max-age-minutes", type=int, default=60)
    parser.add_argument("--anomaly-threshold", type=float, default=15.0)
    args = parser.parse_args()

    try:
        validate_args(args)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    SCAN_DIR.mkdir(parents=True, exist_ok=True)

    stamp = utc_now().strftime("%Y%m%d_%H%M%S")
    raw_path = RAW_DIR / f"crypto_v2_1_raw_{stamp}.json"
    csv_path = SCAN_DIR / f"crypto_v2_1_scan_{stamp}.csv"
    report_path = SCAN_DIR / f"crypto_v2_1_report_{stamp}.md"

    print("Fetching CoinPaprika taxonomy...")
    try:
        tags = fetch_json(TAGS_URL)
        stable_tag_ids, wrapped_ids = get_tag_coin_ids(tags)
    except Exception as exc:
        print(
            f"ERROR: Taxonomy unavailable or incomplete: {exc}",
            file=sys.stderr
        )
        print("Scan stopped. No incomplete taxonomy will be treated as valid.")
        return 1

    stable_alias_ids = set(STABLECOIN_ID_ALIASES)
    stable_exclusion_ids = set(stable_tag_ids) | stable_alias_ids

    print("Fetching CoinPaprika market data...")
    try:
        data = fetch_json(TICKER_URL)
    except Exception as exc:
        print(f"ERROR: Market data retrieval failed: {exc}", file=sys.stderr)
        return 1

    retrieved_at = utc_now()

    if not isinstance(data, list) or not data:
        print("ERROR: Empty or invalid ticker dataset.")
        return 1

    raw_payload = {
        "version": "2.1",
        "provider": "CoinPaprika",
        "ticker_source_url": TICKER_URL,
        "taxonomy_source_url": TAGS_URL,
        "retrieved_at_utc": retrieved_at.isoformat(),
        "ticker_record_count": len(data),
        "stablecoin_tagged_ids": sorted(stable_tag_ids),
        "stablecoin_alias_ids": sorted(stable_alias_ids),
        "stablecoin_exclusion_ids": sorted(stable_exclusion_ids),
        "wrapped_tagged_ids": sorted(wrapped_ids),
        "ticker_data": data,
    }

    raw_path.write_text(
        json.dumps(raw_payload, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    rows = []
    stable_excluded = 0
    volume_excluded = 0
    stale_excluded = 0
    invalid = 0
    wrapped_retained = 0
    anomaly_count = 0
    review_symbol_count = 0
    stable_alias_matches = 0

    for item in data:
        try:
            if not isinstance(item, dict):
                invalid += 1
                continue

            coin_id = str(item.get("id", "")).strip()
            symbol = str(item.get("symbol", "")).upper().strip()

            if not coin_id:
                invalid += 1
                continue

            if coin_id in stable_exclusion_ids:
                stable_excluded += 1
                if coin_id in stable_alias_ids:
                    stable_alias_matches += 1
                continue

            quote = (item.get("quotes") or {}).get("USD") or {}
            price = number_or_none(quote.get("price"))
            volume = number_or_none(quote.get("volume_24h"))
            market_cap = number_or_none(quote.get("market_cap"))

            change_1h = number_or_none(quote.get("percent_change_1h"))
            change_24h = number_or_none(quote.get("percent_change_24h"))
            change_7d = number_or_none(quote.get("percent_change_7d"))
            change_30d = number_or_none(quote.get("percent_change_30d"))

            updated = parse_timestamp(item.get("last_updated"))

            if price is None or volume is None or updated is None:
                invalid += 1
                continue
            if price <= 0 or volume < 0:
                invalid += 1
                continue

            age = (
                retrieved_at - updated.astimezone(timezone.utc)
            ).total_seconds() / 60

            if age < -5:
                invalid += 1
                continue
            if age > args.max_age_minutes:
                stale_excluded += 1
                continue
            if volume < args.min_volume:
                volume_excluded += 1
                continue

            is_wrapped = coin_id in wrapped_ids
            if is_wrapped:
                wrapped_retained += 1

            review_symbol = (
                symbol in STABLECOIN_REVIEW_SYMBOLS
                and coin_id not in stable_exclusion_ids
            )
            if review_symbol:
                review_symbol_count += 1

            anomaly = (
                change_24h is not None
                and abs(change_24h) >= args.anomaly_threshold
            )
            if anomaly:
                anomaly_count += 1

            momentum = classify_momentum(change_24h, change_7d)

            flags = []
            if is_wrapped:
                flags.append("WRAPPED_TOKEN")
            if anomaly:
                flags.append("ANOMALY_24H")
            if review_symbol:
                flags.append("STABLECOIN_SYMBOL_REVIEW")
            if momentum == "POSITIVE_MOMENTUM":
                flags.append("POSITIVE_MOMENTUM")
            elif momentum == "POSSIBLE_REBOUND":
                flags.append("POSSIBLE_REBOUND")
            elif momentum == "SELL_PRESSURE":
                flags.append("SELL_PRESSURE")

            rows.append({
                "id": coin_id,
                "name": item.get("name", ""),
                "symbol": symbol,
                "rank": item.get("rank"),
                "price_usd": price,
                "volume_24h_usd": volume,
                "market_cap_usd": market_cap,
                "change_1h_pct": change_1h,
                "change_24h_pct": change_24h,
                "change_7d_pct": change_7d,
                "change_30d_pct": change_30d,
                "source_timestamp": item.get("last_updated"),
                "retrieved_at_utc": retrieved_at.isoformat(),
                "data_age_minutes": round(age, 2),
                "provider": "CoinPaprika",
                "wrapped_token": is_wrapped,
                "anomaly_24h": anomaly,
                "stablecoin_symbol_review": review_symbol,
                "momentum_bucket": momentum,
                "screening_flags": "|".join(flags),
                "signal_status": "RESEARCH_ONLY",
            })

        except (TypeError, ValueError, AttributeError):
            invalid += 1

    rows.sort(key=lambda row: row["volume_24h_usd"], reverse=True)

    fields = [
        "id", "name", "symbol", "rank",
        "price_usd", "volume_24h_usd", "market_cap_usd",
        "change_1h_pct", "change_24h_pct",
        "change_7d_pct", "change_30d_pct",
        "source_timestamp", "retrieved_at_utc",
        "data_age_minutes", "provider",
        "wrapped_token", "anomaly_24h",
        "stablecoin_symbol_review", "momentum_bucket",
        "screening_flags", "signal_status",
    ]

    with csv_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    anomalies = [row for row in rows if row["anomaly_24h"]]
    anomalies.sort(
        key=lambda row: abs(row["change_24h_pct"]),
        reverse=True
    )

    symbol_reviews = [
        row for row in rows if row["stablecoin_symbol_review"]
    ]

    report = f"""# Crypto Scanner V2.1 Report

- Retrieved at UTC: {retrieved_at.isoformat()}
- Provider: CoinPaprika
- Total ticker records: {len(data)}
- Eligible assets: {len(rows)}
- Stablecoins excluded: {stable_excluded}
- Stablecoin tag IDs: {len(stable_tag_ids)}
- Additional verified stablecoin ID aliases: {len(stable_alias_ids)}
- Alias IDs matched in this ticker snapshot: {stable_alias_matches}
- Wrapped tokens retained: {wrapped_retained}
- 24h anomalies: {anomaly_count}
- Symbol-based taxonomy review flags: {review_symbol_count}
- Minimum reported 24h volume: ${args.min_volume:,.0f}
- Maximum data age: {args.max_age_minutes} minutes
- Anomaly threshold: +/-{args.anomaly_threshold:g}%

## Exclusions and data quality

- Stablecoins excluded by canonical ID or verified alias: {stable_excluded}
- Below volume threshold: {volume_excluded}
- Stale observations excluded: {stale_excluded}
- Invalid records: {invalid}

## Highest-volume research candidates

| Symbol | Name | Price USD | Volume 24h USD | 24h % | 7d % | Momentum | Wrapped | Anomaly | Review |
|---|---|---:|---:|---:|---:|---|---|---|---|
"""

    for row in rows[:15]:
        report += (
            f"| {row['symbol']} | {row['name']} "
            f"| {row['price_usd']:.8g} "
            f"| {row['volume_24h_usd']:,.0f} "
            f"| {row['change_24h_pct']} "
            f"| {row['change_7d_pct']} "
            f"| {row['momentum_bucket']} "
            f"| {row['wrapped_token']} "
            f"| {row['anomaly_24h']} "
            f"| {row['stablecoin_symbol_review']} |\n"
        )

    report += """
## 24h Anomalies

These are unusual price movements, not buy signals.

| Symbol | Name | 24h Change % | 7d Change % | Volume 24h USD |
|---|---|---:|---:|---:|
"""

    for row in anomalies[:20]:
        report += (
            f"| {row['symbol']} | {row['name']} "
            f"| {row['change_24h_pct']} "
            f"| {row['change_7d_pct']} "
            f"| {row['volume_24h_usd']:,.0f} |\n"
        )

    report += """
## Stablecoin-symbol review queue

These assets were NOT automatically excluded. Their symbols resemble
stablecoin symbols, but their canonical IDs were not in the exclusion set.
Review the identity and CoinPaprika taxonomy before changing the ID rules.

| ID | Symbol | Name |
|---|---|---|
"""

    for row in symbol_reviews:
        report += (
            f"| {row['id']} | {row['symbol']} | {row['name']} |\n"
        )

    report += """
## Methodology and limitations

- Stablecoin exclusions use CoinPaprika's stablecoin tag plus a small,
  explicitly documented list of manually verified canonical ticker IDs.
- Symbols are never sufficient by themselves to exclude an asset.
- Wrapped tokens are retained and flagged using the wrapped-token tag.
- Anomaly means absolute 24h price change meets or exceeds the configured threshold.
- Momentum buckets are descriptive classifications, not trading recommendations.
- Volume is provider-reported aggregate volume, not independently verified
  executable liquidity.
- This scan does not establish order-book depth, spread, catalyst quality,
  token value capture, or technical invalidation.
- Every asset remains RESEARCH_ONLY.

A candidate requires further checks for market structure, independent liquidity,
catalysts, tokenomics, evidence quality, and risk/reward before any decision.
"""

    report_path.write_text(report, encoding="utf-8")

    # Basic invariants to catch the previously observed USDC leakage.
    leaked_known_ids = sorted(
        stable_exclusion_ids.intersection(row["id"] for row in rows)
    )
    if leaked_known_ids:
        print(
            "ERROR: Stablecoin exclusion invariant failed: "
            + ", ".join(leaked_known_ids),
            file=sys.stderr
        )
        return 1

    print("\nV2.1 SCAN COMPLETED")
    print(f"Received assets: {len(data)}")
    print(f"Eligible assets: {len(rows)}")
    print(f"Stablecoins excluded: {stable_excluded}")
    print(f"Stablecoin alias IDs matched: {stable_alias_matches}")
    print(f"Wrapped tokens retained: {wrapped_retained}")
    print(f"24h anomalies: {anomaly_count}")
    print(f"Symbol review flags: {review_symbol_count}")
    print(f"Invalid records: {invalid}")
    print(f"Raw data: {raw_path}")
    print(f"CSV output: {csv_path}")
    print(f"Report: {report_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
