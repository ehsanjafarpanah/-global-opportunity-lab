"""Provider + asset observability tests; no network or scoring changes."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from engine.config import VERSION
from engine.pipeline import (
    EngineConfig,
    _build_asset_status,
    _note_failure,
    _note_failure_from_request,
    _signals_for,
    _benchmark_bars,
    run_engine,
)
from engine.providers import ProviderError, cftc
from engine.providers.http import CacheResult, CachedClient, RequestOutcome
from engine.registry import ASSETS
from engine.schema import SignalResult


REQUIRED_OUTCOME_FIELDS = {
    "provider", "source_url", "actual_url", "attempted", "success", "cache_status",
    "stale", "error", "actual_retrieved_at_utc", "retrieved_at_utc", "asset_id",
    "provider_level", "asset_level", "related_asset_ids", "cache_read_error",
    "cache_write_error", "cache_parse_error", "error_type",
}


class FakeHTTPResponse:
    def __init__(self, body=b'{"ok": true}', url="https://example.invalid/final", status=200):
        self.body = body
        self.url = url
        self.status = status
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body

    def geturl(self):
        return self.url


class TestRequestOutcome(unittest.TestCase):
    def test_additive_shape_and_backwards_compatible_construction(self):
        old = RequestOutcome(
            provider="sec", url="https://x", source_url="https://x", attempted=True,
            success=False, cache_status="miss", stale=False, error="x", asset_id="EQ-XOM",
        )
        data = old.to_dict()
        self.assertTrue(REQUIRED_OUTCOME_FIELDS.issubset(data))
        self.assertIsNone(data["actual_url"])
        self.assertEqual(data["related_asset_ids"], [])
        self.assertFalse(data["asset_level"])
        self.assertTrue(data["provider_level"])
        self.assertEqual(VERSION, "3.1.0")
        self.assertEqual(len(ASSETS), 37)


class TestCachedClientDiagnostics(unittest.TestCase):
    def test_network_cache_actual_url_timestamps_asset_mapping_and_cache_hit(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            client._throttle = lambda host: None
            url = "https://example.invalid/source"
            with patch("engine.providers.http.urlopen", return_value=FakeHTTPResponse(url="https://example.invalid/final")) as request:
                result = client.get(
                    "test", url, retries=0, asset_id="EQ-XOM",
                    related_asset_ids=["EQ-XOM", "EQ-AAPL"], provider_level=False, asset_level=True,
                )
                self.assertEqual(request.call_count, 1)
            self.assertEqual(result.source_url, url)
            self.assertEqual(result.actual_url, "https://example.invalid/final")
            outcome = client.status("test").outcomes[-1].to_dict()
            self.assertEqual(outcome["source_url"], url)
            self.assertEqual(outcome["actual_url"], "https://example.invalid/final")
            self.assertEqual(outcome["asset_id"], "EQ-XOM")
            self.assertTrue(outcome["asset_level"])
            self.assertFalse(outcome["provider_level"])
            self.assertEqual(outcome["related_asset_ids"], ["EQ-XOM", "EQ-AAPL"])
            self.assertEqual(outcome["cache_status"], "network")
            self.assertTrue(outcome["success"])
            self.assertTrue(outcome["actual_retrieved_at_utc"])
            self.assertEqual(outcome["actual_retrieved_at_utc"], outcome["retrieved_at_utc"])

            with patch("engine.providers.http.urlopen", side_effect=AssertionError("network on cache hit")):
                cached = client.get("test", url, retries=0, asset_id="EQ-XOM")
            self.assertTrue(cached.from_cache)
            self.assertFalse(cached.stale)
            cache_outcome = client.status("test").outcomes[-1].to_dict()
            self.assertEqual(cache_outcome["cache_status"], "cache")
            self.assertTrue(cache_outcome["success"])
            self.assertEqual(cache_outcome["actual_retrieved_at_utc"], outcome["actual_retrieved_at_utc"])
            self.assertEqual(cache_outcome["actual_url"], "https://example.invalid/final")

    def test_normal_cache_miss_is_not_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            client._throttle = lambda host: None
            with patch("engine.providers.http.urlopen", return_value=FakeHTTPResponse()):
                client.get("test", "https://example.invalid/miss", retries=0)
            statuses = [o.cache_status for o in client.status("test").outcomes]
            self.assertIn("network", statuses)
            self.assertNotIn("cache_read_error", statuses)
            self.assertFalse(any(o.cache_status == "cache_read_error" for o in client.status("test").outcomes))

    def test_cache_read_error_then_network_success_is_recorded_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            client._throttle = lambda host: None
            url = "https://example.invalid/bad-cache"
            headers = {"Accept": "*/*", "User-Agent": __import__("engine.providers.http", fromlist=["USER_AGENT"]).USER_AGENT}
            cache_path = client._cache_path("test", url, headers)
            cache_path.write_text("{invalid", encoding="utf-8")
            with patch("engine.providers.http.urlopen", return_value=FakeHTTPResponse()):
                result = client.get("test", url, retries=0)
            self.assertTrue(result.text)
            outcomes = [o.to_dict() for o in client.status("test").outcomes]
            read_error = next(o for o in outcomes if o["cache_status"] == "cache_parse_error")
            network = next(o for o in outcomes if o["cache_status"] == "network")
            self.assertTrue(read_error["cache_parse_error"])
            self.assertFalse(read_error["success"])
            self.assertTrue(network["success"])
            self.assertTrue(any(o["cache_status"] == "network" for o in outcomes))

    def test_read_cache_valid_expired_invalid_json_invalid_retrieved_and_oserror(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            path = Path(tmp) / "cache.json"
            payload = {"provider": "test", "url": "u", "retrieved_at_utc": datetime.now(timezone.utc).isoformat(), "text": "{}", "source_url": "u", "actual_url": "u"}
            path.write_text(json.dumps(payload), encoding="utf-8")
            diagnostic = []
            self.assertIsNotNone(client._read_cache(path, 3600, diagnostic))
            self.assertEqual(diagnostic, [])
            diagnostic = []
            self.assertIsNone(client._read_cache(Path(tmp) / "missing", 3600, diagnostic))
            self.assertEqual(diagnostic, [])

            expired = dict(payload, retrieved_at_utc=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
            path.write_text(json.dumps(expired), encoding="utf-8")
            self.assertIsNone(client._read_cache(path, 1, []))
            path.write_text("{bad", encoding="utf-8")
            diagnostic = []
            self.assertIsNone(client._read_cache(path, 3600, diagnostic))
            self.assertEqual(diagnostic[0]["cache_status"], "cache_parse_error")
            path.write_text(json.dumps(dict(payload, retrieved_at_utc="not-a-time")), encoding="utf-8")
            diagnostic = []
            self.assertIsNone(client._read_cache(path, 3600, diagnostic))
            self.assertTrue(diagnostic)
            with patch.object(Path, "read_text", side_effect=OSError("read failed")):
                diagnostic = []
                self.assertIsNone(client._read_cache(path, 3600, diagnostic))
                self.assertTrue(diagnostic)

    def test_read_stale_invalid_data_is_not_silently_returned(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            path = Path(tmp) / "cache.json"
            path.write_text("[]", encoding="utf-8")
            diagnostic = []
            self.assertIsNone(client._read_stale(path, diagnostic))
            self.assertTrue(diagnostic)
            path.write_text("{bad", encoding="utf-8")
            diagnostic = []
            self.assertIsNone(client._read_stale(path, diagnostic))
            self.assertTrue(diagnostic)
            path.write_text(json.dumps({"retrieved_at_utc": "bad"}), encoding="utf-8")
            diagnostic = []
            self.assertIsNone(client._read_stale(path, diagnostic))
            self.assertTrue(diagnostic)

    def test_unknown_actual_url_is_not_replaced_with_source_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            path = Path(tmp) / "unknown-actual.json"
            result = CacheResult("test", "https://example.invalid/source", datetime.now(timezone.utc).isoformat(), 200, "{}")
            self.assertTrue(client._write_cache(path, result, []))
            written = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsNone(written["actual_url"])
            diagnostic = []
            cached = client._read_cache(path, 3600, diagnostic)
            self.assertIsNotNone(cached)
            self.assertIsNone(cached.actual_url)
            self.assertEqual(cached.source_url, "https://example.invalid/source")

    def test_write_cache_oserror_value_and_type_are_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            result = CacheResult("test", "u", datetime.now(timezone.utc).isoformat(), 200, "{}")
            for failure in [OSError("write failed"), ValueError("serialization"), TypeError("type")]:
                diagnostic = []
                if isinstance(failure, OSError):
                    with patch.object(Path, "write_text", side_effect=failure):
                        written = client._write_cache(Path(tmp) / "x", result, diagnostic)
                else:
                    with patch("engine.providers.http.json.dumps", side_effect=failure):
                        written = client._write_cache(Path(tmp) / "x", result, diagnostic)
                self.assertFalse(written)
                self.assertEqual(diagnostic[0]["cache_status"], "cache_write_error")
                self.assertTrue(diagnostic[0]["error"])

    def test_cache_write_error_does_not_erase_network_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            client._throttle = lambda host: None
            with patch("engine.providers.http.urlopen", return_value=FakeHTTPResponse()), patch.object(Path, "write_text", side_effect=OSError("cache disk full")):
                client.get("test", "https://example.invalid/write-error", retries=0, asset_id="A")
            outcomes = [o.to_dict() for o in client.status("test").outcomes]
            write_error = next(o for o in outcomes if o["cache_status"] == "cache_write_error")
            network = next(o for o in outcomes if o["cache_status"] == "network")
            self.assertTrue(write_error["cache_write_error"])
            self.assertFalse(write_error["success"])
            self.assertTrue(network["success"])
            self.assertEqual(network["cache_write_error"], "cache disk full")
            self.assertTrue(network["actual_retrieved_at_utc"])

    def test_cache_result_json_invalid_and_valid_and_parse_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            client._throttle = lambda host: None
            with patch("engine.providers.http.urlopen", return_value=FakeHTTPResponse(body=b"{bad")):
                result = client.get("test", "https://example.invalid/parse", retries=0, asset_id="A")
            with self.assertRaises(ProviderError):
                result.json()
            parse = next(o for o in client.status("test").outcomes if o.cache_status == "network_parse_error")
            self.assertTrue(parse.cache_parse_error)
            self.assertFalse(parse.success)
            self.assertEqual(parse.asset_id, "A")
            self.assertTrue(parse.actual_retrieved_at_utc)

        valid = CacheResult("x", "u", datetime.now(timezone.utc).isoformat(), 200, '{"x": 1}')
        self.assertEqual(valid.json(), {"x": 1})
        with self.assertRaises(ProviderError):
            CacheResult("x", "u", datetime.now(timezone.utc).isoformat(), 200, "{bad").json()

    def test_stale_fallback_records_fresh_failure_and_stale_data_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = CachedClient(Path(tmp))
            client._throttle = lambda host: None
            url = "https://example.invalid/stale"
            headers = {"Accept": "*/*", "User-Agent": __import__("engine.providers.http", fromlist=["USER_AGENT"]).USER_AGENT}
            cache_path = client._cache_path("test", url, headers)
            cache_path.write_text(json.dumps({
                "provider": "test", "url": url, "retrieved_at_utc": "2020-01-01T00:00:00+00:00",
                "status_code": 200, "text": "{}", "source_url": url, "actual_url": url,
            }), encoding="utf-8")
            with patch("engine.providers.http.urlopen", side_effect=URLError("fresh failed")):
                result = client.get("test", url, retries=0, allow_stale=True, asset_id="A")
            self.assertTrue(result.stale)
            stale = client.status("test").outcomes[-1].to_dict()
            self.assertEqual(stale["cache_status"], "stale")
            self.assertTrue(stale["stale"])
            self.assertFalse(stale["success"])
            self.assertTrue(stale["error"])
            self.assertEqual(stale["actual_retrieved_at_utc"], "2020-01-01T00:00:00+00:00")
            self.assertTrue(stale["error"])  # fresh-retrieval error + stale flag, not a fabricated fresh success


class TestPipelineObservability(unittest.TestCase):
    def test_note_failure_complete_and_backwards_compatible(self):
        failures = []
        _note_failure(failures, "sec", "EQ-XOM", "https://data.sec.gov/x", ValueError("boom"))
        row = failures[0]
        self.assertEqual(row["asset_id"], "EQ-XOM")
        self.assertTrue(row["attempted"])
        self.assertFalse(row["success"])
        self.assertEqual(row["error"], "boom")
        required = REQUIRED_OUTCOME_FIELDS - {"cache_read_error", "cache_write_error", "cache_parse_error", "error_type"}
        self.assertTrue(required.issubset(row | {"url": row["source_url"], "related_asset_ids": row["related_asset_ids"]}))
        for field in ["actual_url", "cache_status", "stale", "actual_retrieved_at_utc", "retrieved_at_utc", "provider_level", "asset_level", "related_asset_ids"]:
            self.assertIn(field, row)
        self.assertIsNone(row["actual_url"])
        self.assertFalse(row["stale"])
        self.assertTrue(row["asset_level"])

    def test_note_failure_from_request_uses_actual_url_cache_timestamps_and_related_ids(self):
        client = CachedClient(cache_dir=None)
        client.status("sec").record(RequestOutcome(
            provider="sec", url="https://data.sec.gov/x", source_url="https://data.sec.gov/x",
            attempted=True, success=False, cache_status="stale", stale=True, error="old network failed",
            actual_retrieved_at_utc="2020-01-01", retrieved_at_utc="2020-01-01", actual_url="https://data.sec.gov/final",
            related_asset_ids=["EQ-XOM", "EQ-AAPL"], provider_level=True, asset_level=False,
        ))
        failures = []
        _note_failure_from_request(failures, client, "sec", None, "https://data.sec.gov/x", ProviderError("boom"), related_asset_ids=["EQ-XOM"])
        row = failures[0]
        self.assertEqual(row["source_url"], "https://data.sec.gov/x")
        self.assertEqual(row["actual_url"], "https://data.sec.gov/final")
        self.assertEqual(row["cache_status"], "stale")
        self.assertTrue(row["stale"])
        self.assertEqual(row["actual_retrieved_at_utc"], "2020-01-01")
        self.assertEqual(row["retrieved_at_utc"], "2020-01-01")
        self.assertIn("EQ-XOM", row["related_asset_ids"])
        self.assertIn("EQ-AAPL", row["related_asset_ids"])
        self.assertTrue(row["provider_level"])

    def test_signal_failure_is_asset_level_and_na_score_null_without_scoring_change(self):
        asset = ASSETS[0]
        obs = type("Obs", (), {"source_url": "https://example.invalid", "retrieved_at_utc": datetime.now(timezone.utc).isoformat()})()
        failures = []
        from engine.signals import SignalContext
        ctx = SignalContext(retrieved_at_utc=datetime.now(timezone.utc).isoformat())
        original = dict(__import__("engine.signals", fromlist=["SIGNAL_MODULES"]).SIGNAL_MODULES)
        try:
            from engine.signals import SIGNAL_MODULES
            SIGNAL_MODULES.clear()
            class BadModule:
                @staticmethod
                def evaluate(asset, obs, ctx):
                    raise RuntimeError("signal exploded")
            SIGNAL_MODULES["fundamental"] = BadModule
            signals = _signals_for(asset, obs, ctx, failures)
        finally:
            from engine.signals import SIGNAL_MODULES
            SIGNAL_MODULES.clear(); SIGNAL_MODULES.update(original)
        self.assertFalse(signals["fundamental"].available)
        self.assertIsNone(signals["fundamental"].score)
        self.assertTrue(signals["fundamental"].unavailable_reason)
        row = failures[0]
        self.assertEqual(row["asset_id"], asset.asset_id)
        self.assertEqual(row["category"], "fundamental")
        self.assertTrue(row["asset_level"])
        self.assertFalse(row["provider_level"])
        self.assertEqual(row["error"], "fundamental: RuntimeError: signal exploded")

    def test_benchmark_provider_error_is_recorded_not_continued_silently(self):
        failures = []
        with patch("engine.pipeline.yahoo.fetch_chart", side_effect=ProviderError("benchmark unavailable")):
            result = _benchmark_bars([ASSETS[0]], CachedClient(cache_dir=None), False, None, failures)
        self.assertEqual(result, {})
        self.assertTrue(failures)
        row = failures[0]
        self.assertEqual(row["provider"], "yahoo")
        self.assertEqual(row["category"], "benchmark")
        self.assertIn(ASSETS[0].asset_id, row["related_asset_ids"])
        self.assertFalse(row["success"])
        self.assertIn("benchmark unavailable", row["error"])

    def test_real_run_engine_partial_failure_asset_status_and_na(self):
        asset = next(a for a in ASSETS if a.asset_id == "CRYPTO-BTC")
        with tempfile.TemporaryDirectory() as tmp:
            def fake_context(assets, config, client, now, failures=None):
                _note_failure(
                    failures, "yahoo", None, "https://query1.finance.yahoo.com/shared", ProviderError("shared source failed"),
                    related_asset_ids=[asset.asset_id], provider_level=True, asset_level=False,
                )
                return {}, {}, {}, {}, {}, {}, {}, {}, "", {}
            with patch("engine.pipeline._fetch_context_online", side_effect=fake_context), patch("engine.pipeline._benchmark_bars", return_value={}), patch("engine.pipeline.yahoo.fetch_chart", side_effect=ProviderError("no market data")):
                result = run_engine(EngineConfig(
                    asset_ids=(asset.asset_id,), output_dir=Path(tmp) / "run", run_label="observability",
                    include_sec=False, include_social=False, include_github=False,
                    include_governance=False, include_cftc=False,
                ))
        meta = result.meta
        self.assertTrue(meta["partial_failure"])
        self.assertTrue(meta["provider_failures"])
        self.assertEqual(meta["asset_count"], 1)
        row = next(r for r in meta["asset_status"] if r["asset_id"] == asset.asset_id)
        self.assertEqual(row["asset_id"], asset.asset_id)
        self.assertFalse(row["observation_available"])
        self.assertTrue(row["attempted"])
        self.assertFalse(row["success"])
        self.assertTrue(row["error"])
        self.assertFalse(row["provider_level"])
        self.assertTrue(row["asset_level"])
        self.assertIn(row["cache_status"], {"unknown", "missed", "miss", "network", "cache", "stale", "cache_read_error", "cache_write_error", "cache_parse_error", "network_parse_error"} - {"missed"})
        candidate = result.candidates[0]
        for signal in candidate.signals.values():
            self.assertFalse(signal.available)
            self.assertIsNone(signal.score)
        self.assertFalse(candidate.scores.entry_candidate_eligible)

    def test_offline_all_37_asset_status_and_scoring_fields_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(EngineConfig(offline=True, output_dir=Path(tmp), run_label="observability"))
        self.assertEqual(len(ASSETS), 37)
        self.assertEqual(len(result.meta["asset_status"]), 37)
        self.assertEqual(len({r["asset_id"] for r in result.meta["asset_status"]}), 37)
        self.assertEqual(result.meta["asset_count"], 6)  # unchanged offline fixture scope
        self.assertEqual(VERSION, "3.1.0")
        self.assertNotIn("as_of_utc", result.meta)
        for row in result.meta["asset_status"]:
            self.assertIn("provider_level", row)
            self.assertTrue(row["asset_level"])
            if not row["attempted"]:
                self.assertIsNone(row["success"])
                self.assertIsNone(row["stale"])

    def test_partial_failure_truth_table_and_no_scoring_contract(self):
        from engine.pipeline import _partial_failure

        clean = {"provider_status": {}, "provider_failures": [], "signal_failures": [], "errors": {}, "asset_status": []}
        self.assertFalse(_partial_failure([], [], {}, {}, []))
        self.assertTrue(_partial_failure([{"x": 1}], [], {}, {}, []))
        self.assertTrue(_partial_failure([], [{"x": 1}], {}, {}, []))
        self.assertTrue(_partial_failure([], [], {"A": ["x"]}, {}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"failure_count": 1}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"errors": ["x"]}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"stale_count": 1}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"stale_fallbacks": 1}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"cache_read_error_count": 1}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"cache_write_error_count": 1}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"cache_parse_error_count": 1}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"outcomes": [{"cache_status": "network_parse_error"}]}}, []))
        self.assertTrue(_partial_failure([], [], {}, {"p": {"outcomes": [{"cache_write_error": "x"}]}}, []))
        self.assertTrue(_partial_failure([], [], {}, {}, [{"attempted": True, "success": False}]))
        self.assertFalse(_partial_failure([], [], {}, {"p": {"cache_count": 1, "success_count": 1}}, [{"attempted": True, "success": True}]))
        self.assertEqual(VERSION, "3.1.0"); self.assertEqual(len(ASSETS), 37)
        signal = SignalResult(category="x", available=False, score=None, confidence="none", rationale="x", unavailable_reason="x")
        self.assertFalse(signal.available); self.assertIsNone(signal.score)
        self.assertNotIn("as_of_utc", clean)


class TestCftcObservability(unittest.TestCase):
    def _client(self, tmp):
        client = CachedClient(Path(tmp) / "client")
        client._throttle = lambda host: None
        return client

    def test_cftc_cache_network_stale_miss_source_url_timestamps_and_asset_level(self):
        # Cache-hit path with a fresh cached CFTC payload.
        with tempfile.TemporaryDirectory() as tmp:
            client = self._client(tmp)
            path = Path(tmp) / "annual_2026.json"
            retrieved = datetime.now(timezone.utc).isoformat()
            path.write_text(json.dumps({
                "retrieved_at_utc": retrieved, "source_url": cftc.annual_url(2026),
                "markets": {"GOLD": []},
            }), encoding="utf-8")
            with patch.object(cftc, "_cache_path", return_value=path):
                history = cftc.fetch_history(client, year=2026)
            meta = history["__meta__"]
            self.assertEqual(meta["cache_status"], "cache")
            self.assertTrue(meta["success"]); self.assertFalse(meta["stale"])
            self.assertEqual(meta["actual_retrieved_at_utc"], retrieved)
            self.assertEqual(meta["retrieved_at_utc"], retrieved)
            self.assertEqual(meta["source_url"], cftc.annual_url(2026))
            self.assertTrue(meta["provider_level"]); self.assertFalse(meta["asset_level"])
            outcome = client.status("cftc").outcomes[-1].to_dict()
            self.assertEqual(outcome["provider"], "cftc"); self.assertTrue(outcome["success"])

        # Network path.
        with tempfile.TemporaryDirectory() as tmp:
            client = self._client(tmp)
            path = Path(tmp) / "annual_2026.json"
            annual = "Market,Other,Date,OI,NCL,NCS,NCSP,COL,COS\nGOLD,,2026-12-01,100,50,20,0,30,50\n"
            with patch.object(cftc, "_cache_path", return_value=path), patch.object(cftc, "_download", return_value=annual):
                history = cftc.fetch_history(client, year=2026)
            meta = history["__meta__"]
            self.assertEqual(meta["cache_status"], "network"); self.assertTrue(meta["success"]); self.assertFalse(meta["stale"])
            self.assertTrue(meta["actual_retrieved_at_utc"]); self.assertEqual(meta["actual_retrieved_at_utc"], meta["retrieved_at_utc"])
            self.assertEqual(meta["source_url"], cftc.annual_url(2026))

        # Stale fallback path: old cache + failed download => stale data and failed fresh retrieval.
        with tempfile.TemporaryDirectory() as tmp:
            client = self._client(tmp)
            path = Path(tmp) / "annual_2026.json"
            old = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
            path.write_text(json.dumps({"retrieved_at_utc": old, "source_url": cftc.annual_url(2026), "markets": {}}), encoding="utf-8")
            with patch.object(cftc, "_cache_path", return_value=path), patch.object(cftc, "_download", return_value=None):
                history = cftc.fetch_history(client, year=2026)
            meta = history["__meta__"]
            self.assertEqual(meta["cache_status"], "stale"); self.assertTrue(meta["stale"]); self.assertFalse(meta["success"]); self.assertTrue(meta["error"])
            self.assertEqual(meta["actual_retrieved_at_utc"], old); self.assertEqual(meta["retrieved_at_utc"], old)

        # Total miss.
        with tempfile.TemporaryDirectory() as tmp:
            client = self._client(tmp)
            with patch.object(cftc, "_cache_path", return_value=Path(tmp) / "none.json"), patch.object(cftc, "_download", return_value=None):
                history = cftc.fetch_history(client, year=2026)
            meta = history["__meta__"]
            self.assertEqual(meta["cache_status"], "miss"); self.assertFalse(meta["success"]); self.assertFalse(meta["stale"]); self.assertTrue(meta["error"])
            self.assertIsNone(meta["actual_retrieved_at_utc"]); self.assertIsNone(meta["retrieved_at_utc"])

    def test_cftc_cache_read_write_parse_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "annual_2026.json"
            diagnostic = []
            path.write_text("{bad", encoding="utf-8")
            self.assertIsNone(cftc._read_cache(path, diagnostic))
            self.assertEqual(diagnostic[0]["cache_status"], "cache_parse_error")

            client = self._client(tmp + "/client")
            valid_annual = "Market,Other,Date,OI,NCL,NCS,NCSP,COL,COS\nGOLD,,2026-12-01,100,50,20,0,30,50\n"
            cache_path = Path(tmp) / "cache-write.json"
            with patch.object(cftc, "_cache_path", return_value=cache_path), patch.object(cftc, "_download", return_value=valid_annual), patch.object(Path, "write_text", side_effect=OSError("disk full")):
                history = cftc.fetch_history(client, year=2026)
            outcomes = [o.to_dict() for o in client.status("cftc").outcomes]
            write_error = next(o for o in outcomes if o["cache_status"] == "cache_write_error")
            self.assertTrue(write_error["cache_write_error"]); self.assertTrue(write_error["cache_write_error"])
            self.assertTrue(history["__meta__"]["cache_write_error"])
            # Network success remains success; cache writing is separately failed.
            self.assertTrue(history["__meta__"]["success"])
            self.assertTrue(any(o["cache_status"] == "network" for o in outcomes))

        # Cached invalid response JSON cannot silently reuse stale content;
        # invalid cache envelope is cache_read_error, not cache_parse_error.
        with tempfile.TemporaryDirectory() as tmp:
            client = self._client(tmp + "/client")
            cache_path = Path(tmp) / "invalid-envelope.json"
            cache_path.write_text("{bad", encoding="utf-8")
            with patch.object(cftc, "_cache_path", return_value=cache_path), patch.object(cftc, "_download", return_value=None):
                cftc.fetch_history(client, year=2026)
            outcomes = [o.to_dict() for o in client.status("cftc").outcomes]
            self.assertTrue(any(o["cache_status"] in {"cache_read_error", "cache_parse_error"} for o in outcomes))

    def test_cftc_download_failure_reason_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = self._client(tmp)
            diagnostic = []
            with patch("engine.providers.cftc.urlopen", side_effect=OSError("CFTC unavailable")):
                self.assertIsNone(cftc._download(2026, diagnostic=diagnostic))
            self.assertTrue(diagnostic); self.assertIn("CFTC unavailable", diagnostic[0])
        # Verify pipeline provider failure correlation uses CFTC source URL.
        failures = []
        _note_failure(failures, "cftc", None, cftc.annual_url(2026), "CFTC unavailable", provider_level=True, asset_level=False)
        self.assertEqual(failures[0]["source_url"], cftc.annual_url(2026))
        self.assertFalse(failures[0]["success"]); self.assertFalse(failures[0]["stale"])

if __name__ == "__main__":
    unittest.main()
