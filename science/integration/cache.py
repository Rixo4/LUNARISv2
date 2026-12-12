"""Unified dependency-aware cache, execution lifecycle states & cooperative cancellation (Task 08)."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Literal

ExecutionState = Literal[
    "PENDING",
    "RUNNING",
    "COMPLETED",
    "COMPLETED_WITH_LIMITATIONS",
    "FAILED",
    "CANCELLED",
    "STALE",
]


class CancelledExecutionError(RuntimeError):
    """Raised cleanly when cooperative `CancellationToken` triggers mid-execution."""


class CancellationToken:
    """Thread-safe cooperative cancellation token for long Stage 03 / future Stage 04 tasks."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._reason: str = "Cancelled by caller."

    def cancel(self, reason: str = "Cancelled by caller.") -> None:
        self._reason = reason
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str:
        return self._reason

    def check(self) -> None:
        if self._event.is_set():
            raise CancelledExecutionError(self._reason)


ProgressCallback = Callable[["ExecutionStatusRecord"], None]


@dataclass(frozen=True)
class ExecutionStatusRecord:
    """Observable execution lifecycle record for polling / progress UI / worker integration."""

    analysis_id: str
    state: ExecutionState
    current_step: str
    progress_fraction: float
    message: str
    completed_steps: tuple[str, ...] = ()
    stale_components: tuple[str, ...] = ()
    error: str | None = None
    updated_epoch_sec: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_dependency_key(parts: dict[str, Any]) -> str:
    """Hash dependency tuples into stable cache keys."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:24]


class UnifiedScienceCache:
    """In-memory dependency-aware cache keyed by source, checkpoint, profile, revision & configs."""

    def __init__(self) -> None:
        self._ai_detections: dict[str, Any] = {}
        self._baseline_measurements: dict[str, Any] = {}
        self._photometry: dict[str, Any] = {}
        self._population: dict[str, Any] = {}
        self._revision_stale_flags: dict[str, set[str]] = {}

    def clear(self) -> None:
        self._ai_detections.clear()
        self._baseline_measurements.clear()
        self._photometry.clear()
        self._population.clear()
        self._revision_stale_flags.clear()

    def get_ai(self, ai_key: str) -> Any | None:
        return self._ai_detections.get(ai_key)

    def put_ai(self, ai_key: str, value: Any) -> None:
        self._ai_detections[ai_key] = value

    def get_baseline(self, meas_key: str) -> Any | None:
        return self._baseline_measurements.get(meas_key)

    def put_baseline(self, meas_key: str, value: Any) -> None:
        self._baseline_measurements[meas_key] = value

    def get_photometry(self, phot_key: str) -> Any | None:
        return self._photometry.get(phot_key)

    def put_photometry(self, phot_key: str, value: Any) -> None:
        self._photometry[phot_key] = value

    def get_population(self, pop_key: str) -> Any | None:
        return self._population.get(pop_key)

    def put_population(self, pop_key: str, value: Any) -> None:
        self._population[pop_key] = value

    def mark_revision_stale(self, analysis_id: str, components: tuple[str, ...] | list[str]) -> None:
        self._revision_stale_flags.setdefault(analysis_id, set()).update(components)

    def get_stale_components(self, analysis_id: str) -> tuple[str, ...]:
        return tuple(sorted(self._revision_stale_flags.get(analysis_id, set())))

    def clear_stale_component(self, analysis_id: str, component: str) -> None:
        if analysis_id in self._revision_stale_flags:
            self._revision_stale_flags[analysis_id].discard(component)

    def stats(self) -> dict[str, int]:
        return {
            "ai_entries": len(self._ai_detections),
            "measurement_entries": len(self._baseline_measurements),
            "photometry_entries": len(self._photometry),
            "population_entries": len(self._population),
        }
