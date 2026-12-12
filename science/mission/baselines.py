"""Fixed-threshold and centre-point baselines evaluated with identical exact footprint checks (Task 12)."""
from __future__ import annotations

import numpy as np

from science.hazards.explanations import HAZARD_CLASS_CODES
from science.mission.contracts import BaselineComparisonRecord, CandidateConstraintEvaluation
from science.mission.evidence import MissionEvidenceBundle
from science.mission.footprint import evaluate_footprint_constraints
from science.mission.profiles import SpacecraftProfile
from science.mission.ranking import candidate_sort_key


def evaluate_landing_baselines(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    *,
    hazard_class_grid: np.ndarray | None,
    exact_lunaris_evaluations: list[CandidateConstraintEvaluation],
    sample_step_m: float = 2.0,
    max_baseline_checks: int = 400,
) -> tuple[BaselineComparisonRecord, ...]:
    """Compare Fixed-Threshold and Centre-Point baselines against LUNARIS Exact Footprint on identical evidence."""
    grid = evidence.grid
    minx, miny, maxx, maxy = grid.bounds_projected_m
    step = max(float(sample_step_m), float(grid.cell_size_x_m))
    xs = np.arange(minx + 0.5 * step, maxx - 1e-6, step, dtype=np.float64)
    ys = np.arange(maxy - 0.5 * step, miny + 1e-6, -step, dtype=np.float64)

    centers_considered = 0
    fixed_accepted_coords: list[tuple[float, float]] = []
    center_pt_accepted_coords: list[tuple[float, float]] = []

    high_code = HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]
    unk_code = HAZARD_CLASS_CODES["UNKNOWN"]

    for ym in ys:
        for xm in xs:
            cell = grid.projected_to_cell(float(xm), float(ym))
            if cell is None:
                continue
            c, r = cell
            if not evidence.observed_mask[r, c]:
                continue
            centers_considered += 1

            # Baseline A: Fixed-Threshold cell screening (no explicit footprint rotation/feet/unknown-margin geometry)
            if hazard_class_grid is not None:
                h_code = int(hazard_class_grid[r, c])
                # In G1 fallback scenes LOW_MAPPED_HAZARD is blocked, so conventional fixed-threshold screening picks non-HIGH/non-UNKNOWN cells OR non-HIGH cells
                if h_code not in (high_code, unk_code):
                    fixed_accepted_coords.append((float(xm), float(ym)))
            else:
                if float(evidence.distance_to_obstacle_m[r, c]) > 0.0 and not evidence.unknown_evidence_mask[r, c]:
                    fixed_accepted_coords.append((float(xm), float(ym)))

            # Baseline B: Centre-point screening with nominal point-margin (ignores spacecraft body width, feet, rotation)
            if (
                float(evidence.distance_to_obstacle_m[r, c]) >= profile.horizontal_clearance_margin_m
                and not evidence.unknown_evidence_mask[r, c]
            ):
                s_ok = True
                if profile.require_terrain_evidence and evidence.terrain_available:
                    if not evidence.terrain_valid_mask[r, c] or float(evidence.slope_deg[r, c]) > profile.max_slope_deg:
                        s_ok = False
                if s_ok:
                    center_pt_accepted_coords.append((float(xm), float(ym)))

    def _audit_accepted_coords(
        method_id: str,
        method_label: str,
        coords: list[tuple[float, float]],
        notes: tuple[str, ...],
    ) -> BaselineComparisonRecord:
        if not coords:
            return BaselineComparisonRecord(
                method_id=method_id,  # type: ignore[arg-type]
                method_label=method_label,
                candidate_centers_considered=centers_considered,
                method_accepted_positions=0,
                exact_feasible_verified=0,
                false_acceptance_count=0,
                retained_candidate_fraction=0.0,
                best_pose_nominal_clearance_m=None,
                best_pose_obstacle_intersection_m2=None,
                best_pose_unknown_fraction=None,
                best_pose_reason_codes=(),
                representative_pose_xy_theta=None,
                representative_pose_px=None,
                notes=notes,
            )

        # Deterministic uniform subsample up to `max_baseline_checks` so runtime stays crisp while unbiased
        stride = max(1, len(coords) // max_baseline_checks)
        sample = coords[::stride][:max_baseline_checks]
        verified: list[CandidateConstraintEvaluation] = [
            evaluate_footprint_constraints(profile, evidence, x, y, 0.0) for x, y in sample
        ]
        exact_feas_sample = sum(1 for v in verified if v.feasible)
        false_acc_sample = len(verified) - exact_feas_sample
        scale = len(coords) / float(len(sample))
        best = sorted(verified, key=candidate_sort_key)[0]
        rep_px = evidence.metric_to_pixel(best.x_m, best.y_m)
        return BaselineComparisonRecord(
            method_id=method_id,  # type: ignore[arg-type]
            method_label=method_label,
            candidate_centers_considered=centers_considered,
            method_accepted_positions=len(coords),
            exact_feasible_verified=int(round(exact_feas_sample * scale)),
            false_acceptance_count=int(round(false_acc_sample * scale)),
            retained_candidate_fraction=round(len(coords) / float(max(1, centers_considered)), 4),
            best_pose_nominal_clearance_m=best.nominal_clearance_m,
            best_pose_obstacle_intersection_m2=best.mapped_obstacle_intersection_m2,
            best_pose_unknown_fraction=best.unknown_exposure_fraction,
            best_pose_reason_codes=best.reason_codes,
            representative_pose_xy_theta=(best.x_m, best.y_m, best.theta_deg),
            representative_pose_px=(round(rep_px[0], 2), round(rep_px[1], 2)),
            notes=notes,
            positions_examined=centers_considered,
            poses_evaluated=len(sample),
            denominator_label="coarse_grid_centers",
            coarse_domain_acceptance_fraction=round(len(coords) / float(max(1, centers_considered)), 4),
        )

    b_fixed = _audit_accepted_coords(
        "fixed_threshold",
        "Baseline A — Fixed-Threshold Cell Screening (No Spacecraft Footprint Geometry)",
        fixed_accepted_coords,
        (
            "Evaluates grid cell hazard classes at point centers only; ignores body polygon, landing feet, and orientation.",
            "False acceptance counts cells approved by fixed thresholds that fail exact Shapely footprint constraints.",
        ),
    )
    b_center = _audit_accepted_coords(
        "centre_point",
        "Baseline B — Centre-Point Obstacle Distance (Ignores Footprint & Leg Geometry)",
        center_pt_accepted_coords,
        (
            "Screens center points by horizontal clearance margin only; ignores spacecraft envelope width/length and legs.",
            "False acceptance highlights poses where center appears clear while body/feet hit obstacles or unknown terrain.",
        ),
    )

    feas_exact = [e for e in exact_lunaris_evaluations if e.feasible]
    unique_eval_positions = {(round(e.x_m, 4), round(e.y_m, 4)) for e in exact_lunaris_evaluations}
    unique_feas_positions = {(round(e.x_m, 4), round(e.y_m, 4)) for e in feas_exact}
    best_exact = sorted(exact_lunaris_evaluations, key=candidate_sort_key)[0] if exact_lunaris_evaluations else None
    rep_px_exact = evidence.metric_to_pixel(best_exact.x_m, best_exact.y_m) if best_exact else None
    b_exact = BaselineComparisonRecord(
        method_id="lunaris_exact_footprint",
        method_label="LUNARIS Exact Oriented Footprint + Landing Feet + Unknown Screening",
        candidate_centers_considered=centers_considered,
        method_accepted_positions=len(unique_feas_positions),
        exact_feasible_verified=len(unique_feas_positions),
        false_acceptance_count=0,
        retained_candidate_fraction=round(len(unique_feas_positions) / float(max(1, len(unique_eval_positions))), 4),
        best_pose_nominal_clearance_m=best_exact.nominal_clearance_m if best_exact else None,
        best_pose_obstacle_intersection_m2=best_exact.mapped_obstacle_intersection_m2 if best_exact else None,
        best_pose_unknown_fraction=best_exact.unknown_exposure_fraction if best_exact else None,
        best_pose_reason_codes=best_exact.reason_codes if best_exact else (),
        representative_pose_xy_theta=(best_exact.x_m, best_exact.y_m, best_exact.theta_deg) if best_exact else None,
        representative_pose_px=(round(rep_px_exact[0], 2), round(rep_px_exact[1], 2)) if rep_px_exact else None,
        notes=(
            "Deterministic exact Shapely STRtree verification across body, landing feet, clearance buffer, unknown mask & DEM slope.",
            f"Evaluated {len(exact_lunaris_evaluations)} poses across {len(unique_eval_positions)} unique centers (denominator separated from {centers_considered} scalar grid centers).",
            "Does NOT replace Monte Carlo touchdown exposure simulation (Stage 06D) or prove unseen safety.",
        ),
        positions_examined=len(unique_eval_positions),
        poses_evaluated=len(exact_lunaris_evaluations),
        denominator_label="bounded_exact_unique_centers",
        coarse_domain_acceptance_fraction=round(len(unique_feas_positions) / float(max(1, centers_considered)), 4),
    )

    return b_fixed, b_center, b_exact
