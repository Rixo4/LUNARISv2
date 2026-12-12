"""Versioned resolution-aware Stage 02 detectability registry and Wilson interval lookup (Task 04)."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ml.inference.measurement import PROVISIONAL_MIN_DETECTABLE_PX


def wilson_binomial_interval(tp: int, n: int, z: float = 1.96) -> tuple[float | None, float | None]:
    """Compute exact 95% Wilson score interval `(lo, hi)` for empirical recall `tp / n`."""
    if n <= 0:
        return None, None
    p = max(0.0, min(1.0, tp / n))
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def map_pixel_extent_to_band(px_extent: float) -> str:
    """Map nominal pixel diameter into Stage 02 benchmark size band keys."""
    if px_extent < 1.0:
        return "subpixel_lt_1px"
    if px_extent <= 3.0:
        return "1_to_3px"
    if px_extent <= 5.0:
        return "gt_3_to_5px"
    if px_extent <= 10.0:
        return "gt_5_to_10px"
    return "gt_10px"


def map_diameter_m_to_band(diam_m: float) -> str:
    """Map physical boulder diameter (m) into Stage 02 benchmark physical band keys."""
    if diam_m < 1.0:
        return "lt_1m"
    if diam_m <= 2.0:
        return "1_to_2m"
    if diam_m <= 4.0:
        return "2_to_4m"
    return "ge_4m"


# Map inference profile IDs cleanly to Stage 02 benchmark method names
PROFILE_TO_BENCHMARK_METHOD: dict[str, str] = {
    "quick_scan": "standard_yolo",
    "standard_yolo": "standard_yolo",
    "overlapping_tiled_256": "overlapping_tiled_256",
    "sahi_256": "sahi_256",
    "precision_scan": "adaptive_multiscale",
    "adaptive_multiscale": "adaptive_multiscale",
}


@dataclass(frozen=True)
class DetectabilityBandRecord:
    """Empirical Stage 02 recall evidence for one size band with Wilson interval."""

    band_key: str
    band_type: str  # "pixel_size" | "physical_diameter_m"
    gt_count: int
    tp: int
    empirical_recall: float | None
    wilson_ci_95: tuple[float | None, float | None]
    geographic_group_count: int
    sample_sufficient: bool
    status: str  # "EMPTY_BAND" | "INSUFFICIENT_SAMPLES" | "EMPIRICAL_VALIDATED" | "EMPIRICAL_BELOW_TARGET"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DetectabilityEvaluation:
    """Outcome of querying detectability for `(checkpoint, profile, gsd, mission_obstacle_m)`."""

    checkpoint_sha256: str
    profile_id: str
    benchmark_method: str | None
    eval_fingerprint_sha256: str | None
    source_gsd_m_per_px: float | None
    required_diameter_m: float
    nominal_pixel_extent: float | None
    provisional_5px_floor_m: float | None
    pixel_band: str | None
    physical_band: str
    pixel_band_evidence: DetectabilityBandRecord | None
    physical_band_evidence: DetectabilityBandRecord | None
    empirical_recall: float | None
    wilson_ci_95: tuple[float | None, float | None]
    geometry_supported: bool
    empirical_recall_supported: bool
    detectability_supported: bool
    detector_g1_optimized: bool
    reasons: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


class DetectabilityRegistry:
    """Versioned registry keyed by checkpoint hash, profile/method, eval fingerprint, and size bands."""

    def __init__(self, *, min_band_samples: int = 30, min_geo_groups: int = 3) -> None:
        self._min_band_samples = int(min_band_samples)
        self._min_geo_groups = int(min_geo_groups)
        self._entries: dict[tuple[str, str], dict[str, Any]] = {}

    def register_benchmark_entry(
        self,
        *,
        checkpoint_sha256: str,
        method_name: str,
        eval_fingerprint_sha256: str,
        operating_conf: float,
        geographic_group_count: int,
        scientifically_optimized: bool,
        pixel_bands: dict[str, dict[str, Any]],
        physical_bands: dict[str, dict[str, Any]],
        notes: str = "",
    ) -> None:
        """Register empirical stratified detection recall for a `(checkpoint_sha256, method_name)` pair."""
        key = (str(checkpoint_sha256).lower(), str(method_name))
        self._entries[key] = {
            "checkpoint_sha256": str(checkpoint_sha256).lower(),
            "method_name": str(method_name),
            "eval_fingerprint_sha256": str(eval_fingerprint_sha256),
            "operating_conf": float(operating_conf),
            "geographic_group_count": int(geographic_group_count),
            "scientifically_optimized": bool(scientifically_optimized),
            "pixel_bands": pixel_bands,
            "physical_bands": physical_bands,
            "notes": notes,
        }

    @classmethod
    def from_workspace(cls, repo_root: str | Path | None = None) -> "DetectabilityRegistry":
        """Load actual Stage 02 `EXP-C` validation benchmark (`shared_evaluation_v1/val`) cleanly."""
        root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
        reg = cls()
        bench_path = root / "docs" / "stage02b" / "exp_c_validation_benchmark.json"
        fp_path = root / "docs" / "stage02a" / "evaluation_fingerprint.json"
        rec_path = root / "docs" / "stage02b" / "final_model_record.json"

        eval_fp = None
        geo_groups = 3  # moon_crater0031, moon_crater0488, moon_crater0559 in shared_evaluation_v1/val
        if fp_path.exists():
            fp_data = json.loads(fp_path.read_text(encoding="utf-8"))
            eval_fp = fp_data.get("fingerprint_sha256")

        ckpt_sha = "373073d0b41b710206278d541d7edc17d552c3fdaf4989c537058fa4ea9ff645"
        if rec_path.exists():
            rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
            ckpt_sha = str(rec_data.get("best_pt_sha256", ckpt_sha)).lower()

        if bench_path.exists():
            bench = json.loads(bench_path.read_text(encoding="utf-8"))
            for method_name, mv in (bench.get("methods") or {}).items():
                mask_block = mv.get("mask") or {}
                strat = mask_block.get("stratified_at_op_conf") or {}
                op_conf = (mask_block.get("best_f1_point") or {}).get("conf", 0.25)
                reg.register_benchmark_entry(
                    checkpoint_sha256=ckpt_sha,
                    method_name=method_name,
                    eval_fingerprint_sha256=str(eval_fp or "unknown"),
                    operating_conf=float(op_conf),
                    geographic_group_count=geo_groups,
                    scientifically_optimized=False,  # EXP-C fallback has not passed G1
                    pixel_bands=strat.get("pixel_size_bands_bbox_max_dim") or {},
                    physical_bands=strat.get("physical_diameter_bands_eq_m") or {},
                    notes="Loaded empirically from docs/stage02b/exp_c_validation_benchmark.json (val split; G1 NOT PASSED).",
                )
        return reg

    def _build_band_record(
        self,
        raw: dict[str, Any] | None,
        *,
        band_key: str,
        band_type: str,
        geo_groups: int,
        min_required_recall: float,
    ) -> DetectabilityBandRecord:
        if not raw or int(raw.get("gt_count", 0)) == 0:
            return DetectabilityBandRecord(
                band_key=band_key,
                band_type=band_type,
                gt_count=0,
                tp=0,
                empirical_recall=None,
                wilson_ci_95=(None, None),
                geographic_group_count=geo_groups,
                sample_sufficient=False,
                status="EMPTY_BAND",
            )
        gt = int(raw["gt_count"])
        tp = int(raw.get("tp", 0))
        rec_val = raw.get("recall")
        recall = float(rec_val) if rec_val is not None else float(tp / gt)
        if not (0.0 <= recall <= 1.0):
            raise ValueError(f"Invalid empirical recall {recall} in band {band_key}")
        ci = wilson_binomial_interval(tp, gt)
        sufficient = gt >= self._min_band_samples and geo_groups >= self._min_geo_groups
        if not sufficient:
            status = "INSUFFICIENT_SAMPLES"
        elif recall >= min_required_recall:
            status = "EMPIRICAL_VALIDATED"
        else:
            status = "EMPIRICAL_BELOW_TARGET"
        return DetectabilityBandRecord(
            band_key=band_key,
            band_type=band_type,
            gt_count=gt,
            tp=tp,
            empirical_recall=round(recall, 4),
            wilson_ci_95=ci,
            geographic_group_count=geo_groups,
            sample_sufficient=sufficient,
            status=status,
        )

    def evaluate(
        self,
        *,
        checkpoint_sha256: str,
        profile_id: str,
        source_gsd_m_per_px: float | None,
        required_diameter_m: float,
        min_required_recall: float = 0.90,
        min_detectable_px: float = PROVISIONAL_MIN_DETECTABLE_PX,
        detector_g1_optimized: bool = False,
        require_g1_validation: bool = True,
    ) -> DetectabilityEvaluation:
        """Evaluate empirical + geometric detectability without extrapolating missing bands."""
        if not math.isfinite(required_diameter_m) or required_diameter_m <= 0:
            raise ValueError(f"Invalid required_diameter_m: {required_diameter_m}")
        if not (0.0 <= min_required_recall <= 1.0):
            raise ValueError(f"Invalid min_required_recall: {min_required_recall}")

        reasons: list[str] = []
        phys_band = map_diameter_m_to_band(required_diameter_m)

        if source_gsd_m_per_px is None or not math.isfinite(source_gsd_m_per_px) or source_gsd_m_per_px <= 0:
            nom_px = None
            floor_m = None
            px_band = None
            geom_ok = False
            reasons.append("UNSUPPORTED_RESOLUTION: Missing/invalid source imagery GSD.")
        else:
            nom_px = round(float(required_diameter_m / source_gsd_m_per_px), 4)
            floor_m = round(float(min_detectable_px * source_gsd_m_per_px), 4)
            px_band = map_pixel_extent_to_band(nom_px)
            if nom_px < 1.0:
                geom_ok = False
                reasons.append(
                    f"UNSUPPORTED_RESOLUTION: Required {required_diameter_m:.2f} m obstacle spans only {nom_px:.2f} px (< 1 px subpixel) at {source_gsd_m_per_px:.2f} m/px."
                )
            elif nom_px < min_detectable_px:
                geom_ok = False
                reasons.append(
                    f"UNSUPPORTED_OBJECT_SIZE: Required {required_diameter_m:.2f} m obstacle spans {nom_px:.2f} px, below provisional {min_detectable_px:.0f} px ({floor_m:.2f} m) floor."
                )
            else:
                geom_ok = True

        bench_method = PROFILE_TO_BENCHMARK_METHOD.get(profile_id)
        entry = self._entries.get((str(checkpoint_sha256).lower(), str(bench_method))) if bench_method else None

        px_rec: DetectabilityBandRecord | None = None
        phys_rec: DetectabilityBandRecord | None = None
        emp_recall: float | None = None
        ci_95: tuple[float | None, float | None] = (None, None)
        eval_fp: str | None = None

        if entry is None:
            emp_ok = False
            reasons.append(
                f"INSUFFICIENT_EVALUATION_SAMPLES: No Stage 02 validation detectability record for checkpoint {checkpoint_sha256[:10]} + profile '{profile_id}'."
            )
        else:
            eval_fp = entry["eval_fingerprint_sha256"]
            geo_groups = entry["geographic_group_count"]
            if px_band is not None:
                px_rec = self._build_band_record(
                    entry["pixel_bands"].get(px_band),
                    band_key=px_band,
                    band_type="pixel_size",
                    geo_groups=geo_groups,
                    min_required_recall=min_required_recall,
                )
            phys_rec = self._build_band_record(
                entry["physical_bands"].get(phys_band),
                band_key=phys_band,
                band_type="physical_diameter_m",
                geo_groups=geo_groups,
                min_required_recall=min_required_recall,
            )

            # Use conservative empirical band recall (must have non-empty validated pixel band)
            if px_rec is None or px_rec.empirical_recall is None:
                emp_ok = False
                reasons.append(
                    f"INSUFFICIENT_EVALUATION_SAMPLES: Validation dataset contains 0 GT boulders in pixel band '{px_band}' (no extrapolation allowed)."
                )
            else:
                emp_recall = px_rec.empirical_recall
                ci_95 = px_rec.wilson_ci_95
                if not px_rec.sample_sufficient:
                    emp_ok = False
                    reasons.append(
                        f"INSUFFICIENT_EVALUATION_SAMPLES: Only {px_rec.gt_count} GT samples across {geo_groups} geo groups in '{px_band}'."
                    )
                elif emp_recall < min_required_recall:
                    emp_ok = False
                    reasons.append(
                        f"DETECTION_RECALL_INSUFFICIENT: Empirical mask recall {emp_recall:.4f} (95% CI {ci_95}) < required {min_required_recall:.2f} in band '{px_band}'."
                    )
                else:
                    emp_ok = True

        if require_g1_validation and not detector_g1_optimized:
            reasons.append("MODEL_VALIDATION_PENDING: Stage 02 Gate G1 has not passed (`scientifically_optimized=False`).")
            overall_ok = False
        else:
            overall_ok = bool(geom_ok and emp_ok)

        return DetectabilityEvaluation(
            checkpoint_sha256=checkpoint_sha256,
            profile_id=profile_id,
            benchmark_method=bench_method,
            eval_fingerprint_sha256=eval_fp,
            source_gsd_m_per_px=source_gsd_m_per_px,
            required_diameter_m=float(required_diameter_m),
            nominal_pixel_extent=nom_px,
            provisional_5px_floor_m=floor_m,
            pixel_band=px_band,
            physical_band=phys_band,
            pixel_band_evidence=px_rec,
            physical_band_evidence=phys_rec,
            empirical_recall=emp_recall,
            wilson_ci_95=ci_95,
            geometry_supported=geom_ok,
            empirical_recall_supported=emp_ok,
            detectability_supported=overall_ok,
            detector_g1_optimized=detector_g1_optimized,
            reasons=tuple(reasons),
            explanation=" | ".join(reasons) if reasons else f"Supported: {px_band} empirical recall {emp_recall:.4f} >= {min_required_recall:.2f}.",
        )
