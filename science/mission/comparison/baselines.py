"""Fair Baseline A (Fixed-Threshold), Baseline B (Centre-Point) & LUNARIS Exact Paired Comparison (Tasks 15–17)."""
from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from science.hazards.explanations import HAZARD_CLASS_CODES
from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.comparison.metrics import BaselineMethodOutcome
from science.mission.comparison.paired_evaluation import compute_paired_exposure_difference
from science.mission.evidence import MissionEvidenceBundle
from science.mission.footprint import evaluate_footprint_constraints
from science.mission.optimization import run_coarse_to_fine_landing_optimization
from science.mission.profiles import SpacecraftProfile
from science.mission.ranking import candidate_sort_key
from science.mission.simulation.exposure import summarize_exposure_metrics
from science.mission.simulation.geometry_evaluation import (
    ExactTouchdownArrayResult,
    evaluate_touchdown_batch_exact,
)
from science.mission.simulation.sampling import TouchdownSampleBatch


def run_fair_paired_baseline_comparison(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    batch: TouchdownSampleBatch,
    *,
    hazard_class_grid: np.ndarray | None,
    search_cfg: CandidateSearchConfig | None = None,
    independent_reference_available: bool = False,
) -> tuple[list[BaselineMethodOutcome], list[dict[str, Any]]]:
    """
    Evaluate Fixed-Threshold, Centre-Point, and LUNARIS Exact selection on IDENTICAL candidate domain & shared samples.

    Abstaining methods yield `abstained=True` and `p_* = None` (never zero exposure reward!).
    """
    cfg = search_cfg or CandidateSearchConfig(
        position_step_m=1.0,
        orientation_step_deg=15.0,
        top_k=5,
        min_separation_m=max(6.0, profile.body_length_m * 1.25),
        max_exact_checks=1200,
    )
    grid = evidence.grid
    minx, miny, maxx, maxy = grid.bounds_projected_m
    step = max(float(cfg.position_step_m), float(grid.cell_size_x_m))
    xs = np.arange(minx + 0.5 * step, maxx - 1e-6, step, dtype=np.float64)
    ys = np.arange(maxy - 0.5 * step, miny + 1e-6, -step, dtype=np.float64)
    cell_area_m2 = step * step

    # Build identical candidate-position domain
    domain_coords: list[tuple[float, float]] = []
    domain_cells: list[tuple[int, int]] = []
    for ym in ys:
        for xm in xs:
            c = grid.projected_to_cell(float(xm), float(ym))
            if c is None:
                continue
            cc, rr = c
            if not evidence.observed_mask[rr, cc]:
                continue
            domain_coords.append((float(xm), float(ym)))
            domain_cells.append((cc, rr))

    domain_n = len(domain_coords)
    high_code = HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]
    unk_code = HAZARD_CLASS_CODES["UNKNOWN"]

    ref_note = (
        "Independent held-out ground-truth reference evaluated."
        if independent_reference_available
        else "UNAVAILABLE: Demo/self-evaluated terrain lacks independent held-out reference labels; cannot measure true false-low-hazard rate."
    )

    def _eval_selected_pose_under_shared_samples(
        pose: tuple[float, float, float] | None,
    ) -> tuple[ExactTouchdownArrayResult | None, dict[str, Any] | None, list[ExactTouchdownArrayResult] | None]:
        if pose is None:
            return None, None, None
        xm, ym, th = pose
        raw = evaluate_touchdown_batch_exact(
            profile,
            evidence,
            xm,
            ym,
            th,
            batch.dx_m,
            batch.dy_m,
            batch.dtheta_deg,
            evaluate_terrain_per_sample=True,
        )
        rep_raws = None
        if batch.metadata.sampling_method == "sobol" and len(batch.scramble_batches_xy_theta) > 1:
            rep_raws = [
                evaluate_touchdown_batch_exact(
                    profile, evidence, xm, ym, th, rx, ry, rth, evaluate_terrain_per_sample=False
                )
                for rx, ry, rth in batch.scramble_batches_xy_theta
            ]
        exp = summarize_exposure_metrics(
            raw, sampling_method=batch.metadata.sampling_method, sobol_replicates=rep_raws
        )
        return raw, exp.to_dict(), rep_raws

    # ---------------- Baseline A: Fixed-Threshold Cell Screening ----------------
    t_a0 = time.perf_counter()
    a_coords: list[tuple[float, float]] = []
    for (xm, ym), (cc, rr) in zip(domain_coords, domain_cells):
        if hazard_class_grid is not None:
            hc = int(hazard_class_grid[rr, cc])
            if hc not in (high_code, unk_code):
                a_coords.append((xm, ym))
        elif float(evidence.distance_to_obstacle_m[rr, cc]) > 0.0 and not evidence.unknown_evidence_mask[rr, cc]:
            a_coords.append((xm, ym))

    a_pose: tuple[float, float, float] | None = None
    a_exact_viol: bool | None = None
    a_nom_clr: float | None = None
    a_false_acc = 0
    if a_coords:
        stride_a = max(1, len(a_coords) // 250)
        sample_a = a_coords[::stride_a][:250]
        evals_a = [evaluate_footprint_constraints(profile, evidence, x, y, 0.0) for x, y in sample_a]
        # Baseline A picks best scalar cell clearance (unaware of legs/rotation) or first clear center
        best_a_coord = max(
            a_coords,
            key=lambda p: float(
                evidence.distance_to_obstacle_m[grid.projected_to_cell(*p)[1], grid.projected_to_cell(*p)[0]]
            ),
        )
        a_pose = (best_a_coord[0], best_a_coord[1], 0.0)
        ev_a = evaluate_footprint_constraints(profile, evidence, *a_pose)
        a_exact_viol = not ev_a.feasible
        a_nom_clr = ev_a.nominal_clearance_m
        false_s = sum(1 for e in evals_a if not e.feasible)
        a_false_acc = int(round(false_s * (len(a_coords) / float(len(sample_a)))))
    a_ms = round((time.perf_counter() - t_a0) * 1000.0, 3)
    raw_a, exp_a, rep_a = _eval_selected_pose_under_shared_samples(a_pose)

    out_a = BaselineMethodOutcome(
        method_id="fixed_threshold",
        method_label="Baseline A — Fixed-Threshold Cell Screening",
        candidate_domain_size=domain_n,
        positions_examined=domain_n,
        poses_examined=domain_n,
        nominal_accepted_positions=len(a_coords),
        nominal_retained_fraction=round(len(a_coords) / float(max(1, domain_n)), 4),
        retained_area_m2=round(len(a_coords) * cell_area_m2, 2),
        abstained=(len(a_coords) == 0),
        abstention_reason="Baseline A accepted 0 cells (all cells classified CAUTION/UNKNOWN under active hazard regime)."
        if not a_coords
        else None,
        selected_pose_xy_theta=a_pose,
        selected_pose_px=tuple(round(v, 2) for v in evidence.metric_to_pixel(a_pose[0], a_pose[1]))
        if a_pose
        else None,
        exact_nominal_violation=a_exact_viol,
        false_acceptance_against_mapped=a_false_acc,
        independent_false_low_hazard_rate=None,
        independent_reference_note=ref_note,
        p_h=exp_a["p_h"] if exp_a else None,
        p_u=exp_a["p_u"] if exp_a else None,
        p_h_or_u=exp_a["p_h_or_u"] if exp_a else None,
        p_h_and_u=exp_a["p_h_and_u"] if exp_a else None,
        exposure_summary=exp_a,
        search_runtime_ms=a_ms,
        method_disclosures=(
            "Evaluates 1 orientation (0 deg implicit) per cell; ignores spacecraft hull, legs & margin geometry.",
        ),
    )

    # ---------------- Baseline B: Centre-Point Obstacle Distance ----------------
    t_b0 = time.perf_counter()
    b_coords: list[tuple[float, float]] = []
    for (xm, ym), (cc, rr) in zip(domain_coords, domain_cells):
        if (
            float(evidence.distance_to_obstacle_m[rr, cc]) >= profile.horizontal_clearance_margin_m
            and not evidence.unknown_evidence_mask[rr, cc]
        ):
            s_ok = True
            if profile.require_terrain_evidence and evidence.terrain_available:
                if not evidence.terrain_valid_mask[rr, cc] or float(evidence.slope_deg[rr, cc]) > profile.max_slope_deg:
                    s_ok = False
            if s_ok:
                b_coords.append((xm, ym))

    b_pose: tuple[float, float, float] | None = None
    b_exact_viol: bool | None = None
    b_false_acc = 0
    if b_coords:
        stride_b = max(1, len(b_coords) // 300)
        sample_b = b_coords[::stride_b][:300]
        evals_b = [evaluate_footprint_constraints(profile, evidence, x, y, 0.0) for x, y in sample_b]
        # Centre-point algorithm ranks accepted points purely by point-center distance to obstacle!
        best_b_coord = max(
            b_coords,
            key=lambda p: float(
                evidence.distance_to_obstacle_m[grid.projected_to_cell(*p)[1], grid.projected_to_cell(*p)[0]]
            ),
        )
        b_pose = (best_b_coord[0], best_b_coord[1], 0.0)
        ev_b = evaluate_footprint_constraints(profile, evidence, *b_pose)
        b_exact_viol = not ev_b.feasible
        false_sb = sum(1 for e in evals_b if not e.feasible)
        b_false_acc = int(round(false_sb * (len(b_coords) / float(len(sample_b)))))
    b_ms = round((time.perf_counter() - t_b0) * 1000.0, 3)
    raw_b, exp_b, rep_b = _eval_selected_pose_under_shared_samples(b_pose)

    out_b = BaselineMethodOutcome(
        method_id="centre_point",
        method_label="Baseline B — Centre-Point Obstacle Distance",
        candidate_domain_size=domain_n,
        positions_examined=domain_n,
        poses_examined=domain_n,
        nominal_accepted_positions=len(b_coords),
        nominal_retained_fraction=round(len(b_coords) / float(max(1, domain_n)), 4),
        retained_area_m2=round(len(b_coords) * cell_area_m2, 2),
        abstained=(len(b_coords) == 0),
        abstention_reason="Baseline B accepted 0 centers satisfying point clearance." if not b_coords else None,
        selected_pose_xy_theta=b_pose,
        selected_pose_px=tuple(round(v, 2) for v in evidence.metric_to_pixel(b_pose[0], b_pose[1]))
        if b_pose
        else None,
        exact_nominal_violation=b_exact_viol,
        false_acceptance_against_mapped=b_false_acc,
        independent_false_low_hazard_rate=None,
        independent_reference_note=ref_note,
        p_h=exp_b["p_h"] if exp_b else None,
        p_u=exp_b["p_u"] if exp_b else None,
        p_h_or_u=exp_b["p_h_or_u"] if exp_b else None,
        p_h_and_u=exp_b["p_h_and_u"] if exp_b else None,
        exposure_summary=exp_b,
        search_runtime_ms=b_ms,
        method_disclosures=(
            "Evaluates 1 orientation (0 deg implicit) using center distance only; false_acceptance counts point-approved sites failing exact footprint/leg checks.",
        ),
    )

    # ---------------- Method C: LUNARIS Mission-Adaptive Oriented Footprint ----------------
    t_c0 = time.perf_counter()
    c_evals, c_stats = run_coarse_to_fine_landing_optimization(profile, evidence, cfg)
    c_feas = [e for e in c_evals if e.feasible]
    c_unique_eval_pos = {(round(e.x_m, 4), round(e.y_m, 4)) for e in c_evals}
    c_unique_feas_pos = {(round(e.x_m, 4), round(e.y_m, 4)) for e in c_feas}
    c_pose: tuple[float, float, float] | None = None
    c_exact_viol: bool | None = None
    if c_feas:
        best_c = sorted(c_feas, key=candidate_sort_key)[0]
        c_pose = (best_c.x_m, best_c.y_m, best_c.theta_deg)
        c_exact_viol = False
    c_ms = round((time.perf_counter() - t_c0) * 1000.0, 3)
    raw_c, exp_c, rep_c = _eval_selected_pose_under_shared_samples(c_pose)

    out_c = BaselineMethodOutcome(
        method_id="lunaris_exact_footprint",
        method_label="LUNARIS Exact Oriented Footprint & Exposure Optimization",
        candidate_domain_size=domain_n,
        positions_examined=len(c_unique_eval_pos),
        poses_examined=len(c_evals),
        nominal_accepted_positions=len(c_unique_feas_pos),
        nominal_retained_fraction=round(len(c_unique_feas_pos) / float(max(1, len(c_unique_eval_pos))), 4),
        retained_area_m2=None,
        abstained=(len(c_feas) == 0),
        abstention_reason="LUNARIS Exact found 0 feasible oriented footprints satisfying all constraints."
        if not c_feas
        else None,
        selected_pose_xy_theta=c_pose,
        selected_pose_px=tuple(round(v, 2) for v in evidence.metric_to_pixel(c_pose[0], c_pose[1]))
        if c_pose
        else None,
        exact_nominal_violation=c_exact_viol,
        false_acceptance_against_mapped=0,
        independent_false_low_hazard_rate=None,
        independent_reference_note=ref_note,
        p_h=exp_c["p_h"] if exp_c else None,
        p_u=exp_c["p_u"] if exp_c else None,
        p_h_or_u=exp_c["p_h_or_u"] if exp_c else None,
        p_h_and_u=exp_c["p_h_and_u"] if exp_c else None,
        exposure_summary=exp_c,
        search_runtime_ms=c_ms,
        method_disclosures=(
            f"Bounded exact SE(2) evaluation over {len(c_evals)} oriented poses across {len(c_unique_eval_pos)} unique interior-prioritized centers ({c_stats.coarse_centers_survived} coarse survivors); retained_fraction denominator is positions_examined={len(c_unique_eval_pos)}, distinct from full {domain_n}-cell scalar scan.",
            "Zero false acceptances against mapped geometry by exact construction; independent reference evaluation remains pending G1/G5 held-out dataset.",
        ),
    )

    paired_diffs = [
        compute_paired_exposure_difference(
            "LUNARIS Exact",
            raw_c,
            "Baseline B (Centre-Point)",
            raw_b,
            sampling_method=batch.metadata.sampling_method,
            scramble_res_a=rep_c,
            scramble_res_b=rep_b,
        ),
        compute_paired_exposure_difference(
            "LUNARIS Exact",
            raw_c,
            "Baseline A (Fixed-Threshold)",
            raw_a,
            sampling_method=batch.metadata.sampling_method,
            scramble_res_a=rep_c,
            scramble_res_b=rep_a,
        ),
    ]

    return [out_a, out_b, out_c], paired_diffs
