"""Cached, non-blocking multi-subsystem readiness probe with freshness metadata (Stage 04E Task 05)."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from backend.core.config import BackendSettings
from science.geospatial.geo_bridge import call_geo_bridge


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class CachedProbeSnapshot:
    checked_at_utc: str
    checked_monotonic: float
    geo_ok: bool
    geo_detail: str
    redis_ok: bool
    redis_detail: str
    probe_duration_ms: float


class ReadinessCacheService:
    """Maintains a thread-safe TTL cache of expensive dependency checks (.venv-geo & optional Redis).

    Warm `/ready` responses serve cached dependency status in < 5 ms while reporting exact timestamps
    and staleness flags, refreshing stale probes asynchronously in the background.
    """

    def __init__(self, *, settings: BackendSettings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._refresh_in_flight = False
        self._snapshot: CachedProbeSnapshot | None = None

    def invalidate(self) -> None:
        with self._lock:
            self._snapshot = None

    def _run_expensive_probes(self) -> CachedProbeSnapshot:
        t0 = time.perf_counter()
        try:
            resp = call_geo_bridge("env_info", {}, repo_root=self._settings.repo_root)
            geo_ok = bool(resp.ok)
            geo_detail = ".venv-geo rasterio/pyproj bridge reachable." if geo_ok else ".venv-geo bridge check failed."
        except Exception as exc:
            geo_ok = False
            geo_detail = f".venv-geo bridge unreachable: {type(exc).__name__}"

        if self._settings.queue_backend == "redis":
            from backend.infrastructure.queue_adapter import RedisRQQueueAdapter

            redis_probe = RedisRQQueueAdapter(
                redis_url=self._settings.redis_url,
                queue_name=self._settings.redis_queue_name,
            )
            redis_ok, redis_detail = redis_probe.is_available()
        else:
            redis_ok = False
            redis_detail = "Redis probe skipped in LOCAL_DEMO (queue_backend=local); optional cloud queue only."

        snap = CachedProbeSnapshot(
            checked_at_utc=_utc_now(),
            checked_monotonic=time.monotonic(),
            geo_ok=geo_ok,
            geo_detail=geo_detail,
            redis_ok=redis_ok,
            redis_detail=redis_detail,
            probe_duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
        with self._lock:
            self._snapshot = snap
        return snap

    def _trigger_async_refresh(self) -> None:
        with self._lock:
            if self._refresh_in_flight:
                return
            self._refresh_in_flight = True

        def _bg() -> None:
            try:
                self._run_expensive_probes()
            finally:
                with self._lock:
                    self._refresh_in_flight = False

        threading.Thread(target=_bg, daemon=True, name="lunaris-readiness-refresh").start()

    def warm_up_async(self) -> None:
        """Optionally prime cache right after server boot without blocking HTTP startup."""
        with self._lock:
            has_snap = self._snapshot is not None
        if not has_snap:
            self._trigger_async_refresh()

    def get_probe_snapshot(self, *, force_refresh: bool = False) -> tuple[CachedProbeSnapshot, dict[str, Any]]:
        """Return `(snapshot, freshness_meta)`. Refreshes synchronously only when empty or forced."""
        ttl = max(1.0, float(self._settings.readiness_cache_ttl_sec))
        with self._lock:
            snap = self._snapshot

        if force_refresh or snap is None:
            fresh = self._run_expensive_probes()
            return fresh, {
                "cache_hit": False,
                "checked_at_utc": fresh.checked_at_utc,
                "cache_age_sec": 0.0,
                "ttl_sec": ttl,
                "stale": False,
                "last_probe_duration_ms": fresh.probe_duration_ms,
            }

        age = max(0.0, time.monotonic() - snap.checked_monotonic)
        is_stale = age > ttl
        if is_stale:
            self._trigger_async_refresh()

        return snap, {
            "cache_hit": True,
            "checked_at_utc": snap.checked_at_utc,
            "cache_age_sec": round(age, 3),
            "ttl_sec": ttl,
            "stale": is_stale,
            "last_probe_duration_ms": snap.probe_duration_ms,
        }

