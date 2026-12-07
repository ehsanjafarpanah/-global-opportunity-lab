"""Regression tests for CFTC provenance, publication freshness, and FX reference checks."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from engine.providers import frankfurter
from engine.scoring import _fresh_ratio_from_evidence, score_discovery
from engine.schema import Evidence, SignalResult
from engine.signals import SignalContext
from engine.signals.technical import _pair_currencies, evaluate as technical_evaluate
from engine.schema import Asset, Bar, Observation


NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)


def sig(category: str, score: float | None, *, available: bool = True, provenance: str | None = None, source_url: str | None = None) -> SignalResult:
    return SignalResult(
        category=category,
        available=available,
        score=score if available else None,
        confidence="medium",
        rationale="test",
        evidence=[Evidence(
            claim="test", source_url=source_url or "https://example.invalid/source", source_name="test",
            grade="A", retrieved_at_utc=NOW.isoformat(), published_at_utc=NOW.isoformat(),
            provenance=provenance, value=score,
        )] if available else [],
        unavailable_reason="" if available else "n/a",
    )


def make_signal(category: str, score: float, provenance: str) -> SignalResult:
    return sig(category, score, provenance=provenance, source_url="https://www.cftc.gov/x")


class TestCftcSharedProvenance(unittest.TestCase):
    def test_real_cftc_signals_emit_same_provenance_key_and_dedup_discovery(self):
        from engine.signals.institutional import _cftc
        from engine.signals.supply_demand import _cftc_supply

        rows = [
            {"date": f"2026-11-{day:02d}", "open_interest": 100 + day, "noncomm_long": 50, "noncomm_short": 20, "noncomm_spread": 0, "comm_long": 30, "comm_short": 30}
            for day in (1, 8, 15, 22)
        ]
        asset = Asset(
            asset_id="CMDTY-GOLD", symbol="GC=F", name="Gold", asset_class="commodity", group="commodities-metals",
            venue="CME", quote_currency="USD", provider="fixture", provider_symbol="GC=F", cftc_markets=("GOLD",),
        )
        obs = Observation(asset_id=asset.asset_id, as_of_utc=NOW.isoformat(), retrieved_at_utc=NOW.isoformat(), price=1.0, currency="USD", provider="fixture", source_url="https://example.invalid")
        ctx = SignalContext(retrieved_at_utc=NOW.isoformat(), cftc={"GOLD": rows, "__meta__": {}})
        supply = _cftc_supply(asset, obs, ctx)
        institutional = _cftc(asset, obs, ctx)
        self.assertTrue(supply.available); self.assertTrue(institutional.available)
        supply_keys = {item.provenance_key() for item in supply.evidence}
        institutional_keys = {item.provenance_key() for item in institutional.evidence}
        shared = supply_keys & institutional_keys
        self.assertTrue(shared)
        signals = {"supply_demand": supply, "institutional": institutional, "fundamental": sig("fundamental", 50.0)}
        score_discovery(signals)

    def test_one_shared_cftc_report_not_two_independent_weights(self):
        shared = "cftc:https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm:GOLD:2026-12-01"
        signals = {
            "fundamental": sig("fundamental", 50.0, source_url="https://data.sec.gov/x"),
            "supply_demand": make_signal("supply_demand", 80.0, shared),
            "institutional": make_signal("institutional", 80.0, shared),
        }
        discovery, coverage, _ = score_discovery(signals)
        weight_supply = 15
        weight_institutional = 15
        weight_fundamental = 22
        original_pair_weight = weight_supply + weight_institutional
        corrected_pair_weight = max(weight_supply, weight_institutional)
        expected = (50 * weight_fundamental + 80 * corrected_pair_weight) / (
            weight_fundamental + corrected_pair_weight
        )
        old_double_count = (50 * weight_fundamental + 80 * original_pair_weight) / (
            weight_fundamental + original_pair_weight
        )
        self.assertAlmostEqual(discovery, expected)
        self.assertNotAlmostEqual(discovery, old_double_count)
        self.assertAlmostEqual(coverage, (weight_fundamental + corrected_pair_weight) / 100.0)
        self.assertLess(coverage, (weight_fundamental + original_pair_weight) / 100.0)

    def test_one_report_both_views_retained_and_weighted(self):
        shared = "cftc:https://x:GOLD:2026-12-01"
        signals = {
            "supply_demand": make_signal("supply_demand", 90.0, shared),
            "institutional": make_signal("institutional", 70.0, shared),
            "fundamental": sig("fundamental", 50.0),
        }
        discovery, _, _ = score_discovery(signals)
        combined = (90 * 15 + 70 * 15) / 30
        expected = (50 * 22 + combined * max(15, 15)) / (22 + max(15, 15))
        self.assertAlmostEqual(discovery, expected)

    def test_distinct_cftc_reports_and_other_shared_sources_not_collapsed(self):
        signals = {
            "fundamental": sig("fundamental", 50.0),
            "supply_demand": make_signal("supply_demand", 80.0, "cftc:x:GOLD:2026-12-01"),
            "institutional": make_signal("institutional", 80.0, "cftc:x:GOLD:2026-11-24"),
        }
        discovery, coverage, _ = score_discovery(signals)
        expected = (50 * 22 + 80 * 30) / 52
        self.assertAlmostEqual(discovery, expected)
        self.assertAlmostEqual(coverage, 52 / 100.0)


class TestPublicationFreshness(unittest.TestCase):
    def _evidence(self, *, published_at_utc: str | None = None, retrieved_at_utc: str | None = None, stale: bool = False, metadata: dict | None = None) -> Evidence:
        return Evidence(
            claim="x", source_url="https://example.invalid", source_name="x", grade="A",
            retrieved_at_utc=retrieved_at_utc or NOW.isoformat(), published_at_utc=published_at_utc,
            stale=stale, metadata=metadata or {},
        )

    def _fresh(self, item: Evidence) -> float:
        return _fresh_ratio_from_evidence({"fundamental": SignalResult(category="fundamental", available=True, score=50, confidence="medium", rationale="x", evidence=[item])}, [item], NOW)

    def test_unknown_or_missing_publication_cannot_use_retrieval_as_publication(self):
        self.assertEqual(self._fresh(self._evidence(retrieved_at_utc=NOW.isoformat(), published_at_utc=None)), 0.0)
        self.assertEqual(self._fresh(self._evidence(retrieved_at_utc=NOW.isoformat(), published_at_utc="not-a-time")), 0.0)
        self.assertEqual(self._fresh(self._evidence(published_at_utc=NOW.isoformat(), metadata={"publication_date_known": None})), 0.0)
        self.assertEqual(self._fresh(self._evidence(published_at_utc=NOW.isoformat(), metadata={"publication_date_known": False})), 0.0)

    def test_inferred_unknown_and_unverified_publication_rejected(self):
        for source in [
            "inferred", "inferred_cftc_standard_friday_release", "unknown", "n/a", "unverified", "unsupported",
        ]:
            with self.subTest(source=source):
                item = self._evidence(published_at_utc=NOW.isoformat(), metadata={"publication_date_known": True, "publication_date_source": source})
                self.assertEqual(self._fresh(item), 0.0)

    def test_explicit_publication_inside_window_accepted_only_when_not_stale(self):
        explicit = self._evidence(published_at_utc=NOW.isoformat(), metadata={"publication_date_known": True, "publication_date_source": "reported"})
        self.assertEqual(self._fresh(explicit), 1.0)
        implicit = self._evidence(published_at_utc=NOW.isoformat())
        self.assertEqual(self._fresh(implicit), 1.0)
        self.assertEqual(self._fresh(self._evidence(published_at_utc=NOW.isoformat(), stale=True)), 0.0)
        self.assertEqual(self._fresh(self._evidence(published_at_utc=(NOW + timedelta(days=1)).isoformat())), 0.0)
        self.assertEqual(self._fresh(self._evidence(published_at_utc=(NOW - timedelta(days=121)).isoformat())), 0.0)

    def test_cftc_inferred_publication_date_known_false_does_not_qualify(self):
        item = self._evidence(
            published_at_utc=NOW.isoformat(),
            metadata={"publication_date_known": False, "publication_date_source": "inferred_cftc_standard_friday_release"},
        )
        self.assertEqual(self._fresh(item), 0.0)

    def test_scoring_no_longer_uses_retrieval_fallback_for_freshness(self):
        item = self._evidence(retrieved_at_utc=NOW.isoformat(), published_at_utc=None)
        self.assertEqual(item.age_days(NOW), 0.0)  # pre-existing Evidence helper remains additive
        self.assertEqual(self._fresh(item), 0.0)   # verified scoring freshness requires publication


class TestFrankfurterSemantics(unittest.TestCase):
    def test_base_currency_usd_and_pair_inversion(self):
        self.assertEqual(frankfurter.BASE, "https://api.frankfurter.app")
        url = frankfurter.latest_url("USD", ("EUR", "GBP", "AUD", "JPY", "CHF", "CNY"))
        self.assertIn("from=USD", url)
        query = parse_qs(urlparse(url).query)
        self.assertEqual(set(query["to"][0].split(",")), {"EUR", "GBP", "AUD", "JPY", "CHF", "CNY"})
        self.assertAlmostEqual(frankfurter.implied_usd_price("EURUSD", {"EUR": 0.5}), 2.0)
        self.assertAlmostEqual(frankfurter.implied_usd_price("GBPUSD", {"GBP": 0.8}), 1.25)
        self.assertAlmostEqual(frankfurter.implied_usd_price("AUDUSD", {"AUD": 0.5}), 2.0)
        self.assertAlmostEqual(frankfurter.implied_usd_price("USDJPY", {"JPY": 150.0}), 150.0)
        self.assertAlmostEqual(frankfurter.implied_usd_price("USDCHF", {"CHF": 0.9}), 0.9)
        self.assertAlmostEqual(frankfurter.implied_usd_price("USDCNY", {"CNY": 7.0}), 7.0)
        self.assertIsNone(frankfurter.implied_usd_price("XXXYYY", {"EUR": 1.0}))

    def test_pair_currency_mapping(self):
        self.assertEqual(_pair_currencies("EURUSD"), ("EUR", "USD"))
        self.assertEqual(_pair_currencies("USDJPY"), ("USD", "JPY"))
        self.assertEqual(_pair_currencies("GBPUSD"), ("GBP", "USD"))
        self.assertEqual(_pair_currencies("AUDUSD"), ("AUD", "USD"))
        self.assertEqual(_pair_currencies("XXXYYY"), (None, None))

    def _fx_result(self, *, stale: bool = False, independent: bool = True, price: float = 1.08, implied: float = 1.0801):
        asset = Asset(
            asset_id="FX-EURUSD", symbol="EURUSD", name="EUR / USD", asset_class="fx",
            group="forex-rates", venue="FX", quote_currency="USD", provider="fixture", provider_symbol="EURUSD=X",
        )
        bars = []
        start = NOW - timedelta(days=len(range(60)))
        for i in range(60):
            value = 1.0 + i * 0.001
            date = (start + timedelta(days=i)).date().isoformat()
            bars.append(Bar(date=date, open=value, high=value * 1.01, low=value * 0.99, close=value, volume=1000))
        obs = Observation(
            asset_id=asset.asset_id, as_of_utc=NOW.isoformat(), retrieved_at_utc=NOW.isoformat(),
            price=price, currency="USD", provider="fixture", source_url="https://example.invalid", bars=bars,
        )
        ctx = SignalContext(retrieved_at_utc=NOW.isoformat(), fx_checks={
            asset.asset_id: {
                "implied_price": implied, "reference_date": NOW.date().isoformat(), "source_url": "https://api.frankfurter.app/latest",
                "provider": "frankfurter", "source": "Frankfurter/ECB reference FX", "independent": independent,
                "actual_retrieved_at_utc": NOW.isoformat(), "stale": stale, "cache_status": "stale" if stale else "network",
            }
        })
        return technical_evaluate(asset, obs, ctx)

    def test_stale_reference_cannot_pass_or_claim_fresh_validation(self):
        stale = self._fx_result(stale=True).metrics["fx_validation"]
        self.assertFalse(stale["pass"])
        self.assertTrue(stale["numeric_deviation_pass"])
        self.assertTrue(stale["stale"])
        evidence = [e for e in self._fx_result(stale=True).evidence if "Frankfurter" in e.source_name][0]
        self.assertTrue(evidence.stale)
        self.assertEqual(evidence.grade, "B")
        technical = SignalResult(category="technical", available=True, score=50, confidence="medium", rationale="x", evidence=[evidence])
        self.assertEqual(_fresh_ratio_from_evidence({"technical": technical}, [evidence], NOW), 0.0)

    def test_numeric_deviation_pass_distinct_and_stale_separate(self):
        passing = self._fx_result().metrics["fx_validation"]
        self.assertTrue(passing["pass"]); self.assertTrue(passing["numeric_deviation_pass"])
        deviation = self._fx_result(price=1.5).metrics["fx_validation"]
        self.assertFalse(deviation["numeric_deviation_pass"]); self.assertFalse(deviation["pass"])

    def test_independent_cross_check_requires_verified_independent_source_not_verification_badge(self):
        verified = [e for e in self._fx_result().evidence if "Frankfurter" in e.source_name][0]
        self.assertIn("Independent source", verified.claim)
        self.assertIn("independent reference check", verified.source_name)
        self.assertNotIn("independent primary reference", verified.source_name)
        self.assertIn("not executable quote", verified.note)
        self.assertNotIn("independent validation only", verified.note)
        unverified = [e for e in self._fx_result(independent=False).evidence if "Frankfurter" in e.source_name][0]
        self.assertNotIn("Independent source", unverified.claim)
        self.assertIn("independence not verified", unverified.source_name)
        self.assertFalse(unverified.metadata["independent"])

    def test_reference_rate_not_executable_or_scoring_and_no_invented_source(self):
        result = self._fx_result()
        reference = [e for e in result.evidence if "Frankfurter" in e.source_name][0]
        self.assertIn("Reference rate, not executable quote", reference.note)
        self.assertIn("does not change technical score", reference.note)
        self.assertEqual(reference.metadata["reference_base_currency"], "USD")
        self.assertEqual(reference.metadata["base_currency"], "EUR")
        self.assertEqual(reference.metadata["quote_currency"], "USD")


if __name__ == "__main__":
    unittest.main()
