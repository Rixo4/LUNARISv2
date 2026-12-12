"""Stage 03D boulder measurement sensitivity and deterministic threshold-crossing analysis (Task 07)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Sequence

import numpy as np
from scipy.ndimage import maximum_filter

from science.hazards.density import boulder_centroid_in_grid_xy
from science.hazards.grid import MetricAnalysisGrid
from science.schemas.contracts import BoulderCatalogueRecord

ThresholdComparisonState = Literal[
    "CLEARLY_BELOW_THRESHOLD",
    "INTERSECTS_THRESHOLD_UNCERTAINTY",
    "CLEARLY_EXCEEDS_THRESHOLD",
    "UNRELIABLE_OR_UNAVAILABLE",
]


@dataclass(frozen=True)
class BoulderMeasurementSensitivity:
    """Deterministic physical sensitivity bounds for a single boulder relative to a threshold."""

    boulder_id: str
    nominal_diameter_m: float | None
    diameter_low_m: float | None
    diameter_high_m: float | None
    half_pixel_sensitivity_m: float | None
    registration_uncertainty_m: float | None
    area_low_m2: float | None
    area_high_m2: float | None
    threshold_m: float
    threshold_state: ThresholdComparisonState
    below_5px_floor: bool
    geometry_repaired: bool
    boundary_clipped: bool
    bound_type: str = "deterministic_half_pixel_sensitivity_NOT_statistical_ci"


@dataclass(frozen=True)
class SceneMeasurementUncertaintyResult:
    """Per-boulder sensitivity records and grid-aligned measurement quality / overlap rasters."""

    per_boulder: tuple[BoulderMeasurementSensitivity, ...]
    measurement_quality_grid: np.ndarray  # float32 [0, 1] descriptive precision score; NaN unobserved
    window_threshold_overlap_mask: np.ndarray  # bool (H, W) window contains INTERSECTS_THRESHOLD_UNCERTAINTY boulder
    window_unreliable_boulder_mask: np.ndarray  # bool (H, W) window contains UNRELIABLE/below-5px boulder
    state_counts: dict[str, int]
    runtime_ms: float
    note: str = (
        "Deterministic +/-0.5 px perimeter quantization + measured registration offset bounds ONLY; "
        "NOT validated statistical confidence intervals."
    )


def evaluate_boulder_measurement_sensitivity(
    rec: BoulderCatalogueRecord,
    *,
    threshold_m: float,
    diameter_field: str = "feret_max_m",
) -> BoulderMeasurementSensitivity:
    """Assess whether one boulder falls strictly below, overlaps, or exceeds `threshold_m`."""
    d_nom = getattr(rec, diameter_field, None)
    if d_nom is None:
        d_nom = rec.equivalent_diameter_m
    half_px = rec.uncertainty.get("half_pixel_diameter_uncertainty_m")
    reg_unc = rec.uncertainty.get("registration_uncertainty_m")
    below_5px = bool(rec.uncertainty.get("below_5px_provisional_floor", False))
    repaired = "GEOMETRY_SELF_INTERSECTION_REPAIRED" in rec.uncertainty_flags
    clipped = "CLIPPED_BY_IMAGE_BOUNDARY" in rec.uncertainty_flags

    if d_nom is None or rec.gsd_m_per_px is None or not math.isfinite(float(d_nom)):
        return BoulderMeasurementSensitivity(
            boulder_id=rec.boulder_id,
            nominal_diameter_m=None,
            diameter_low_m=None,
            diameter_high_m=None,
            half_pixel_sensitivity_m=None,
            registration_uncertainty_m=reg_unc,
            area_low_m2=None,
            area_high_m2=None,
            threshold_m=float(threshold_m),
            threshold_state="UNRELIABLE_OR_UNAVAILABLE",
            below_5px_floor=below_5px,
            geometry_repaired=repaired,
            boundary_clipped=clipped,
        )

    d_val = float(d_nom)
    total_unc = float(half_px or 0.0) + float(reg_unc or 0.0)
    d_lo = round(max(0.0, d_val - total_unc), 4)
    d_hi = round(d_val + total_unc, 4)

    a_lo: float | None = None
    a_hi: float | None = None
    if rec.area_m2 is not None and rec.perimeter_m is not None:
        delta_a = (0.5 * rec.gsd_m_per_px + float(reg_unc or 0.0)) * rec.perimeter_m
        a_lo = round(max(0.0, rec.area_m2 - delta_a), 6)
        a_hi = round(rec.area_m2 + delta_a, 6)

    if d_lo > threshold_m:
        state: ThresholdComparisonState = "CLEARLY_EXCEEDS_THRESHOLD"
    elif d_hi < threshold_m:
        state = "CLEARLY_BELOW_THRESHOLD"
    else:
        state = "INTERSECTS_THRESHOLD_UNCERTAINTY"

    return BoulderMeasurementSensitivity(
        boulder_id=rec.boulder_id,
        nominal_diameter_m=round(d_val, 4),
        diameter_low_m=d_lo,
        diameter_high_m=d_hi,
        half_pixel_sensitivity_m=round(float(half_px), 4) if half_px is not None else None,
        registration_uncertainty_m=round(float(reg_unc), 6) if reg_unc is not None else None,
        area_low_m2=a_lo,
        area_high_m2=a_hi,
        threshold_m=float(threshold_m),
        threshold_state=state,
        below_5px_floor=below_5px,
        geometry_repaired=repaired,
        boundary_clipped=clipped,
    )


def analyze_scene_measurement_uncertainty(
    grid: MetricAnalysisGrid,
    records: Sequence[BoulderCatalogueRecord],
    *,
    threshold_m: float,
    window_width_m: float = 10.0,
    window_height_m: float = 10.0,
    diameter_field: str = "feret_max_m",
    max_acceptable_uncertainty_m: float | None = None,
) -> SceneMeasurementUncertaintyResult:
    """Compute per-boulder sensitivity bounds and align uncertainty flags to `MetricAnalysisGrid`."""
    t0 = time.perf_counter()
    sens_list: list[BoulderMeasurementSensitivity] = []
    counts: dict[str, int] = {
        "CLEARLY_BELOW_THRESHOLD": 0,
        "INTERSECTS_THRESHOLD_UNCERTAINTY": 0,
        "CLEARLY_EXCEEDS_THRESHOLD": 0,
        "UNRELIABLE_OR_UNAVAILABLE": 0,
    }

    overlap_cells = np.zeros((grid.height, grid.width), dtype=np.uint8)
    unrel_cells = np.zeros((grid.height, grid.width), dtype=np.uint8)
    cell_rel_unc = np.zeros((grid.height, grid.width), dtype=np.float32)

    # Baseline descriptive geometric precision from native GSD where observed
    base_gsd = grid.native_imagery_gsd_m
    base_qual = 1.0 / (1.0 + base_gsd) if (base_gsd is not None and base_gsd > 0) else 0.0
    qual_grid = np.where(grid.observed_mask, float(base_qual), np.nan).astype(np.float32)

    for rec in records:
        s = evaluate_boulder_measurement_sensitivity(
            rec, threshold_m=threshold_m, diameter_field=diameter_field
        )
        sens_list.append(s)
        counts[s.threshold_state] += 1

        xy = boulder_centroid_in_grid_xy(rec, grid)
        if xy is None:
            continue
        cell = grid.projected_to_cell(xy[0], xy[1])
        if cell is None:
            continue
        col, row = cell
        if not bool(grid.observed_mask[row, col]):
            continue

        if s.threshold_state == "INTERSECTS_THRESHOLD_UNCERTAINTY":
            overlap_cells[row, col] = 1
        if s.threshold_state == "UNRELIABLE_OR_UNAVAILABLE" or s.below_5px_floor or (
            max_acceptable_uncertainty_m is not None
            and s.half_pixel_sensitivity_m is not None
            and s.half_pixel_sensitivity_m > max_acceptable_uncertainty_m
        ):
            unrel_cells[row, col] = 1

        if s.nominal_diameter_m and s.nominal_diameter_m > 0 and s.half_pixel_sensitivity_m is not None:
            rel_err = s.half_pixel_sensitivity_m / s.nominal_diameter_m
            b_qual = max(0.0, min(1.0, 1.0 - rel_err))
            if cell_rel_unc[row, col] == 0.0 or b_qual < qual_grid[row, col]:
                qual_grid[row, col] = np.float32(b_qual)
                cell_rel_unc[row, col] = np.float32(1.0)

    kx = max(1, int(round(window_width_m / grid.cell_size_x_m)))
    ky = max(1, int(round(window_height_m / grid.cell_size_y_m)))
    ox = -1 if kx % 2 == 0 else 0
    oy = -1 if ky % 2 == 0 else 0

    win_overlap = maximum_filter(overlap_cells, size=(ky, kx), origin=(oy, ox), mode="constant", cval=0) > 0
    win_unrel = maximum_filter(unrel_cells, size=(ky, kx), origin=(oy, ox), mode="constant", cval=0) > 0
    win_overlap = win_overlap & grid.observed_mask
    win_unrel = win_unrel & grid.observed_mask

    return SceneMeasurementUncertaintyResult(
        per_boulder=tuple(sens_list),
        measurement_quality_grid=qual_grid,
        window_threshold_overlap_mask=win_overlap,
        window_unreliable_boulder_mask=win_unrel,
        state_counts=counts,
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
    )
