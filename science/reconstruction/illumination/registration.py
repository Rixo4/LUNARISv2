"""Multi-illumination observation registration, residual audit & scale guards (Task 05)."""
from __future__ import annotations

import math
from typing import Sequence

from science.reconstruction.contracts import (
    RegistrationValidationResult,
    RepeatedObservationRecord,
)
from science.reconstruction.illumination.observations import validate_repeated_observation_record


def validate_observation_pair_registration(
    reference: RepeatedObservationRecord,
    target: RepeatedObservationRecord,
    *,
    control_point_residuals_m: Sequence[float] | None = None,
    applied_shift_xy_m: tuple[float, float] = (0.0, 0.0),
    max_rmse_m: float = 1.5,
    max_gsd_ratio: float = 2.0,
    min_overlap_fraction: float = 0.15,
) -> RegistrationValidationResult:
    """Validate CRS compatibility, spatial overlap, resolution ratio, and independent tie-point RMSE."""
    reasons: list[str] = []
    ok_ref, r_ref = validate_repeated_observation_record(reference)
    ok_tgt, r_tgt = validate_repeated_observation_record(target)
    if not ok_ref:
        reasons.extend(r_ref)
    if not ok_tgt:
        reasons.extend(r_tgt)

    crs_ok = reference.crs_id == target.crs_id
    if not crs_ok:
        reasons.append(f"CRS_MISMATCH: {reference.crs_id} vs {target.crs_id}")

    r_minx, r_miny, r_maxx, r_maxy = reference.bounds_projected_m
    dx, dy = float(applied_shift_xy_m[0]), float(applied_shift_xy_m[1])
    t_minx = target.bounds_projected_m[0] + dx
    t_miny = target.bounds_projected_m[1] + dy
    t_maxx = target.bounds_projected_m[2] + dx
    t_maxy = target.bounds_projected_m[3] + dy

    ix_min = max(r_minx, t_minx)
    iy_min = max(r_miny, t_miny)
    ix_max = min(r_maxx, t_maxx)
    iy_max = min(r_maxy, t_maxy)

    ow = max(0.0, ix_max - ix_min)
    oh = max(0.0, iy_max - iy_min)
    overlap_exists = ow > 0.0 and oh > 0.0
    ref_area = max(1e-9, (r_maxx - r_minx) * (r_maxy - r_miny))
    ov_frac = round((ow * oh) / ref_area, 6) if overlap_exists else 0.0
    if not overlap_exists or ov_frac < min_overlap_fraction:
        reasons.append(f"INSUFFICIENT_OVERLAP: overlap_fraction={ov_frac} < {min_overlap_fraction}")

    gsd_ratio = round(max(reference.native_gsd_m, target.native_gsd_m) / min(reference.native_gsd_m, target.native_gsd_m), 4)
    res_ok = gsd_ratio <= max_gsd_ratio
    if not res_ok:
        reasons.append(
            f"INCOMPATIBLE_RESOLUTION: gsd_ratio={gsd_ratio} exceeds {max_gsd_ratio} (refuses silent upsampling)."
        )

    rmse_m: float | None = None
    max_res_m: float | None = None
    tp_cnt = 0
    if control_point_residuals_m is not None and len(control_point_residuals_m) > 0:
        vals = [abs(float(v)) for v in control_point_residuals_m]
        tp_cnt = len(vals)
        rmse_m = round(math.sqrt(sum(v * v for v in vals) / float(tp_cnt)), 4)
        max_res_m = round(max(vals), 4)
        if rmse_m > max_rmse_m:
            reasons.append(f"REGISTRATION_RESIDUAL_TOO_HIGH: rmse={rmse_m} m > {max_rmse_m} m")
        conf = "HIGH" if rmse_m <= 0.5 * max_rmse_m else ("MODERATE" if rmse_m <= max_rmse_m else "INSUFFICIENT")
    else:
        # Without control points, fallback to header-only transform match if small ratio
        conf = "HEADER_ONLY_UNVERIFIED" if not reasons else "INSUFFICIENT"

    usable = len(reasons) == 0 and ov_frac >= min_overlap_fraction and res_ok and crs_ok

    return RegistrationValidationResult(
        reference_observation_id=reference.observation_id,
        target_observation_id=target.observation_id,
        crs_compatible=crs_ok,
        overlap_exists=overlap_exists,
        overlap_bounds_m=(ix_min, iy_min, ix_max, iy_max) if overlap_exists else None,
        overlap_fraction=ov_frac,
        gsd_ratio=gsd_ratio,
        resolution_compatible=res_ok,
        tie_point_count=tp_cnt,
        rmse_m=rmse_m,
        max_residual_m=max_res_m,
        registration_confidence=conf,
        usable=usable,
        rejection_reasons=tuple(reasons),
        applied_shift_xy_m=(dx, dy),
        visual_mosaic_separate_from_science=True,
    )
