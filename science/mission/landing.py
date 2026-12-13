"""Stage 06A/06B Landing & Footprint Mission Engine + Versioned Mission Caching (Tasks 01–14)."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import numpy as np
from scipy.ndimage import uniform_filter

from science.mission.baselines import evaluate_landing_baselines
from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.compatibility import assess_landing_mission_gate
from science.mission.contracts import (
    LandingCandidateRecord,
    LandingOptimizationResult,
    LandingScreeningMode,
)
from science.mission.evidence import MissionEvidenceBundle, assemble_mission_evidence_from_session
from science.mission.explanations import format_candidate_explanation, summarize_no_candidate_reason_histogram
from science.mission.geometry import build_spacecraft_geometry, polygon_rings_to_outputs
from science.mission.optimization import run_coarse_to_fine_landing_optimization
from science.mission.profiles import SpacecraftProfile
from science.mission.ranking import select_spatially_distinct_top_k

MISSION_ENGINE_VERSION = "06AB-v5"


def build_landing_mission_cache_key(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    search_cfg: CandidateSearchConfig,
    screening_mode: LandingScreeningMode,
) -> str:
    """Mission cache key separated cleanly from Stage 02 AI inference."""
    payload = {
        "engine_version": MISSION_ENGINE_VERSION,
        "evidence_digest": evidence.evidence_digest,
        "checkpoint_sha256": evidence.checkpoint_sha256,
        "inference_profile": evidence.inference_profile,
        "revision_id": evidence.revision_id,
        "hazard_version": evidence.hazard_version,
        "profile_digest": profile.canonical_digest(),
        "search": {
            "pos_step": search_cfg.position_step_m,
            "ang_step": search_cfg.orientation_step_deg,
            "ref_pos": search_cfg.refinement_position_step_m,
            "ref_ang": search_cfg.refinement_orientation_step_deg,
            "top_k": search_cfg.top_k,
            "min_sep": search_cfg.min_separation_m,
            "roi": search_cfg.roi_bounds_projected_m,
        },
        "screening_mode": screening_mode,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]


class LandingMissionEngine:
    """Stateful mission-cache wrapper executing deterministic Stage 06A/06B optimization."""

    def __init__(self) -> None:
        self._cache: dict[str, LandingOptimizationResult] = {}

    def optimize_from_evidence(
        self,
        profile: SpacecraftProfile,
        evidence: MissionEvidenceBundle,
        *,
        search_cfg: CandidateSearchConfig | None = None,
        screening_mode: LandingScreeningMode = "strict_scientific",
        hazard_class_grid: Any | None = None,
        cancel_token: Any | None = None,
        force_recompute: bool = False,
    ) -> LandingOptimizationResult:
        cfg = search_cfg or CandidateSearchConfig(min_separation_m=max(5.0, profile.body_length_m * 1.25))
        cache_key = build_landing_mission_cache_key(profile, evidence, cfg, screening_mode)
        if not force_recompute and cache_key in self._cache:
            cached = self._cache[cache_key]
            return LandingOptimizationResult(
                **{
                    **cached.to_dict(),
                    "cache_hit": True,
                    "candidates": cached.candidates,
                    "exploratory_candidates": cached.exploratory_candidates,
                    "baselines": cached.baselines,
                    "gate_assessment": cached.gate_assessment,
                    "scientific_limitations": cached.scientific_limitations,
                }
            )

        gate = assess_landing_mission_gate(profile, evidence, screening_mode=screening_mode)

        # If UNSUPPORTED or missing strictly required terrain/vertical evidence, abstain before optimization
        run_search = True
        if gate.outcome_status == "UNSUPPORTED":
            run_search = False
        elif gate.outcome_status == "INSUFFICIENT_EVIDENCE" and not gate.exploratory_screening_permitted:
            run_search = False

        search_profile = profile
        if screening_mode == "exploratory_mapped_only" and gate.exploratory_screening_permitted:
            search_profile = replace(
                profile,
                require_terrain_evidence=False,
                require_g1_validated_detector=False,
                max_unknown_exposure_fraction=(
                    1.0 if not evidence.terrain_available else profile.max_unknown_exposure_fraction
                ),
            )

        all_evals = []
        run_stats = None
        if run_search:
            all_evals, run_stats = run_coarse_to_fine_landing_optimization(
                search_profile, evidence, cfg, cancel_token=cancel_token
            )

        baselines = evaluate_landing_baselines(
            search_profile,
            evidence,
            hazard_class_grid=hazard_class_grid,
            exact_lunaris_evaluations=all_evals,
        )

        n_rows_obs, n_cols_obs = evidence.distance_to_obstacle_m.shape
        image_span_m = min(
            float(n_cols_obs) * float(evidence.grid.cell_size_x_m),
            float(n_rows_obs) * float(evidence.grid.cell_size_y_m),
        )
        adaptive_sep_m = max(
            cfg.min_separation_m,
            profile.body_length_m * 3.0 + profile.horizontal_clearance_margin_m * 2.0,
            image_span_m * 0.18,
        )

        # Compute local boulder/obstacle density grid for diversity-aware ranking
        win_m = max(24.0, profile.body_length_m * 4.0)
        win_px = max(3, int(round(win_m / max(0.1, float(evidence.grid.cell_size_x_m)))))
        obs_binary = (evidence.distance_to_obstacle_m <= 0.0).astype(np.float32)
        density_grid = uniform_filter(obs_binary, size=win_px, mode="nearest")

        def _local_density(xm: float, ym: float) -> float:
            cell = evidence.grid.projected_to_cell(xm, ym)
            if cell is None:
                return 1.0
            c, r = cell
            return float(density_grid[r, c])

        selected_evals = (
            select_spatially_distinct_top_k(
                all_evals,
                top_k=cfg.top_k,
                min_separation_m=adaptive_sep_m,
                local_density_fn=_local_density,
            )
            if all_evals
            else []
        )

        def _materialize_candidate(ev: Any, rank: int, exploratory: bool) -> LandingCandidateRecord:
            pg = build_spacecraft_geometry(profile, ev.x_m, ev.y_m, ev.theta_deg)
            b_proj, b_px, b_ll = polygon_rings_to_outputs(pg.body_polygon_m, evidence)
            buf_proj, buf_px, _ = polygon_rings_to_outputs(pg.buffered_envelope_m, evidence)
            f_proj: list[list[list[float]]] = []
            f_px: list[list[list[float]]] = []
            for _, fp in pg.foot_polygons_m:
                fp_m, fp_px, _ = polygon_rings_to_outputs(fp, evidence)
                f_proj.append(fp_m)
                f_px.append(fp_px)
            cx_px, cy_px = evidence.metric_to_pixel(ev.x_m, ev.y_m)
            c_ll = evidence.metric_to_lonlat(ev.x_m, ev.y_m)
            return LandingCandidateRecord(
                rank=rank,
                candidate_id=ev.candidate_id,
                screening_classification=(
                    "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY"
                    if exploratory
                    else "DETERMINISTIC_CANDIDATE_SCREENING"
                ),
                ranking_method="deterministic_lexicographic_2d_preliminary_no_monte_carlo",
                evaluation=ev,
                body_polygon_projected_m=b_proj,
                body_polygon_px=b_px,
                body_polygon_lunar_lon_lat_deg=b_ll,
                foot_polygons_projected_m=f_proj,
                foot_polygons_px=f_px,
                buffered_polygon_projected_m=buf_proj,
                buffered_polygon_px=buf_px,
                center_px=[round(cx_px, 3), round(cy_px, 3)],
                center_lunar_lon_lat_deg=list(c_ll) if c_ll else None,
                explanation=format_candidate_explanation(ev, is_exploratory_mapped_only=exploratory),
                limitations=gate.scientific_limitations,
            )

        official_candidates: list[LandingCandidateRecord] = []
        exploratory_candidates: list[LandingCandidateRecord] = []
        final_outcome = gate.outcome_status

        if gate.full_suitability_supported:
            if selected_evals:
                official_candidates = [_materialize_candidate(e, idx + 1, False) for idx, e in enumerate(selected_evals)]
                final_outcome = "SUPPORTED"
            else:
                final_outcome = "NO_FEASIBLE_CANDIDATE"
        else:
            # G1/G2 gaps or strict abstention -> official recommendations MUST remain empty!
            official_candidates = []
            if gate.outcome_status == "LIMITED_SCREENING_ONLY" and selected_evals:
                exploratory_candidates = [_materialize_candidate(e, idx + 1, True) for idx, e in enumerate(selected_evals)]
            elif gate.outcome_status == "LIMITED_SCREENING_ONLY" and not selected_evals:
                final_outcome = "NO_FEASIBLE_CANDIDATE"

        rej_hist, abstention_msg = summarize_no_candidate_reason_histogram(all_evals, gate)
        search_diag: dict[str, Any] = {
            "exact_checks": run_stats.total_exact_checks if run_stats else 0,
            "coarse_centers_generated": run_stats.coarse_centers_generated if run_stats else 0,
            "coarse_centers_survived": run_stats.coarse_centers_survived if run_stats else 0,
            "feasible_evaluations_count": run_stats.feasible_evaluations_count if run_stats else 0,
            "coarse_runtime_ms": run_stats.coarse_runtime_ms if run_stats else 0.0,
            "refinement_runtime_ms": run_stats.refinement_runtime_ms if run_stats else 0.0,
            "total_runtime_ms": run_stats.total_runtime_ms if run_stats else 0.0,
            "coarse_rejection_breakdown": run_stats.coarse_rejection_breakdown if run_stats else {},
            "exact_rejection_reason_histogram": rej_hist,
            "is_exhaustive_global_optimum": False,
            "search_configuration": {
                "position_step_m": cfg.position_step_m,
                "orientation_step_deg": cfg.orientation_step_deg,
                "refinement_position_step_m": cfg.refinement_position_step_m,
                "refinement_orientation_step_deg": cfg.refinement_orientation_step_deg,
                "top_k": cfg.top_k,
                "min_separation_m": cfg.min_separation_m,
                "max_exact_checks": cfg.max_exact_checks,
            },
            "abstention_summary": None if official_candidates else abstention_msg,
        }

        res = LandingOptimizationResult(
            result_id=f"lnd_{uuid.uuid4().hex[:12]}",
            analysis_id=evidence.analysis_id,
            revision_id=evidence.revision_id,
            hazard_version=evidence.hazard_version,
            mission_cache_key=cache_key,
            cache_hit=False,
            ai_inference_reexecuted=False,
            profile=profile.to_dict(),
            screening_mode=screening_mode,
            outcome_status=final_outcome,
            gate_assessment=gate,
            candidates=tuple(official_candidates),
            exploratory_candidates=tuple(exploratory_candidates),
            baselines=baselines,
            search_diagnostics=search_diag,
            coordinate_system_mode=evidence.grid.coordinate_system_mode,
            crs_id=evidence.grid.crs.crs_id if evidence.grid.crs else None,
            provenance={
                "model_id": evidence.model_id,
                "checkpoint_sha256": evidence.checkpoint_sha256,
                "inference_profile": evidence.inference_profile,
                "g1_validated": evidence.g1_validated,
                "height_available": evidence.height_available,
                "evidence_digest": evidence.evidence_digest,
                "engine_version": MISSION_ENGINE_VERSION,
            },
            scientific_limitations=gate.scientific_limitations
            + (
                "Deterministic horizontal geometry only; Stage 06D Monte Carlo P(H)/P(U) risk simulation not yet executed.",
            ),
            is_flight_certified=False,
            created_utc=datetime.now(timezone.utc).isoformat(),
        )
        self._cache[cache_key] = res
        return res

    def optimize_from_session(
        self,
        session: Any,
        profile: SpacecraftProfile,
        *,
        search_cfg: CandidateSearchConfig | None = None,
        screening_mode: LandingScreeningMode = "strict_scientific",
        cancel_token: Any | None = None,
        force_recompute: bool = False,
    ) -> LandingOptimizationResult:
        evidence = assemble_mission_evidence_from_session(
            session, min_hazardous_obstacle_m=profile.min_hazardous_obstacle_m
        )
        haz_grid = (
            session.uncertainty_result.propagation.propagated_hazard_grid
            if session.uncertainty_result is not None
            else session.hazard_result.classification.hazard_class_grid
        )
        return self.optimize_from_evidence(
            profile,
            evidence,
            search_cfg=search_cfg,
            screening_mode=screening_mode,
            hazard_class_grid=haz_grid,
            cancel_token=cancel_token,
            force_recompute=force_recompute,
        )
