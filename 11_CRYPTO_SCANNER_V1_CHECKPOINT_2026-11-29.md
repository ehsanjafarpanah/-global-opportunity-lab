# Crypto Scanner V1 — Progress Checkpoint
Date: 2026-11-29

## Project context
Global Opportunity Lab is a free-first, multi-market opportunity research system. Crypto is one module; do not merge it with the separate crypto-opportunity-lab repository. The intended research horizon is 3–30 days, with medium risk tolerance and confirmation-based entries. Discovery screens are not trading signals.

## Local implementation status
- Windows 10 PowerShell environment.
- Repository working directory: `C:\Users\simin\-global-opportunity-lab`.
- Python command: `py`; installed runtime reported Python 3.14.7.
- Local file created: `tools/crypto_scanner.py` (6814 bytes at save time). It has not yet been committed to GitHub.
- Scanner uses Python standard library and CoinPaprika public endpoint:
  `https://api.coinpaprika.com/v1/tickers?quotes=USD`
- Binance and Kraken public endpoints were inaccessible from the user's region; do not build around them or advise circumvention.

## Successful first run
Command:
```powershell
py tools/crypto_scanner.py
```
Result:
- Received assets: 2,000
- Eligible after filters: 116
- Invalid records: 0
- Minimum provider-reported 24h volume: USD 10,000,000
- Maximum source-data age: 60 minutes
- Stablecoins excluded according to current symbol list: 20
- Below-volume assets excluded: 1,864
- Stale observations excluded: 0

Generated local files:
- `data/raw/crypto_raw_20261129_192943.json` (2,395,789 bytes)
- `data/scans/crypto_scan_20261129_192943.csv` (28,467 bytes)
- `data/scans/crypto_report_20261129_192943.md` (1,835 bytes)

Do not commit the 2.4 MB raw snapshot by default; inspect .gitignore and repository data policy first. The CSV/report are historical outputs for this run.

## Initial anomaly scan
Seven of the 116 eligible rows had absolute 24h change >= 15%:
| Symbol | Name | 24h change | 7d change | Reported 24h volume USD |
|---|---|---:|---:|---:|
| EVAA | EVAA Protocol | +135.16% | +154.57% | 232,124,707 |
| ROBO | Fabric Protocol | +40.09% | +30.76% | 33,028,713 |
| O | o1.exchange | -25.74% | +10.49% | 17,833,206 |
| SPACE | Spacecoin | +23.54% | +77.46% | 15,164,011 |
| GRVT | GRVT Token | -31.73% | -32.04% | 12,771,203 |
| ICNT | Impossible Cloud Network | +32.00% | -6.18% | 12,008,280 |
| FIGHT | FIGHT | +254.00% | +245.73% | 11,926,288 |

These are anomaly/research flags only, not buy recommendations. EVAA and FIGHT require especially careful validation for venue concentration, thin liquidity, supply changes, token unlocks, and price-quality issues.

## Verified CoinPaprika API facts (reviewed 2026-11-29)
- Free/keyless API is documented for personal use; current public pricing/FAQ states 20,000 calls/month per IP and 10 requests/second. One HTTP request counts as one call. Do not assume commercial use is covered by the free plan; confirm terms before any commercial deployment.
- Free `/v1/tickers` returns at most 2,000 assets; free-plan data refresh averages about every 5 minutes. The observed 2,000 rows are therefore a plan cap, not full-market coverage.
- Ticker `price` is a volume-weighted average across markets CoinPaprika tracks, not a quote from one exchange. Provider aggregate volume is not order-book depth or independently verified executable liquidity.
- Free `/v1/coins` provides a broad catalogue with ID, name, symbol, rank, type and active status. `/v1/coins/{coin_id}` provides descriptive profile fields including tags and links.
- CoinPaprika documents free access to latest/today OHLCV endpoints and coin markets endpoints; historical depth and plan limits vary by endpoint. Validate exact date range/interval before building technical indicators.
- Candidate metadata can be cached locally and refreshed periodically rather than calling every profile endpoint on every scan.

## Known scanner limitations and fixes required
1. Stablecoin exclusion is incomplete: USD1 and U (United Stables) appeared in eligible output; RLUSD was also identified as a stablecoin-like asset in the initial review. The report says 20 stablecoins excluded, but this does not mean all stablecoins were caught.
2. Wrapped/bridged representations can duplicate underlying exposure: WETH, WBTC, CBBTC, WBNB appeared in top volume rows.
3. Symbol-only filtering is unsafe because symbols can collide. Use CoinPaprika IDs and metadata/name/category where available; maintain explicit reviewed asset classifications rather than relying solely on symbol.
4. Large 24h moves should be flagged and investigated, not automatically discarded.
5. Provider-reported aggregate volume is not verified exchange spot volume and is not a direct liquidity/spread measure.
6. The endpoint returned 2,000 records in this run; coverage is limited and must not be represented as the entire crypto universe.
7. Ticker endpoint does not provide sufficient intraday OHLCV/order-book data for technical confirmation or spread checks.
8. Current scanner labels every eligible asset `RESEARCH_ONLY`; no entry signal is produced.
9. Free API use is documented as personal use. Re-check terms before using the feed commercially or building a commercial service.

## Next implementation milestone: Scanner V2
- Fetch/cache the `/v1/coins` catalogue and join by exact CoinPaprika ID, never by symbol alone.
- Improve asset classification with reviewed stablecoin IDs/names and wrapped/bridged asset tags.
- Preserve excluded records with explicit exclusion reasons in audit output, not just counters.
- Add anomaly labels (e.g. extreme positive move, extreme negative move, inconsistent 24h/7d direction) without auto-deleting them.
- Add duplicate/underlying-asset grouping where reliable metadata supports it.
- Separate primary research candidates from anomaly watchlist.
- Cap initial research shortlist at 15; this is a research prioritization limit, not a buy signal.
- Keep raw snapshots immutable and timestamped; never overwrite historical runs.
- Add tests for filtering, timestamp age, symbol collisions, missing values and extreme moves.
- Inspect .gitignore before deciding whether to commit generated data.
- Next data-source test: fetch free CoinPaprika OHLCV for a small candidate sample (e.g. BTC, SOL, SPACE, ROBO, EVAA, FIGHT) and inspect returned timestamps/intervals/coverage before designing technical scoring. Respect quota; do not make a request per all 116 assets without a reason.

## Current research interpretation
Potential momentum follow-up candidates from the first scan include SPACE and ROBO; EVAA and FIGHT are extreme-move anomaly cases; ICNT has positive 24h but negative 7d performance; O and GRVT are downside anomaly cases. None has passed fundamental, technical, independent-evidence, liquidity, risk/reward or entry-confirmation gates. No confirmed entry candidate exists from this scan.

## Resume instructions
Resume by reviewing this checkpoint, then inspect the current local `tools/crypto_scanner.py` and `.gitignore`. Build and test V2 in small, verifiable steps. Do not ask the user to repeat the scan outputs above.
