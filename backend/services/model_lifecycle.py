"""Model Lifecycle, Bounded LRU Cache, Integrity Verification & Calibration Guard (Stage 04E Task 07-08)."""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.core.config import BackendSettings
from ml.inference.engine import LunarBoulderDetector


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _select_device(requested: str | None = None) -> str:
    if requested and requested != "auto":
        return requested
    try:
        import torch  # type: ignore

        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


@dataclass
class ManagedDetectorSlot:
    model_id: str
    checkpoint_path: Path
    checkpoint_sha256: str
    device: str
    detector: LunarBoulderDetector
    loaded_utc: str
    last_used_monotonic: float
    inference_runs: int = 0


class ModelLifecycleManager:
    """Thread-safe lazy loader & bounded LRU cache of verified detector checkpoints."""

    def __init__(self, *, settings: BackendSettings, max_cached: int | None = None) -> None:
        self._settings = settings
        self._capacity = max(1, int(max_cached if max_cached is not None else settings.model_cache_capacity))
        self._lock = threading.RLock()
        self._slots: OrderedDict[str, ManagedDetectorSlot] = OrderedDict()
        self._load_count = 0
        self._eviction_count = 0

    @staticmethod
    def verify_checkpoint_sha256(path: Path, expected_sha256: str | None) -> str:
        if not path.is_file():
            raise FileNotFoundError(f"Model checkpoint missing: {path.name}")
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        actual = h.hexdigest().lower()
        if expected_sha256 and actual != expected_sha256.lower():
            raise ValueError(
                f"Checkpoint SHA-256 mismatch for '{path.name}': expected {expected_sha256[:12]}..., got {actual[:12]}..."
            )
        return actual

    def acquire_detector(
        self,
        *,
        model_id: str,
        checkpoint_path: Path,
        expected_sha256: str | None = None,
        device: str = "auto",
        eager_load_weights: bool = False,
    ) -> ManagedDetectorSlot:
        """Verify checkpoint digest and return a bounded-LRU cached detector instance."""
        resolved_device = _select_device(device)
        actual_sha = self.verify_checkpoint_sha256(checkpoint_path, expected_sha256)
        cache_key = f"{model_id}:{actual_sha}:{resolved_device}"

        with self._lock:
            slot = self._slots.get(cache_key)
            if slot is not None:
                self._slots.move_to_end(cache_key)
                slot.last_used_monotonic = time.monotonic()
                if eager_load_weights:
                    slot.detector.load()
                return slot

            while len(self._slots) >= self._capacity:
                _, evicted = self._slots.popitem(last=False)
                evicted.detector._model = None
                self._eviction_count += 1

            detector = LunarBoulderDetector(
                checkpoint_path=checkpoint_path,
                device=resolved_device,
                model_id=model_id,
                repo_root=self._settings.repo_root,
            )
            if eager_load_weights:
                detector.load()
            slot = ManagedDetectorSlot(
                model_id=model_id,
                checkpoint_path=checkpoint_path,
                checkpoint_sha256=actual_sha,
                device=resolved_device,
                detector=detector,
                loaded_utc=_utc_now(),
                last_used_monotonic=time.monotonic(),
            )
            self._slots[cache_key] = slot
            self._load_count += 1
            return slot

    def record_inference_run(self, model_id: str, checkpoint_sha256: str, device: str = "auto") -> None:
        resolved_device = _select_device(device)
        cache_key = f"{model_id}:{checkpoint_sha256.lower()}:{resolved_device}"
        with self._lock:
            slot = self._slots.get(cache_key)
            if slot is not None:
                slot.inference_runs += 1
                slot.last_used_monotonic = time.monotonic()

    def unload_model(self, model_id: str) -> int:
        with self._lock:
            to_remove = [k for k, v in self._slots.items() if v.model_id == model_id]
            for k in to_remove:
                slot = self._slots.pop(k)
                slot.detector._model = None
                self._eviction_count += 1
            return len(to_remove)

    def assert_calibration_compatible(
        self,
        *,
        calibrator_checkpoint_sha256: str,
        calibrator_profile_id: str,
        target_checkpoint_sha256: str,
        target_profile_id: str,
    ) -> None:
        """Prevent confidence calibrator fitted on one checkpoint/profile from being applied to another."""
        if calibrator_checkpoint_sha256.lower() != target_checkpoint_sha256.lower():
            raise ValueError(
                f"Calibration isolation violation: calibrator checkpoint {calibrator_checkpoint_sha256[:12]} "
                f"does not match active checkpoint {target_checkpoint_sha256[:12]}."
            )
        if calibrator_profile_id != target_profile_id:
            raise ValueError(
                f"Calibration isolation violation: calibrator profile '{calibrator_profile_id}' "
                f"does not match active profile '{target_profile_id}'."
            )

    def status_summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "cache_capacity": self._capacity,
                "active_slot_count": len(self._slots),
                "total_loads": self._load_count,
                "total_evictions": self._eviction_count,
                "loaded_models": [
                    {
                        "model_id": s.model_id,
                        "checkpoint_sha256": s.checkpoint_sha256,
                        "device": s.device,
                        "weights_initialized": s.detector._model is not None,
                        "loaded_utc": s.loaded_utc,
                        "inference_runs": s.inference_runs,
                    }
                    for s in self._slots.values()
                ],
            }

