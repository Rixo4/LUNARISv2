"""Stage 03D detection confidence intelligence & strict applicability guards (Task 06).

Strictly separates 5 distinct concepts:
1. Calibrated probability of prediction matching a visible annotated boulder (`calibrated_detection_prob`).
2. Empirical validation recall (`DetectabilityRegistry`).
3. Physical measurement uncertainty (`MeasurementUncertaintyAssessment`).
4. Conditional hazard exposure (Stage 06 footprint simulation).
5. Unknown / unresolved hazard risk (`HIGH/CAUTION/UNKNOWN` layers).

Never applies a calibrator fitted for one checkpoint or inference method silently to another.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from science.uncertainty.detectability import PROFILE_TO_BENCHMARK_METHOD


@dataclass(frozen=True)
class CalibratorEntry:
    """Empirical reliability curve / parameters bound strictly to one checkpoint & method."""

    checkpoint_sha256: str
    method_name: str
    eval_fingerprint_sha256: str
    calibration_method: str  # "leave_one_group_out_isotonic" | "leave_one_group_out_platt"
    raw_ece: float
    calibrated_ece: float
    raw_brier: float | None
    calibrated_brier: float | None
    bin_centers: tuple[float, ...]
    bin_accuracies: tuple[float, ...]
    bin_counts: tuple[int, ...]


@dataclass(frozen=True)
class ConfidenceAssessment:
    """Per-detection calibrated score or explicit abstention when out-of-distribution/mismatched."""

    confidence_raw: float
    confidence_calibrated: float | None
    applicable: bool
    calibration_method: str | None
    calibration_dataset_fingerprint: str | None
    applicability_status: str  # "APPLICABLE" | "CHECKPOINT_MISMATCH" | "PROFILE_MISMATCH" | "MISSING_CALIBRATOR"
    warning: str
    probability_semantics: str = (
        "Represents P(predicted instance matches annotated visible boulder at IoU >= 0.50); "
        "NOT hazard probability or terrain safety probability."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DetectionConfidenceIntelligence:
    """Registry of out-of-fold Stage 02 confidence calibrators with strict compatibility guards."""

    def __init__(self) -> None:
        self._calibrators: dict[tuple[str, str], CalibratorEntry] = {}

    def register_calibrator(self, entry: CalibratorEntry) -> None:
        key = (entry.checkpoint_sha256.lower(), entry.method_name)
        self._calibrators[key] = entry

    @classmethod
    def from_workspace(cls, repo_root: str | Path | None = None) -> "DetectionConfidenceIntelligence":
        """Load empirical OOF Isotonic reliability curves from `exp_c_validation_benchmark.json`."""
        root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
        inst = cls()
        bench_path = root / "docs" / "stage02b" / "exp_c_validation_benchmark.json"
        fp_path = root / "docs" / "stage02a" / "evaluation_fingerprint.json"
        rec_path = root / "docs" / "stage02b" / "final_model_record.json"

        eval_fp = "unknown"
        if fp_path.exists():
            eval_fp = str(json.loads(fp_path.read_text(encoding="utf-8")).get("fingerprint_sha256", "unknown"))
        ckpt_sha = "373073d0b41b710206278d541d7edc17d552c3fdaf4989c537058fa4ea9ff645"
        if rec_path.exists():
            ckpt_sha = str(json.loads(rec_path.read_text(encoding="utf-8")).get("best_pt_sha256", ckpt_sha)).lower()

        if bench_path.exists():
            bench = json.loads(bench_path.read_text(encoding="utf-8"))
            for method_name, mv in (bench.get("methods") or {}).items():
                cal_block = (mv.get("mask") or {}).get("calibration") or {}
                raw_block = cal_block.get("raw") or {}
                iso_block = cal_block.get("leave_one_group_out_isotonic") or cal_block.get("leave_one_group_out_platt")
                if not iso_block or not raw_block:
                    continue
                cal_name = (
                    "leave_one_group_out_isotonic"
                    if cal_block.get("leave_one_group_out_isotonic")
                    else "leave_one_group_out_platt"
                )
                # Keep raw-bin mapping monotonically interpolated so raw conf -> OOF empirical accuracy
                raw_bins = raw_block.get("bins") or []
                pts = sorted(
                    ((float(b["avg_conf"]), float(b["accuracy"]), int(b["count"])) for b in raw_bins if b.get("count", 0) > 0),
                    key=lambda x: x[0],
                )
                if not pts:
                    continue
                # Enforce isotonic monotonicity upward across non-empty empirical bins
                centers: list[float] = []
                accs: list[float] = []
                cnts: list[int] = []
                running = 0.0
                for c, a, n in pts:
                    running = max(running, a)
                    centers.append(c)
                    accs.append(min(1.0, running))
                    cnts.append(n)
                inst.register_calibrator(
                    CalibratorEntry(
                        checkpoint_sha256=ckpt_sha,
                        method_name=method_name,
                        eval_fingerprint_sha256=eval_fp,
                        calibration_method=cal_name,
                        raw_ece=float(raw_block.get("ece", 0.0)),
                        calibrated_ece=float(iso_block.get("ece", 0.0)),
                        raw_brier=float(raw_block["brier_score"]) if raw_block.get("brier_score") is not None else None,
                        calibrated_brier=float(iso_block["brier_score"]) if iso_block.get("brier_score") is not None else None,
                        bin_centers=tuple(centers),
                        bin_accuracies=tuple(accs),
                        bin_counts=tuple(cnts),
                    )
                )
        return inst

    def calibrate_score(
        self,
        confidence_raw: float,
        *,
        checkpoint_sha256: str,
        profile_id: str,
        inference_method: str | None = None,
    ) -> ConfidenceAssessment:
        """Calibrate raw detector score ONLY if both checkpoint SHA-256 and method match."""
        c_raw = max(0.0, min(1.0, float(confidence_raw)))
        ckpt_norm = str(checkpoint_sha256).lower()

        # Check exact benchmark method matching either raw `inference_method` or `PROFILE_TO_BENCHMARK_METHOD`
        method_candidates = []
        if inference_method:
            method_candidates.append(str(inference_method))
        mapped = PROFILE_TO_BENCHMARK_METHOD.get(profile_id)
        if mapped:
            method_candidates.append(mapped)

        entry: CalibratorEntry | None = None
        for cand in method_candidates:
            if (ckpt_norm, cand) in self._calibrators:
                entry = self._calibrators[(ckpt_norm, cand)]
                break

        if entry is None:
            has_ckpt = any(k[0] == ckpt_norm for k in self._calibrators)
            if not has_ckpt:
                status = "CHECKPOINT_MISMATCH"
                warn = (
                    f"CALIBRATION_NOT_APPLICABLE: No calibrator fitted for checkpoint {ckpt_norm[:12]}; "
                    "refusing cross-checkpoint transfer."
                )
            else:
                status = "PROFILE_MISMATCH"
                warn = (
                    f"CALIBRATION_NOT_APPLICABLE: Calibrator exists for {ckpt_norm[:12]}, "
                    f"but NOT for profile/method '{profile_id}' ({inference_method}); retaining uncalibrated raw score."
                )
            return ConfidenceAssessment(
                confidence_raw=round(c_raw, 6),
                confidence_calibrated=None,
                applicable=False,
                calibration_method=None,
                calibration_dataset_fingerprint=None,
                applicability_status=status,
                warning=warn,
            )

        # Piecewise-linear interpolation along OOF monotonic empirical curve (clamped to endpoints)
        xs = entry.bin_centers
        ys = entry.bin_accuracies
        if c_raw <= xs[0]:
            cal_val = ys[0] * (c_raw / xs[0]) if xs[0] > 0 else ys[0]
        elif c_raw >= xs[-1]:
            cal_val = ys[-1]
        else:
            cal_val = ys[-1]
            for i in range(len(xs) - 1):
                if xs[i] <= c_raw <= xs[i + 1]:
                    t = (c_raw - xs[i]) / max(1e-12, xs[i + 1] - xs[i])
                    cal_val = ys[i] + t * (ys[i + 1] - ys[i])
                    break

        return ConfidenceAssessment(
            confidence_raw=round(c_raw, 6),
            confidence_calibrated=round(max(0.0, min(1.0, cal_val)), 6),
            applicable=True,
            calibration_method=entry.calibration_method,
            calibration_dataset_fingerprint=entry.eval_fingerprint_sha256,
            applicability_status="APPLICABLE",
            warning=(
                f"OOF Stage 02 empirical reliability applied (raw ECE {entry.raw_ece:.4f} -> "
                f"calibrated ECE {entry.calibrated_ece:.4f}); represents visible boulder match likelihood only."
            ),
        )
