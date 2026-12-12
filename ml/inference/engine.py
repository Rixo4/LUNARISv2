"""Checkpoint-agnostic production inference interface with configurable scan profiles.

Preserves EXP-C as the verified fallback checkpoint while allowing downstream
stages (Stage 03+) to substitute any future trained segmentation checkpoint (e.g.
E01, E02, E04, E05, E08) without redesigning callers.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ml.inference.tiled_inference import (
    deduplicate_detections,
    predict_adaptive_multiscale,
    predict_overlapping_tiled,
    predict_sahi,
    predict_standard_yolo,
)
from ml.training.experiment_runner import apply_head_max_det
from ml.utils.env import get_repo_root

DEFAULT_FALLBACK_CHECKPOINT = Path(
    "runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt"
)


@dataclass(frozen=True)
class InferenceProfile:
    """Named operational inference profile with explicit tuning & optimization status."""

    profile_id: str
    display_name: str
    method: str
    conf: float
    iou: float
    max_det: int
    imgsz: int = 512
    tile_size: int = 512
    tile_sizes: tuple[int, ...] = (512, 256)
    overlap_ratio: float = 0.25
    enable_u09_refinement: bool = False
    dedup_iou_threshold: float = 0.45
    dedup_containment_threshold: float = 0.65
    scientifically_optimized: bool = False
    optimization_note: str = (
        "Baseline operating profile benchmarked on EXP-C val (44 tiles); "
        "not yet declared globally optimal pending G1 comparator & high-res GPU runs."
    )


INFERENCE_PROFILES: dict[str, InferenceProfile] = {
    "quick_scan": InferenceProfile(
        profile_id="quick_scan",
        display_name="Quick Scan",
        method="standard_yolo",
        conf=0.20,
        iou=0.45,
        max_det=1000,
        imgsz=512,
    ),
    "precision_scan": InferenceProfile(
        profile_id="precision_scan",
        display_name="Precision Scan",
        method="adaptive_multiscale",
        conf=0.35,
        iou=0.45,
        max_det=1000,
        tile_sizes=(512, 256),
        overlap_ratio=0.25,
        enable_u09_refinement=True,
    ),
    "regional_scan": InferenceProfile(
        profile_id="regional_scan",
        display_name="Regional Scan",
        method="overlapping_tiled_native",
        conf=0.25,
        iou=0.45,
        max_det=1000,
        tile_size=512,
        overlap_ratio=0.25,
    ),
}


def get_inference_profile(profile_name: str) -> InferenceProfile:
    """Resolve profile by canonical ID or display label ('Quick Scan', etc.)."""
    key = profile_name.strip().lower().replace(" ", "_").replace("-", "_")
    if key not in INFERENCE_PROFILES:
        raise ValueError(f"Unknown inference profile '{profile_name}'. Expected one of {sorted(INFERENCE_PROFILES)}")
    return INFERENCE_PROFILES[key]


class LunarBoulderDetector:
    """Checkpoint-agnostic lunar boulder instance segmentation engine."""

    def __init__(
        self,
        checkpoint_path: Path | str | None = None,
        *,
        device: str = "cpu",
        max_det: int = 1000,
        model_id: str | None = None,
        repo_root: Path | None = None,
    ) -> None:
        self.repo_root = (repo_root or get_repo_root()).resolve()
        ckpt = Path(checkpoint_path) if checkpoint_path else (self.repo_root / DEFAULT_FALLBACK_CHECKPOINT)
        if not ckpt.is_absolute():
            ckpt = (self.repo_root / ckpt).resolve()
        if not ckpt.is_file():
            raise FileNotFoundError(f"Detector checkpoint not found: {ckpt}")
        self.checkpoint_path = ckpt
        self.checkpoint_sha256 = self._sha256(ckpt)
        self.device = device
        self.max_det = int(max_det)
        self.model_id = model_id or (
            "lunaris-v3-exp-c-yolo26s-seg" if ckpt.name == "best.pt" and "EXP-C" in str(ckpt) else ckpt.stem
        )
        self._model: Any = None
        self._head_update: dict[str, Any] | None = None

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def load(self) -> Any:
        """Lazy-load model checkpoint and enforce dense-scene max_det limit."""
        if self._model is None:
            from ultralytics import YOLO

            model = YOLO(str(self.checkpoint_path), task="segment")
            self._head_update = apply_head_max_det(model, self.max_det)
            self._model = model
        return self._model

    def predict(
        self,
        image: np.ndarray,
        *,
        profile: str = "quick_scan",
        gsd_m_per_px: float | None = None,
        conf: float | None = None,
        iou: float | None = None,
        tile_size: int | None = None,
        overlap_ratio: float | None = None,
        dedup_iou_threshold: float | None = None,
        dedup_containment_threshold: float | None = None,
    ) -> dict[str, Any]:
        """Run detection using a named profile without exposing framework internals."""
        spec = get_inference_profile(profile)
        model = self.load()
        eff_conf = float(conf if conf is not None else spec.conf)
        eff_iou = float(iou if iou is not None else spec.iou)
        eff_overlap = float(overlap_ratio if overlap_ratio is not None else spec.overlap_ratio)
        eff_max_det = max(self.max_det, int(spec.max_det))

        t0 = time.perf_counter()
        if spec.method == "standard_yolo":
            out = predict_standard_yolo(
                model,
                image,
                conf=eff_conf,
                iou=eff_iou,
                imgsz=spec.imgsz,
                max_det=eff_max_det,
                device=self.device,
                gsd_m_per_px=gsd_m_per_px,
            )
        elif spec.method == "overlapping_tiled_native":
            out = predict_overlapping_tiled(
                model,
                image,
                tile_size=int(tile_size or spec.tile_size),
                overlap_ratio=eff_overlap,
                conf=eff_conf,
                iou=eff_iou,
                max_det=eff_max_det,
                device=self.device,
                gsd_m_per_px=gsd_m_per_px,
            )
        elif spec.method == "adaptive_multiscale":
            out = predict_adaptive_multiscale(
                model,
                image,
                tile_sizes=spec.tile_sizes,
                overlap_ratio=eff_overlap,
                conf=eff_conf,
                iou=eff_iou,
                max_det=eff_max_det,
                device=self.device,
                gsd_m_per_px=gsd_m_per_px,
                enable_u09_refinement=spec.enable_u09_refinement,
            )
        elif spec.method == "sahi":
            out = predict_sahi(
                str(self.checkpoint_path),
                image,
                tile_size=int(tile_size or spec.tile_size),
                overlap_ratio=eff_overlap,
                conf=eff_conf,
                device=self.device,
                gsd_m_per_px=gsd_m_per_px,
            )
        else:
            raise ValueError(f"Unsupported method '{spec.method}' in profile '{spec.profile_id}'")

        # Optional caller-specified duplicate suppression pass when stricter thresholds requested
        if dedup_iou_threshold is not None or dedup_containment_threshold is not None:
            kept, dedup_stats = deduplicate_detections(
                out["detections"],
                iou_threshold=float(dedup_iou_threshold or spec.dedup_iou_threshold),
                containment_threshold=float(dedup_containment_threshold or spec.dedup_containment_threshold),
            )
            out["detections"] = kept
            out["dedup_stats"] = dedup_stats

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        # Keep raw model confidence explicitly labeled as detection confidence (never hazard probability)
        for det in out["detections"]:
            det.setdefault("detection_confidence_raw", det.get("confidence"))

        return {
            "model_id": self.model_id,
            "checkpoint_path": str(self.checkpoint_path.as_posix()),
            "checkpoint_sha256": self.checkpoint_sha256,
            "head_max_det": self._head_update,
            "profile": asdict(spec),
            "scientifically_optimized": spec.scientifically_optimized,
            "latency_ms": latency_ms,
            "method": out["method"],
            "detections": out["detections"],
            "dedup_stats": out["dedup_stats"],
            "warnings": (
                ["Confidence scores are uncalibrated model scores, separate from physical hazard probability."]
                if out["detections"]
                else []
            ),
        }
