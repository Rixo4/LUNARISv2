"""Lightweight thread-safe backend observability & metrics recorder (Stage 04E Task 12)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BackendMetricsCollector:
    """In-process telemetry for HTTP latency, job outcomes, caches & worker heartbeats."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_monotonic = time.monotonic()
        self._started_utc = _utc_now()
        self._counters: dict[str, int] = defaultdict(int)
        self._http_status_counts: dict[str, int] = defaultdict(int)
        self._timings_ms: dict[str, list[float]] = defaultdict(list)
        self._last_worker_heartbeat_utc: str | None = None
        self._last_worker_heartbeat_mono: float | None = None
        self._last_job_summary: dict[str, Any] | None = None

    def inc(self, metric: str, amount: int = 1) -> None:
        with self._lock:
            self._counters[metric] += int(amount)

    def observe_timing(self, metric: str, duration_ms: float) -> None:
        with self._lock:
            samples = self._timings_ms[metric]
            samples.append(round(float(duration_ms), 3))
            if len(samples) > 200:
                del samples[: len(samples) - 200]

    def record_http_request(self, *, method: str, path: str, status_code: int, duration_ms: float) -> None:
        with self._lock:
            self._counters["http_requests_total"] += 1
            if status_code >= 500:
                self._counters["http_5xx_total"] += 1
            elif status_code in (401, 403):
                self._counters["http_auth_denied_total"] += 1
            elif status_code == 429:
                self._counters["http_rate_limited_total"] += 1
            self._http_status_counts[str(status_code)] += 1
            samples = self._timings_ms["http_request_ms"]
            samples.append(round(float(duration_ms), 3))
            if len(samples) > 200:
                del samples[: len(samples) - 200]

    def record_worker_heartbeat(self, *, job_id: str | None = None, phase: str | None = None) -> None:
        with self._lock:
            self._last_worker_heartbeat_utc = _utc_now()
            self._last_worker_heartbeat_mono = time.monotonic()
            self._counters["worker_heartbeats_total"] += 1
            if job_id:
                self._last_job_summary = {"job_id": job_id, "phase": phase, "timestamp_utc": self._last_worker_heartbeat_utc}

    def snapshot(self, *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            timing_stats: dict[str, dict[str, float]] = {}
            for k, vals in self._timings_ms.items():
                if not vals:
                    continue
                s = sorted(vals)
                p95_idx = min(len(s) - 1, int(0.95 * len(s)))
                timing_stats[k] = {
                    "count": float(len(s)),
                    "avg_ms": round(sum(s) / len(s), 3),
                    "max_ms": round(s[-1], 3),
                    "p95_ms": round(s[p95_idx], 3),
                }
            hb_age = (
                round(time.monotonic() - self._last_worker_heartbeat_mono, 3)
                if self._last_worker_heartbeat_mono is not None
                else None
            )
            return {
                "started_utc": self._started_utc,
                "uptime_sec": round(time.monotonic() - self._started_monotonic, 2),
                "counters": dict(sorted(self._counters.items())),
                "http_status_counts": dict(sorted(self._http_status_counts.items())),
                "timings_ms": timing_stats,
                "worker_heartbeat": {
                    "last_heartbeat_utc": self._last_worker_heartbeat_utc,
                    "age_sec": hb_age,
                    "last_job": dict(self._last_job_summary) if self._last_job_summary else None,
                },
                **(extra or {}),
            }

