# Crypto Scanner V2.1 — Execution Checkpoint

Date: 2026-11-29

## Scope and preservation
- Repository: `ehsanjafarpanah/-global-opportunity-lab`.
- This is a research-only crypto market module within Global Opportunity Lab.
- The separate `crypto-opportunity-lab` repository remains untouched and separate.
- V1 source `tools/crypto_scanner.py` and its local backup `tools/crypto_scanner_v1_backup.py` are preserved; V2.1 runs from `tools/crypto_scanner_v2.py`.
- No raw market snapshots are committed by default.

## V2.1 implementation
Source file currently confirmed on the user's local machine:
`tools/crypto_scanner_v2.py` (complete V2.1 implementation).

Data provider:
- CoinPaprika ticker endpoint: `/v1/tickers?quotes=USD`
- CoinPaprika taxonomy endpoint: `/v1/tags?additional_fields=coins`

Key behavior:
- Fetches taxonomy before market data; stops if taxonomy is unavailable or incomplete.
- Matches stablecoin and wrapped-token classifications by canonical CoinPaprika ID.
- Excludes stablecoins from the directional research shortlist.
- Retains wrapped tokens with an explicit flag.
- Uses a short, documented set of verified stablecoin ID aliases for ticker/tag ID mismatches.
- Symbol resemblance is a manual-review flag only; symbols alone never trigger automatic exclusion.
- Flags absolute 24h price moves at or above 15% as anomalies.
- Assigns descriptive momentum buckets from 24h and 7d change; these are not trade signals.
- Saves timestamped raw JSON, CSV and Markdown report locally.
- Every output row is marked `RESEARCH_ONLY`.
- Reports CoinPaprika volume as provider-reported aggregate volume, not verified executable liquidity.

## Verified stablecoin ID alias audit
The explicit alias set contains five IDs:
- `euroc-euro-coin`
- `usdc-usd-coin`
- `usdc-usd-coin-wormhole`
- `usdp-paxos-standard-token`
- `usdt-tether-usd-wormhole`

Audit against the exact ticker snapshot from the V2.1 run:
- FOUND: 4 IDs — EURC, USDC, wrapped USDC, USDP.
- MISSING: `usdt-tether-usd-wormhole`.

Interpretation: the missing alias was not present in that 2,000-record ticker snapshot. This is not a scan failure and is not evidence that the alias should be removed. Keep it in the documented alias set so it can match if the ID appears in a later snapshot.

## V2.1 run — 2026-11-29
Command:
```powershell
py tools/crypto_scanner_v2.py
```

Observed output:
- Received assets: 2,000
- Eligible assets: 107
- Stablecoins excluded: 62
- Stablecoin alias IDs matched: 4
- Wrapped tokens retained: 4
- 24h anomalies: 7
- Symbol review flags: 0
- Invalid records: 0
- Minimum provider-reported 24h volume: USD 10,000,000
- Maximum source-data age: 60 minutes
- Anomaly threshold: absolute 24h move >= 15%

Local outputs:
- `data/raw/crypto_v2_1_raw_20261129_201042.json`
- `data/scans/crypto_v2_1_scan_20261129_201042.csv`
- `data/scans/crypto_v2_1_report_20261129_201042.md`

Top-15 list included BTC, ETH, SOL, XRP, ZEC, BNB, CBBTC (wrapped), WETH (wrapped), DOGE, EVAA, TRX, HYPE, NEAR, PEPE and LINK. This is a volume-ranked research list, not a recommendation.

Observed 24h anomaly examples included FIGHT, EVAA, ROBO, ICNT, GRVT, O and IDOL. Large moves are anomaly leads only and require fresh verification.

## Important limitations
- CoinPaprika's 24h volume is aggregate provider-reported volume; this feed does not establish venue-level executable liquidity, order-book depth or spread.
- The scanner does not yet validate catalysts, tokenomics/value capture, independent social/developer evidence, technical market structure, entry, stop or risk/reward.
- No buy/sell signals are generated.
- Do not infer that every multi-platform token is wrapped.
- Do not classify assets by symbol alone.

## Repository publication status
This checkpoint is published. The V2.1 script and raw/CSV scan outputs remain local at this checkpoint; the source file still needs to be added to the repository in a separate commit. V1 must not be overwritten or replaced.

## Next steps
1. Add the verified local V2.1 source as `tools/crypto_scanner_v2.py` to this repository; do not add raw snapshots.
2. Run a fresh V2.1 scan and compare counts, alias matches and candidates against this baseline.
3. Review the 7 anomaly assets individually using fresh price/volume, market structure, catalysts and independent evidence.
4. Add venue-level liquidity and OHLCV/technical validation only after identifying accessible, terms-compliant public sources.
5. Keep all outputs research-only until the full evidence and risk gates are implemented.
