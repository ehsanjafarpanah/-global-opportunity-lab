"""Caching, rate-limited HTTP client (standard library only).

Design rules:
- Cache every successful response on disk with its retrieval timestamp.
- If the network fails, a stale cache may be returned and marked stale.
- Never cache credentials; none are used by the free providers here.
- Respect a conservative minimum interval per host.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from ..config import CACHE_DIR, MIN_INTERVAL, USER_AGENT


class ProviderError(RuntimeError):
    """A provider could not be used and no acceptable cache existed."""


@dataclass
class CacheResult:
    provider: str
    url: str
    retrieved_at_utc: str
    status_code: Optional[int]
    text: str
    from_cache: bool = False
    stale: bool = False
    error: str = ""
    content_type: str = ""
    source_url: Optional[str] = None
    actual_url: Optional[str] = None

    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except (TypeError, ValueError) as exc:
            # CachedClient attaches this read-only diagnostic callback. Direct
            # CacheResult construction remains backwards compatible.
            recorder = getattr(self, "_record_parse_error", None)
            if recorder is not None:
                recorder(exc)
            raise ProviderError(f"Invalid JSON from {self.url}: {exc}") from exc


@dataclass
class RequestOutcome:
    provider: str
    url: str
    source_url: str
    attempted: bool
    success: bool
    cache_status: str
    stale: bool
    error: str = ""
    actual_retrieved_at_utc: str = ""
    retrieved_at_utc: str = ""
    asset_id: Optional[str] = None
    provider_level: bool = True
    actual_url: Optional[str] = None
    related_asset_ids: list[str] = field(default_factory=list)
    asset_level: bool = False
    cache_read_error: str = ""
    cache_write_error: str = ""
    cache_parse_error: str = ""
    error_type: str = ""

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "url": self.url,
            "source_url": self.source_url,
            "attempted": self.attempted,
            "success": self.success,
            "cache_status": self.cache_status,
            "stale": self.stale,
            "error": self.error,
            "actual_retrieved_at_utc": self.actual_retrieved_at_utc,
            "retrieved_at_utc": self.retrieved_at_utc,
            "asset_id": self.asset_id,
            "provider_level": self.provider_level,
            "actual_url": self.actual_url,
            "related_asset_ids": list(self.related_asset_ids),
            "asset_level": self.asset_level,
            "cache_read_error": self.cache_read_error,
            "cache_write_error": self.cache_write_error,
            "cache_parse_error": self.cache_parse_error,
            "error_type": self.error_type,
        }


@dataclass
class ProviderStatus:
    provider: str
    calls: int = 0
    cache_hits: int = 0
    stale_fallbacks: int = 0
    errors: list[str] = field(default_factory=list)
    last_url: str = ""
    last_retrieved_at_utc: str = ""
    outcomes: list[RequestOutcome] = field(default_factory=list)

    def record(self, outcome: RequestOutcome) -> None:
        self.outcomes.append(outcome)

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "calls": self.calls,
            "cache_hits": self.cache_hits,
            "stale_fallbacks": self.stale_fallbacks,
            "errors": self.errors,  # no silent truncation
            "last_url": self.last_url,
            "last_retrieved_at_utc": self.last_retrieved_at_utc,
            "outcomes": [o.to_dict() for o in self.outcomes],
            "attempted_count": sum(1 for o in self.outcomes if o.attempted),
            "success_count": sum(1 for o in self.outcomes if o.success),
            "failure_count": sum(1 for o in self.outcomes if o.attempted and not o.success),
            "cache_count": sum(1 for o in self.outcomes if o.cache_status == "cache"),
            "stale_count": sum(1 for o in self.outcomes if o.stale),
            "cache_read_error_count": sum(1 for o in self.outcomes if o.cache_read_error or o.cache_status == "cache_read_error"),
            "cache_write_error_count": sum(1 for o in self.outcomes if o.cache_write_error or o.cache_status == "cache_write_error"),
            "cache_parse_error_count": sum(1 for o in self.outcomes if o.cache_parse_error or o.cache_status in {"cache_parse_error", "network_parse_error"}),
            "provider_level_count": sum(1 for o in self.outcomes if o.provider_level),
            "asset_level_count": sum(1 for o in self.outcomes if o.asset_level),
            "asset_ids": sorted({o.asset_id for o in self.outcomes if o.asset_id} | {aid for o in self.outcomes for aid in o.related_asset_ids}),
        }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(value: str) -> Optional[datetime]:
    try:
        if not isinstance(value, str):
            return None
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _cache_diagnostic(diagnostics: Optional[list[dict]], error: BaseException | str, cache_status: str = "cache_read_error") -> None:
    if diagnostics is None:
        return
    diagnostics.append({
        "cache_status": cache_status,
        "error": str(error),
        "error_type": type(error).__name__ if isinstance(error, BaseException) else "CacheError",
    })


class CachedClient:
    def __init__(self, cache_dir: Optional[Path] = None):
        self.cache_dir = Path(cache_dir or CACHE_DIR)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._last_request: dict[str, float] = {}
        self.statuses: dict[str, ProviderStatus] = {}

    def status(self, provider: str) -> ProviderStatus:
        if provider not in self.statuses:
            self.statuses[provider] = ProviderStatus(provider=provider)
        return self.statuses[provider]

    def _cache_path(self, provider: str, url: str, headers: dict[str, str]) -> Path:
        digest = hashlib.sha256(
            (url + "\n" + json.dumps(headers, sort_keys=True)).encode("utf-8")
        ).hexdigest()[:32]
        directory = self.cache_dir / provider
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{digest}.json"

    def _read_cache(self, path: Path, ttl: int, diagnostics: Optional[list[dict]] = None) -> Optional[CacheResult]:
        try:
            if not path.exists():
                return None
        except OSError as exc:
            _cache_diagnostic(diagnostics, exc, "cache_read_error")
            return None
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            _cache_diagnostic(diagnostics, exc, "cache_read_error")
            return None
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError) as exc:
            _cache_diagnostic(diagnostics, exc, "cache_parse_error")
            return None
        if not isinstance(payload, dict):
            _cache_diagnostic(diagnostics, "Cached payload is not an object", "cache_read_error")
            return None
        retrieved = _parse_iso(payload.get("retrieved_at_utc", ""))
        if retrieved is None:
            _cache_diagnostic(diagnostics, "Invalid or missing retrieved_at_utc in cache", "cache_read_error")
            return None
        age = (datetime.now(timezone.utc) - retrieved).total_seconds()
        if age > ttl:
            return None
        return CacheResult(
            provider=payload.get("provider", ""),
            url=payload.get("url", ""),
            retrieved_at_utc=payload.get("retrieved_at_utc", ""),
            status_code=payload.get("status_code"),
            text=payload.get("text", ""),
            from_cache=True,
            stale=False,
            content_type=payload.get("content_type", ""),
            source_url=payload.get("source_url") or payload.get("url") or None,
            actual_url=payload.get("actual_url"),
        )

    def _read_stale(self, path: Path, diagnostics: Optional[list[dict]] = None) -> Optional[CacheResult]:
        try:
            if not path.exists():
                return None
        except OSError as exc:
            _cache_diagnostic(diagnostics, exc, "cache_read_error")
            return None
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            _cache_diagnostic(diagnostics, exc, "cache_read_error")
            return None
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError) as exc:
            _cache_diagnostic(diagnostics, exc, "cache_parse_error")
            return None
        if not isinstance(payload, dict):
            _cache_diagnostic(diagnostics, "Cached payload is not an object", "cache_read_error")
            return None
        if _parse_iso(payload.get("retrieved_at_utc", "")) is None:
            _cache_diagnostic(diagnostics, "Invalid or missing retrieved_at_utc in cache", "cache_read_error")
            return None
        return CacheResult(
            provider=payload.get("provider", ""),
            url=payload.get("url", ""),
            retrieved_at_utc=payload.get("retrieved_at_utc", ""),
            status_code=payload.get("status_code"),
            text=payload.get("text", ""),
            from_cache=True,
            stale=True,
            content_type=payload.get("content_type", ""),
            source_url=payload.get("source_url") or payload.get("url") or None,
            actual_url=payload.get("actual_url"),
        )

    def _write_cache(self, path: Path, result: CacheResult, diagnostics: Optional[list[dict]] = None) -> bool:
        payload = {
            "provider": result.provider,
            "url": result.url,
            "source_url": result.source_url or result.url,
            "actual_url": result.actual_url,
            "retrieved_at_utc": result.retrieved_at_utc,
            "status_code": result.status_code,
            "content_type": result.content_type,
            "text": result.text,
        }
        try:
            serialized = json.dumps(payload)
            path.write_text(serialized, encoding="utf-8")
        except (OSError, ValueError, TypeError) as exc:
            _cache_diagnostic(diagnostics, exc, "cache_write_error")
            return False
        return True

    def _throttle(self, host: str) -> None:
        interval = MIN_INTERVAL.get(host, 0.5)
        last = self._last_request.get(host)
        if last is not None:
            remaining = interval - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request[host] = time.monotonic()

    def get(
        self,
        provider: str,
        url: str,
        *,
        ttl: int = 3600,
        headers: Optional[dict[str, str]] = None,
        timeout: int = 30,
        retries: int = 2,
        allow_stale: bool = True,
        asset_id: Optional[str] = None,
        related_asset_ids: Optional[list[str]] = None,
        provider_level: bool = True,
        asset_level: Optional[bool] = None,
    ) -> CacheResult:
        headers = dict(headers or {})
        headers.setdefault("User-Agent", USER_AGENT)
        headers.setdefault("Accept", "*/*")
        status = self.status(provider)
        path = self._cache_path(provider, url, headers)
        related = list(related_asset_ids or [])
        asset_level = (asset_id is not None) if asset_level is None else asset_level
        related_for_outcome = list(related)
        if asset_id and asset_id not in related_for_outcome:
            related_for_outcome.append(asset_id)

        def emit_cache_diagnostic(diagnostic: dict) -> None:
            kind = diagnostic.get("cache_status", "cache_read_error")
            message = diagnostic.get("error", "Cache diagnostic")
            extra = {}
            if kind == "cache_read_error":
                extra["cache_read_error"] = message
            elif kind == "cache_write_error":
                extra["cache_write_error"] = message
            elif kind == "cache_parse_error":
                extra["cache_parse_error"] = message
            elif kind == "network_parse_error":
                extra["cache_parse_error"] = message
            status.record(RequestOutcome(
                provider=provider, url=url, source_url=url, attempted=True,
                success=False, cache_status=kind, stale=False, error=message,
                actual_retrieved_at_utc="", retrieved_at_utc="", asset_id=asset_id,
                provider_level=provider_level, asset_level=asset_level,
                related_asset_ids=related_for_outcome,
                error_type=diagnostic.get("error_type", ""), **extra,
            ))
            status.errors.append(message)

        def attach_parse_recorder(result: CacheResult) -> CacheResult:
            def record_parse_error(exc: BaseException) -> None:
                message = f"Invalid JSON from {result.url}: {exc}"
                kind = "cache_parse_error" if result.from_cache else "network_parse_error"
                status.record(RequestOutcome(
                    provider=provider, url=url, source_url=url, attempted=True,
                    success=False, cache_status=kind, stale=result.stale, error=message,
                    actual_retrieved_at_utc=result.retrieved_at_utc,
                    retrieved_at_utc=result.retrieved_at_utc, asset_id=asset_id,
                    provider_level=provider_level, asset_level=asset_level,
                    related_asset_ids=related_for_outcome,
                    actual_url=result.actual_url,
                    cache_parse_error=message, error_type=type(exc).__name__,
                ))
                status.errors.append(message)
            result._record_parse_error = record_parse_error  # type: ignore[attr-defined]
            return result

        cache_diagnostics: list[dict] = []
        cached = self._read_cache(path, ttl, cache_diagnostics)
        for diagnostic in cache_diagnostics:
            emit_cache_diagnostic(diagnostic)
        if cached is not None:
            cached.source_url = cached.source_url or url
            status.cache_hits += 1
            status.last_url = url
            status.last_retrieved_at_utc = cached.retrieved_at_utc
            status.record(RequestOutcome(
                provider=provider, url=url, source_url=cached.source_url or url, attempted=True,
                success=True, cache_status="cache", stale=False, error="",
                actual_retrieved_at_utc=cached.retrieved_at_utc,
                retrieved_at_utc=cached.retrieved_at_utc, asset_id=asset_id,
                provider_level=provider_level, asset_level=asset_level,
                related_asset_ids=related_for_outcome, actual_url=cached.actual_url,
            ))
            return attach_parse_recorder(cached)

        host = urlparse(url).netloc.lower()
        last_error = ""
        for attempt in range(retries + 1):
            self._throttle(host)
            status.calls += 1
            request = Request(url, headers=headers)
            try:
                with urlopen(request, timeout=timeout) as response:
                    body = response.read()
                    text = body.decode("utf-8", errors="replace")
                    try:
                        actual_url = response.geturl()
                    except (AttributeError, ValueError):
                        actual_url = url
                    result = CacheResult(
                        provider=provider, url=url, retrieved_at_utc=_now_iso(),
                        status_code=response.status, text=text,
                        content_type=response.headers.get("Content-Type", ""),
                        source_url=url, actual_url=actual_url,
                    )
                    if response.status >= 400:
                        raise ProviderError(f"HTTP {response.status}: {url}")
                    cache_diagnostics = []
                    self._write_cache(path, result, cache_diagnostics)
                    for diagnostic in cache_diagnostics:
                        emit_cache_diagnostic(diagnostic)
                    cache_write_error = cache_diagnostics[0].get("error", "") if cache_diagnostics else ""
                    status.last_url = url
                    status.last_retrieved_at_utc = result.retrieved_at_utc
                    status.record(RequestOutcome(
                        provider=provider, url=url, source_url=url, attempted=True,
                        success=True, cache_status="network", stale=False, error="",
                        actual_retrieved_at_utc=result.retrieved_at_utc,
                        retrieved_at_utc=result.retrieved_at_utc, asset_id=asset_id,
                        provider_level=provider_level, asset_level=asset_level,
                        related_asset_ids=related_for_outcome, actual_url=actual_url,
                        cache_write_error=cache_write_error,
                    ))
                    return attach_parse_recorder(result)
            except HTTPError as exc:
                last_error = f"HTTP {exc.code}: {url}"
                status.errors.append(last_error)
                if exc.code in (400, 401, 403, 404, 410, 422, 451):
                    break
            except (URLError, TimeoutError, OSError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                status.errors.append(last_error)
            except ProviderError as exc:
                last_error = str(exc)
                status.errors.append(last_error)
                break
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))

        if allow_stale:
            cache_diagnostics = []
            stale = self._read_stale(path, cache_diagnostics)
            for diagnostic in cache_diagnostics:
                emit_cache_diagnostic(diagnostic)
            if stale is not None:
                status.stale_fallbacks += 1
                status.last_url = url
                status.last_retrieved_at_utc = stale.retrieved_at_utc
                status.record(RequestOutcome(
                    provider=provider, url=url, source_url=stale.source_url or url, attempted=True,
                    success=False, cache_status="stale", stale=True,
                    error=last_error, actual_retrieved_at_utc=stale.retrieved_at_utc,
                    retrieved_at_utc=stale.retrieved_at_utc, asset_id=asset_id,
                    provider_level=provider_level, asset_level=asset_level,
                    related_asset_ids=related_for_outcome, actual_url=stale.actual_url,
                ))
                return attach_parse_recorder(stale)

        error = last_error or f"Provider {provider} unavailable: {url}"
        status.errors.append(error)
        status.record(RequestOutcome(
            provider=provider, url=url, source_url=url, attempted=True,
            success=False, cache_status="miss", stale=False, error=error,
            actual_retrieved_at_utc="", retrieved_at_utc="", asset_id=asset_id,
            provider_level=provider_level, asset_level=asset_level,
            related_asset_ids=related_for_outcome, actual_url=None,
            error_type="ProviderError",
        ))
        raise ProviderError(error)
