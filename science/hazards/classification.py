"""Dynamic 4-class lunar hazard classification & resolution-aware safeguards (Tasks 08 & 09)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.hazards.clearance import ClearanceAnalysisResult
from science.hazards.density import MovingWindowDensityResult
from science.hazards.explanations import (
    HAZARD_CLASS_CODES,
    REASON_FLAG_BITS,
    count_reason_codes,
)
from science.hazards.grid import MetricAnalysisGrid
from science.hazards.obstacle_size import ObstacleSizeIntensityResult
from science.hazards.terrain import TerrainEvidenceResult
from science.hazards.thresholds import HazardThresholdConfig


@dataclass(frozen=True)
class DetectabilitySafeguardStatus:
    """Result of evaluating whether imagery GSD & Stage 02 validation allow LOW_MAPPED_HAZARD."""

    low_hazard_supported: bool
    provisional_detectable_floor_m: float | None
    mission_critical_diameter_m: float
    detector_g1_optimized: bool
    reasons: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class HazardClassificationResult:
    """Outputs of dynamic threshold classification (classes, reason flags, areas, safeguard status)."""

    hazard_class_grid: np.ndarray  # uint8 (H, W): 0=LOW, 1=CAUTION, 2=HIGH, 3=UNKNOWN
    reason_flags_grid: np.ndarray  # uint32 (H, W)
    detectability_safeguard: DetectabilitySafeguardStatus
    threshold_config: HazardThresholdConfig
    area_stats: dict[str, Any]
    reason_counts: dict[str, int]
    runtime_ms: float
    caveat: str = (
        "Provisional hazard map conditioned on available mapped evidence and editable simulation thresholds; "
        "NOT an independently validated landing-safety certification."
    )


def evaluate_detectability_safeguard(
    *,
    native_imagery_gsd_m: float | None,
    detector_scientifically_optimized: bool,
    config: HazardThresholdConfig,
) -> DetectabilitySafeguardStatus:
    """Determine if absent hard hazards can scientifically support `LOW_MAPPED_HAZARD`.

    Safeguards (Task 09):
    1. If `config.require_g1_validated_detector` and Stage 02 `scientifically_optimized` is False
       (e.g. EXP-C fallback before G1 passes), `LOW_MAPPED_HAZARD` is blocked (`UNKNOWN`).
    2. If `native_imagery_gsd_m` is missing or `min_detectable_px * gsd > mission_critical_diameter_m`
       (e.g. `5 * 0.6 = 3.0 m > 2.0 m`), mission-critical hazards are below the provisional floor -> `UNKNOWN`.
    """
    reasons: list[str] = []
    if native_imagery_gsd_m is None or native_imagery_gsd_m <= 0:
        floor_m = None
        reasons.append("Missing source GSD: cannot establish physical detectability band.")
    else:
        floor_m = round(float(config.min_detectable_px * native_imagery_gsd_m), 4)
        if floor_m > config.mission_critical_diameter_m + 1e-9:
            reasons.append(
                f"Provisional {config.min_detectable_px:.0f} px detectability floor ({floor_m:.2f} m) "
                f"exceeds mission-critical threshold ({config.mission_critical_diameter_m:.2f} m)."
            )

    if config.require_g1_validated_detector and not detector_scientifically_optimized:
        reasons.append(
            "Stage 02 detector has not passed Gate G1 (`scientifically_optimized=False`); "
            "absence of mapped boulders cannot verify safe terrain."
        )

    supported = len(reasons) == 0
    summary = (
        "Detectability and G1 validation support LOW_MAPPED_HAZARD where all criteria pass."
        if supported
        else " | ".join(reasons)
    )
    return DetectabilitySafeguardStatus(
        low_hazard_supported=supported,
        provisional_detectable_floor_m=floor_m,
        mission_critical_diameter_m=config.mission_critical_diameter_m,
        detector_g1_optimized=detector_scientifically_optimized,
        reasons=tuple(reasons),
        summary=summary,
    )


def classify_dynamic_hazard(
    *,
    grid: MetricAnalysisGrid,
    density: MovingWindowDensityResult,
    obstacle_size: ObstacleSizeIntensityResult,
    clearance: ClearanceAnalysisResult,
    terrain: TerrainEvidenceResult,
    config: HazardThresholdConfig,
    detector_scientifically_optimized: bool,
) -> HazardClassificationResult:
    """Apply strict precedence rules + equality boundaries + safeguards to cached evidence layers."""
    t0 = time.perf_counter()
    h, w = grid.height, grid.width
    codes = np.full((h, w), HAZARD_CLASS_CODES["UNKNOWN"], dtype=np.uint8)
    flags = np.zeros((h, w), dtype=np.uint32)

    safeguard = evaluate_detectability_safeguard(
        native_imagery_gsd_m=grid.native_imagery_gsd_m,
        detector_scientifically_optimized=detector_scientifically_optimized,
        config=config,
    )

    diam = (
        obstacle_size.window_max_feret_m
        if config.diameter_metric == "feret_max_m"
        else obstacle_size.window_max_equiv_diameter_m
    )
    diam_unmasked = (
        obstacle_size.observed_window_max_feret_m
        if config.diameter_metric == "feret_max_m"
        else obstacle_size.observed_window_max_equiv_m
    )
    diam_upper = obstacle_size.window_max_diameter_plus_uncertainty_m
    dens = density.density_per_100m2
    slope = terrain.slope_deg
    clr = clearance.available_clearance_m

    diam_valid = np.isfinite(diam)
    diam_obs_valid = np.isfinite(diam_unmasked)
    dens_valid = np.isfinite(dens)
    slope_valid = np.isfinite(slope)
    clr_valid = np.isfinite(clr)
    cov_ok = density.coverage_sufficient_mask
    obs_ok = grid.observed_mask

    # Track quality & missing-evidence flags everywhere cleanly (preserved independently for all classes)
    flags[~obs_ok] |= np.uint32(REASON_FLAG_BITS["OUTSIDE_OBSERVED_AREA"])
    flags[obs_ok & (~cov_ok)] |= np.uint32(REASON_FLAG_BITS["INSUFFICIENT_COVERAGE"])
    flags[obs_ok & cov_ok & diam_valid & (diam <= 0.0)] |= np.uint32(REASON_FLAG_BITS["NO_MAPPED_BOULDERS_IN_WINDOW"])

    if not safeguard.low_hazard_supported:
        flags[obs_ok] |= np.uint32(REASON_FLAG_BITS["DETECTABILITY_UNSUPPORTED"])

    if config.mode == "terrain_inclusive":
        flags[obs_ok & (~slope_valid)] |= np.uint32(REASON_FLAG_BITS["TERRAIN_DATA_UNAVAILABLE"])
    else:
        # In boulder-only mode, explicitly flag unavailability of terrain slope evidence
        flags[obs_ok] |= np.uint32(REASON_FLAG_BITS["TERRAIN_DATA_UNAVAILABLE"])

    # Hard high-hazard conditions (Precedence 1: strictly > high_above cutoff, even on partial coverage!)
    high_diam = diam_obs_valid & (diam_unmasked > config.diameter_high_above_m)
    high_dens = dens_valid & (dens > config.density_high_above_per_100m2)
    high_slope = (
        (slope_valid & (slope > config.slope_high_above_deg))
        if config.mode == "terrain_inclusive"
        else np.zeros((h, w), dtype=bool)
    )
    high_clr = (
        (clr_valid & (clr < config.clearance_hard_high_m))
        if config.clearance_hard_high_m is not None
        else np.zeros((h, w), dtype=bool)
    )
    high_forb = obs_ok & (clearance.obstacle_occupancy == 2)

    flags[high_diam] |= np.uint32(REASON_FLAG_BITS["BOULDER_DIAMETER_EXCEEDED"])
    flags[high_dens] |= np.uint32(REASON_FLAG_BITS["BOULDER_DENSITY_EXCEEDED"])
    flags[high_slope] |= np.uint32(REASON_FLAG_BITS["TERRAIN_SLOPE_EXCEEDED"])
    flags[high_clr] |= np.uint32(REASON_FLAG_BITS["CLEARANCE_VIOLATED"])
    flags[high_forb] |= np.uint32(REASON_FLAG_BITS["FORBIDDEN_GEOMETRY_OVERLAP"])

    any_high = high_diam | high_dens | high_slope | high_clr | high_forb

    # Caution band conditions (values EQUAL to low_upper or high_above belong to CAUTION!)
    caut_diam = (~high_diam) & diam_valid & (diam >= config.diameter_low_upper_m)
    caut_dens = (~high_dens) & dens_valid & (dens >= config.density_low_upper_per_100m2)
    caut_slope = (
        ((~high_slope) & slope_valid & (slope >= config.slope_low_upper_deg))
        if config.mode == "terrain_inclusive"
        else np.zeros((h, w), dtype=bool)
    )
    caut_clr = (
        ((~high_clr) & clr_valid & (clr <= config.clearance_min_low_m))
        if config.clearance_min_low_m is not None
        else np.zeros((h, w), dtype=bool)
    )

    # Near-threshold uncertainty check: prevent unjustified LOW_MAPPED_HAZARD if measurement+uncertainty crosses low_upper
    near_unc_diam = np.zeros((h, w), dtype=bool)
    if config.near_threshold_use_uncertainty:
        near_unc_diam = (~high_diam) & (~caut_diam) & np.isfinite(diam_upper) & (diam > 0.0) & (
            diam_upper >= config.diameter_low_upper_m
        )
        flags[near_unc_diam] |= np.uint32(REASON_FLAG_BITS["MEASUREMENT_NEAR_THRESHOLD"])

    flags[caut_diam] |= np.uint32(REASON_FLAG_BITS["BOULDER_DIAMETER_CAUTION"])
    flags[caut_dens] |= np.uint32(REASON_FLAG_BITS["BOULDER_DENSITY_CAUTION"])
    flags[caut_slope] |= np.uint32(REASON_FLAG_BITS["TERRAIN_SLOPE_CAUTION"])
    flags[caut_clr] |= np.uint32(REASON_FLAG_BITS["CLEARANCE_CAUTION"])

    any_caution = caut_diam | caut_dens | caut_slope | caut_clr | near_unc_diam

    # Evidence completeness required for non-HIGH classification (Precedence 2)
    evidence_complete = obs_ok & cov_ok & diam_valid & dens_valid
    if config.mode == "terrain_inclusive":
        evidence_complete = evidence_complete & slope_valid
    if not safeguard.low_hazard_supported:
        # Without detectability support, known high or known caution (mapped boulders!) can stay visible,
        # OR should absence of mapped obstacles remain UNKNOWN while mapped caution/high stay visible?
        # Look closely at Task 08 & Task 09:
        # "1. A known hard high-hazard condition produces HIGH_MAPPED_HAZARD, even when other observations are missing.
        #  2. In the absence of a known high hazard, insufficient coverage, unsupported detectability or missing required evidence produces UNKNOWN.
        #  3. Caution conditions produce CAUTION where sufficient required evidence exists.
        #  4. LOW_MAPPED_HAZARD requires all applicable low-hazard constraints and evidence requirements to pass."
        # Rule 2 literally puts unsupported detectability into UNKNOWN (while Rule 1 keeps HIGH_MAPPED_HAZARD visible!).
        # That cleanly guarantees zero false-safe green maps and obeys Rule 2 strictly!
        evidence_complete = np.zeros((h, w), dtype=bool)

    # Final Precedence Assignment:
    # 1. any_high -> HIGH_MAPPED_HAZARD (2)
    # 2. (~any_high) & (~evidence_complete) -> UNKNOWN (3)
    # 3. (~any_high) & evidence_complete & any_caution -> CAUTION (1)
    # 4. (~any_high) & evidence_complete & (~any_caution) -> LOW_MAPPED_HAZARD (0)
    low_mask = (~any_high) & evidence_complete & (~any_caution)
    caut_mask = (~any_high) & evidence_complete & any_caution

    codes[low_mask] = HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"]
    codes[caut_mask] = HAZARD_CLASS_CODES["CAUTION"]
    codes[any_high] = HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]
    # Everything else stays UNKNOWN (3)

    area_grid = grid.cell_surface_area_m2
    total_grid_area = float(area_grid.sum())
    observed_area = float(area_grid[obs_ok].sum())

    def _area_entry(mask: np.ndarray) -> dict[str, Any]:
        area_m2 = float(area_grid[mask].sum())
        obs_m = float(area_grid[mask & obs_ok].sum())
        return {
            "cell_count": int(mask.sum()),
            "area_m2": round(area_m2, 3),
            "pct_of_grid": round((area_m2 / total_grid_area) * 100.0, 3) if total_grid_area > 0 else 0.0,
            "pct_of_observed": round((obs_m / observed_area) * 100.0, 3) if observed_area > 0 else 0.0,
        }

    area_stats = {
        "total_grid_area_m2": round(total_grid_area, 3),
        "observed_area_m2": round(observed_area, 3),
        "LOW_MAPPED_HAZARD": _area_entry(codes == HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"]),
        "CAUTION": _area_entry(codes == HAZARD_CLASS_CODES["CAUTION"]),
        "HIGH_MAPPED_HAZARD": _area_entry(codes == HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]),
        "UNKNOWN": _area_entry(codes == HAZARD_CLASS_CODES["UNKNOWN"]),
    }

    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return HazardClassificationResult(
        hazard_class_grid=codes,
        reason_flags_grid=flags,
        detectability_safeguard=safeguard,
        threshold_config=config,
        area_stats=area_stats,
        reason_counts=count_reason_codes(flags),
        runtime_ms=round(runtime_ms, 3),
    )
