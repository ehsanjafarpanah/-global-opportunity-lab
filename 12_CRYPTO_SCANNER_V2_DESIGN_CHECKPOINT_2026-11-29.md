# Crypto Scanner V2 — Design and Progress Checkpoint

Date: 2026-11-29

## Project context
Global Opportunity Lab is a free-first, evidence-driven, multi-market research system. Crypto is one market module and must remain separate from the standalone `crypto-opportunity-lab` repository. Research horizon: 3–30 days; medium risk framework; entries require confirmation. A scanner result is a research lead, never a buy signal.

## Confirmed local environment
- Windows 10 PowerShell.
- Repository working directory: `C:\\Users\\simin\\-global-opportunity-lab`.
- Python runtime: 3.14.7; invoke with `py`.
- Local V1 scanner exists at `tools/crypto_scanner.py`; it has not been committed to GitHub as of this checkpoint.
- A local backup command was suggested, but the user has not yet confirmed it ran:
  `Copy-Item .\\tools\\crypto_scanner.py .\\tools\\crypto_scanner_v1_backup.py`

## V1 implementation and successful run
Source: CoinPaprika public ticker endpoint:
`https://api.coinpaprika.com/v1/tickers?quotes=USD`

Command:
```powershell
py tools/crypto_scanner.py
```

Successful result (2026-11-29):
- Received: 2,000 assets
- Eligible: 116
- Invalid records: 0
- Minimum provider-reported 24h volume: USD 10,000,000
- Maximum source-data age: 60 minutes
- Stablecoins excluded by a manually maintained symbol list: 20
- Below-volume exclusions: 1,864
- Stale observations: 0

Generated local files:
- `data/raw/crypto_raw_20261129_192943.json`
- `data/scans/crypto_scan_20261129_192943.csv`
- `data/scans/crypto_report_20261129_192943.md`

The CSV schema already includes the unique CoinPaprika `id`, name, symbol, rank, price, 24h volume, market cap, 1h/24h/7d/30d changes, source timestamp, retrieval timestamp, data age, provider and `RESEARCH_ONLY` status. Do not redesign this schema unnecessarily.

Do not commit large raw snapshots by default; inspect ignore/data policy first. The scanner source and small, curated reports may be committed separately.

## CoinPaprika taxonomy investigation — verified
The following public endpoints were successfully queried:
- Tickers: `/v1/tickers?quotes=USD`
- All coins: `/v1/coins`
- Tags: `/v1/tags`
- Tags with member IDs: `/v1/tags?additional_fields=coins`
- Coin detail: `/v1/coins/{coin_id}`

The tags response returned:
- `stablecoin`: 178 members at the time of query.
- `wrapped-token`: 21 members at the time of query.

The member lists contain canonical CoinPaprika coin IDs, not just symbols. The V2 classifier should therefore use ID membership rather than a hard-coded symbol list.

### Classification decisions
1. Stablecoin members: exclude from the primary directional opportunity-candidate list, but retain in raw input and report exclusion counts.
2. Wrapped-token members: do NOT automatically exclude. Retain them with a `wrapped_token` flag because wrapped assets can still provide useful market-flow information.
3. Do not infer that every multi-contract token is wrapped. Contract/platform metadata is not equivalent to the functional `wrapped-token` tag.
4. Preserve unclassified assets; never silently drop them because taxonomy lookup failed.
5. Record tag retrieval timestamp and provider. If taxonomy fetch fails, mark classification as unavailable/incomplete and do not pretend that the manual symbol list is authoritative.

### EVAA detail validation
CoinPaprika ID: `evaa-evaa-protocol`
- Name: EVAA Protocol; symbol EVAA; rank 347; active; type token.
- Main platform: TON; contract records include TON and BNB.
- Tags returned: `ton-token` and `bnb-token`.
- This confirms that tags can describe network/ecosystem membership. It is not tagged as stablecoin or wrapped-token in the returned detail.
- Last data timestamp in the returned detail: `2026-11-29T19:43:00Z`.

## V1 anomaly screen — observations, not recommendations
A local filter for absolute 24h change >=15% returned:
- EVAA: +135.16% 24h, +154.57% 7d, provider-reported volume about USD 232.1M.
- ROBO / Fabric Protocol: +40.09% 24h, +30.76% 7d.
- O / o1.exchange: -25.74% 24h, +10.49% 7d.
- SPACE / Spacecoin: +23.54% 24h, +77.46% 7d.
- GRVT: -31.73% 24h, -32.04% 7d.
- ICNT: +32.00% 24h, -6.18% 7d.
- FIGHT: +254.00% 24h, +245.73% 7d.

These are historical readings from the 2026-11-29 snapshot, not current quotes. They are anomaly leads only. They require fresh re-checks and independent evidence before any investment decision.

## V2 scope and output requirements
- Fetch the CoinPaprika tags-with-coins taxonomy once per scan (subject to provider limits/terms); build sets of canonical IDs for stablecoins and wrapped tokens.
- Match ticker rows by canonical `id`, not symbol.
- Retain Wrapped assets with an explicit flag; exclude Stablecoin-tagged IDs from the directional candidate shortlist.
- Keep the >=15% absolute 24h move threshold as an anomaly flag, not an automatic deletion rule.
- Separate positive momentum, possible rebound (e.g. positive 24h but negative 7d), and sell-pressure/anomaly categories. These labels are descriptive screening buckets, not technical trade signals.
- Preserve raw ticker snapshots and retrieval/source timestamps.
- Keep the current CSV fields compatible; add explicit classification/flag fields only where needed.
- Limit the report to at most 15 research candidates; do not force candidates if evidence is weak.
- Clearly disclose that CoinPaprika 24h volume is provider-reported aggregate volume, not venue-specific executable liquidity; no order-book spread is currently available from the ticker endpoint.
- No buy/sell signals until OHLCV/structure, liquidity, catalyst, independent evidence and risk/invalidation checks are integrated.

## Next execution sequence
1. User creates a local V1 backup (command above) and confirms success.
2. Inspect the complete current `tools/crypto_scanner.py` before editing; preserve working V1.
3. Build V2 in a separate file first (prefer `tools/crypto_scanner_v2.py`) and test it without overwriting V1.
4. Validate taxonomy behavior against known IDs: BTC must not be classified as stablecoin/wrapped; EVAA must not be misclassified as either based on its network tags; known stablecoin and wrapped IDs from the returned tag members must classify correctly.
5. Run V2, inspect CSV/report, then update `tools/README.md` and the crypto market module docs.
6. Do not claim a local file has been changed or a backup has been made until the user confirms the corresponding command/action succeeded.

## Access constraints
Binance and Kraken public endpoints tested in this user's environment returned access errors. Do not build the workflow around those endpoints or suggest bypassing restrictions. Continue with verified public/free sources and validate terms, rate limits, licensing and coverage before adding connectors.
