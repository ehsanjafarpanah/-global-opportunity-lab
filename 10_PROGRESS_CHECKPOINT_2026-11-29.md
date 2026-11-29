# Progress Checkpoint — 2026-11-29

## Project
Global Opportunity Lab  
Repository: https://github.com/ehsanjafarpanah/-global-opportunity-lab  
Branch: main  
Local Windows path: `C:\Users\simin\-global-opportunity-lab`

This checkpoint records the work completed in the 2026-11-29 working session. Preserve earlier dated research snapshots; do not overwrite historical observations.

## Project objective and operating rules
- Build a continuously improving, free-first opportunity discovery engine across crypto, equities, commodities/metals, FX, and ETFs/indices.
- Primary horizon: short-term (3–30 days).
- Combined analysis: catalyst/fundamentals, technical structure, capital flows/activity, sentiment, macro regime, and risk.
- Discovery is not a buy signal. Never manufacture candidates to fill a quota.
- Maximum 15 initial candidates and no more than 3 deep dives per run.
- A zero-entry day is a valid outcome.
- Do not label an instrument Entry Candidate unless all hard gates pass, including clear venue/currency, fresh evidence, suitable liquidity/spread, explicit invalidation, and estimated pre-cost R/R of at least 2:1.
- Social posts are discovery leads, not proof. Material catalysts require at least one primary or established source.
- Keep raw inputs separate from derived metrics; preserve timestamped snapshots to avoid look-ahead bias.
- Python standard library first. No unnecessary paid tools or subscriptions. Never commit API keys, cookies, tokens, or personal account data.

## Repository structure confirmed locally
The user ran:
```powershell
Get-ChildItem -Recurse -File | Select-Object FullName
```
Files present included:
- `README.md`
- `00_MASTER_METHOD.md`
- `01_MARKET_SOURCES.md`
- `02_DISCOVERY_ENGINE.md`
- `03_SCORING_MODEL.md`
- `04_RISK_FRAMEWORK.md`
- `05_DAILY_LOG_TEMPLATE.md`
- `06_PERFORMANCE_TRACKING.md`
- `07_DECISIONS_LOG.md`
- `08_DATA_SCHEMA.md`
- `09_FIRST_RUN_CHECKLIST.md`
- `data/candidates_template.csv`
- `markets/README.md`
- market folders: crypto, equities, commodities, forex, etfs-indices
- `tools/README.md`
- `tools/validate_candidates.py`
- `watchlists/2026-11-25-first-scan.md`
- `.gitignore` and `LICENSE`

## Local environment and validation
- Windows PowerShell.
- Python reports version `3.14.7`.
- Repository cloned successfully to `C:\Users\simin\-global-opportunity-lab`.
- Earlier commands failed only because the user was initially outside the repository and the Desktop folder did not exist. Correct working directory command:
  ```powershell
  cd "C:\Users\simin\-global-opportunity-lab"
  ```
- Successful validator run from repository root:
  ```powershell
  py tools/validate_candidates.py data/candidates_template.csv
  ```
  Output:
  ```
  Validated 0 row(s): 0 error(s), 0 warning(s)
  ```
- This confirms the template/schema validator runs. It does NOT validate real-world evidence or fetch market data.

## Method and checklist reviewed
The user displayed the contents of:
- `tools/README.md`
- `01_MARKET_SOURCES.md`
- `09_FIRST_RUN_CHECKLIST.md`
- `03_SCORING_MODEL.md`
- `02_DISCOVERY_ENGINE.md`

Key rules:
- Phase 0: manually validate auditable candidate records.
- Phase 1: local data hygiene using Python standard library.
- Phase 2: add one free/public data connector at a time; record retrieval time, source timestamp, units, coverage, failure state; respect provider terms and access controls.
- Phase 3: screening/reporting; normalize per market, calculate technical and relative-strength features, rank candidates, produce dated Markdown/CSV; raw inputs separate from derived metrics.
- Phase 4: outcome snapshots and forward performance metrics; preserve original snapshots.
- Scoring weights: Catalyst 20, Technical 20, Capital flows/activity 15, Fundamentals/valuation 15, Sentiment 10, Macro/regime 10, Risk/supply/positioning 10. Each dimension rating 0–5; weighted points = weight × rating / 5.
- Score bands: 85–100 exceptional research priority; 75–84 strong watchlist; 65–74 watch; 50–64 monitor; below 50 normally reject.
- Hard gates override score. Missing data must be marked N/A where genuinely inapplicable; do not assign zero simply because data is unavailable.
- Candidate evidence card includes exact instrument, venue, quote currency, discovery price, benchmark/timeframe, signal family, thesis, catalyst/window, evidence URLs and grades with published/retrieved timestamps, technical state/levels, liquidity/spread, bull/base/bear cases, entry, invalidation, targets, R/R, score, confidence, status, and counter-evidence.
- Confidence is distinct from score.

## Existing 2026-11-25 research snapshot
The user pasted a substantial excerpt from `watchlists/2026-11-25-first-scan.md`. It concluded:
- DELL: fundamental research priority, but trade setup deferred pending stable post-earnings range, higher low, and volume-confirmed breakout.
- BTC: watch only; ETF outflows and weak structure; no short solely due to oversold RSI or bearish sentiment.
- Copper: bullish contrarian thesis downgraded after LME stocks rose from 274,000t (Oct 30) to 330,975t (Nov 23), while 3-month copper fell from $14,250/t to $12,170/t; provisional score reduced to 55.
- DELL provisional score 70; BTC 68.
- ANT long rejected for now; other items deferred.
- Conclusion: no confirmed entry candidate in that historical scan.
This is a historical snapshot, not a current 2026-11-29 trade recommendation. Preserve it unchanged.

## Connector access tests performed on 2026-11-29
### Binance
Command:
```powershell
Invoke-RestMethod "https://data-api.binance.vision/api/v3/ping"
```
Returned a restriction message: service unavailable from a restricted location under Binance eligibility terms. Do not build around Binance access or attempt to bypass regional restrictions.

### Kraken
Commands:
```powershell
Invoke-RestMethod "https://api.kraken.com/0/public/SystemStatus"
Invoke-RestMethod "https://api.kraken.com/0/public/Ticker?pair=XBTUSD"
```
SystemStatus returned a web request exception; Ticker returned error code 1009. Kraken is not currently reachable from the user's network. Do not assume the problem is Python; this is a service/network access failure.

### CoinPaprika
Command:
```powershell
Invoke-RestMethod "https://api.coinpaprika.com/v1/tickers/btc-bitcoin"
```
This succeeded and returned:
- id: btc-bitcoin
- name: Bitcoin
- symbol: BTC
- rank: 1
- total_supply: 20118591
- max_supply: 21000000
- beta_value: 1.06232
- first_data_at: 2010-07-17T00:00:00Z
- last_updated: 2026-11-29T19:06:05Z
- quotes displayed as nested PowerShell object `@{USD=}`, so the detailed USD fields have NOT yet been inspected.
Conclusion: CoinPaprika endpoint is reachable from current network. It is a possible first crypto data connector, but detailed field validation, endpoint terms/rate limits, and quote completeness still need checking. Do not yet claim the scanner is built or that all required fields are verified.

## Exact next step when resuming
The last instruction sent to the user was to run this command from the repository root to inspect nested USD fields:
```powershell
Invoke-RestMethod "https://api.coinpaprika.com/v1/tickers/btc-bitcoin" | ConvertTo-Json -Depth 8
```
Check especially:
- `quotes.USD.price`
- `quotes.USD.volume_24h`
- `quotes.USD.market_cap`
- `quotes.USD.percent_change_24h`
- `last_updated`

After seeing the output:
1. Confirm which fields are actually present and numeric.
2. Check CoinPaprika's current public API documentation, free access/rate limits, coverage, update frequency, licensing/terms, and endpoint behavior. Do not assume details based only on an earlier description.
3. Design a minimal independently testable CoinPaprika connector in `tools/`, Python standard library first.
4. Save raw response separately from derived features; log UTC retrieval timestamp, provider timestamp, units, instrument ID, quote currency, and errors/staleness.
5. Produce CSV output only after schema and field mapping are verified.
6. Do not yet claim a broad multi-market scanner; first validate a small crypto connector end-to-end.
7. Do not modify the existing historical watchlist.

## Suggested resume prompt
“ادامه پروژه Global Opportunity Lab از checkpoint مورخ 2026-11-29. در PowerShell داخل مخزن هستم. آخرین کار این بود که خروجی کامل CoinPaprika را با ConvertTo-Json -Depth 8 بررسی کنیم. از همان نقطه ادامه بده و تا وقتی فیلدهای داده و شرایط API تأیید نشده‌اند اسکنر را نساز.”
