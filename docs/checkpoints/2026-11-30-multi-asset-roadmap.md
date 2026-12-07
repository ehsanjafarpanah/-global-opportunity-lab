# Project Checkpoint — 2026-11-30

## Scope and objective
Global Opportunity Lab is a multi-asset opportunity research engine, not a crypto-only project. Coverage:
- Equities / individual stocks
- ETFs and indices
- Precious metals and industrial commodities (gold, silver, copper, etc.)
- Energy commodities (crude oil, natural gas, etc.)
- FX / major currency pairs
- Cryptoassets

The goal is to identify evidence-backed opportunities, not to force trades.

## Research framework
- Tactical horizon: 3–30 days; broader research horizon: 3–6 months.
- Risk profile: medium; prefer confirmed setups over chasing price.
- Free data and tools first.
- Broad screening, shortlist up to 15, then deep research on up to 3 strongest candidates when evidence supports them.
- Assess technical structure, fundamentals, liquidity, valuation/value capture where relevant, catalysts, event risk, invalidation and risk/reward.
- For current pricing, prioritize today and at most the previous day; older data is historical context only.
- Research-only: no unsupported buy/sell calls. It is acceptable for a scan to return no qualifying opportunities.

## Social and alternative evidence
- X and Reddit are mandatory research layers for every crypto candidate; they must not be replaced by broad market sentiment indicators.
- For other asset classes, use social/community evidence when relevant, alongside primary sources, filings and specialist sources.
- Evaluate organic attention, contributor quality, unusual activity, promotional/manipulation risk and counterarguments.
- Cross-check narratives against market data, fundamentals, network activity or industry activity as applicable.
- If current X/Reddit evidence cannot be verified, explicitly mark it insufficient; do not infer sentiment from missing data.
- LinkedIn, developer/validator activity and specialist forums are supplementary where relevant.

## Crypto workstream — status at 2026-11-30
- Main local repository: `C:\Users\simin\-global-opportunity-lab`
- Latest known scanner: V2.2.2. Preserve all prior versions; do not edit existing versions unless necessary.
- Preserved versions include V1, V2.1, V2.2, V2.2.1 and V2.2.2 files.
- Latest known scan (2026-11-29): 2,000 provider records; 2,000 audited; 112 eligible; 58 stablecoins excluded; 169 duplicate-symbol records; 12 provisionally identified assets; 1 momentum candidate; 11 watchlist; 1,985 identity-review records; 0 invalid.
- The 12 identified assets remain provisional, not independently confirmed.
- LTC was the sole V2.2.2 momentum candidate (`PULLBACK_IN_UPTREND`), for research only.
- Preliminary comparative research covered LTC, BCH and JUP. No confirmed buy was established.
- Preliminary priority: LTC for technical follow-up; JUP for fundamental/value-capture follow-up; BCH lower priority. This is a research queue, not a buy ranking.
- LTC Reddit discussion was polarized, including promotional bottom-calling and long-term holder fatigue; fresh X evidence was not verifiable.
- BCH research noted payment-network utility and the May 2026 Layla upgrade, but adoption/merchant-acceptance concerns, a coordinated “bank run” campaign discussion, and a recent snapshot with futures volume roughly 10x spot raised caution. Current X evidence was unavailable.
- JUP has reported protocol revenue, but token value capture remains unclear; Reddit discussion questioned whether buybacks and trading volume create durable token demand. Fresh X evidence was unavailable.
- Continue remaining scanner candidates (SOL, ZEC, PUMP, OKB, BTC, ETH, DOT, ATOM, MON) with actual X and Reddit checks before ranking.
- Binance public API requests were denied due restricted location; do not attempt alternate domains or workarounds to evade that restriction. Kraken API returned error 1009 of unknown meaning. CoinPaprika has been used for scan data, daily ticker history and spot-market summaries. Never describe timestamped historical data as live.

## Next phase — expand to all asset classes
1. Preserve the existing crypto scanner and its version history.
2. Design separate data adapters for equities, ETFs/indices, commodities/energy and FX; do not apply crypto-specific metrics blindly.
3. Define a common opportunity schema plus asset-class-specific fields and normalized scoring.
4. Validate free data sources, market coverage, timestamps, licensing/access limitations and data quality before implementation.
5. Build and test a cross-market screener.
6. Produce a ranked cross-market watchlist with thesis, catalyst, risks, invalidation, confidence and source timestamps.

## Guardrails and repository boundaries
- Main multi-asset repository: `ehsanjafarpanah/-global-opportunity-lab`.
- Keep the separate specialist repository `ehsanjafarpanah/crypto-opportunity-lab` untouched.
- Never claim a GitHub change unless GitHub confirms the commit.
- Technical patterns, reported volume or social sentiment alone are insufficient evidence.
- Keep social evidence and counterarguments visible; missing data is not positive evidence.
