"""Stage 06D Two-Stage Conditional Touchdown Simulation Engine & Caching (Tasks 10–13)."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.compatibility import assess_landing_mission_gate
from science.mission.contracts import LandingScreeningMode
from science.mission.evidence import MissionEvidenceBundle, assemble_mission_evidence_from_session
from science.mission.footprint import evaluate_footprint_constraints
from science.mission.geometry import build_spacecraft_geometry, polygon_rings_to_outputs
from science.mission.optimization import run_coarse_to_fine_landing_optimization
from science.mission.profiles import SpacecraftProfile
from science.mission.ranking import select_spatially_distinct_top_k
from science.mission.simulation.contracts import (
    SIMULATION_ENGINE_VERSION,
    CandidateSimulationRecord,
    SimulationStageMode,
    TouchdownDistributionSpec,
    TouchdownSimulationResult,
)
from science.mission.simulation.convergence import build_convergence_trace
from science.mission.simulation.distributions import (
    compute_dispersion_contours,
    transform_standard_normal_variates,
)
from science.mission.simulation.exposure import summarize_exposure_metrics
from science.mission.simulation.geometry_evaluation import evaluate_touchdown_batch_exact
from science.mission.simulation.ranking import rank_simulation_candidates
from science.mission.simulation.sampling import (
    MC_FINALIST_SAMPLES,
    MC_SCREENING_SAMPLES,
    SOBOL_FINALIST_SAMPLES,
    SOBOL_SCREENING_SAMPLES,
    TouchdownSampleBatch,
    generate_touchdown_samples,
)
from science.mission.simulation.sensitivity import run_touchdown_sensitivity_suite
from science.mission.simulation.touchdown import run_candidate_touchdown_samples


def build_simulation_cache_key(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    dist: TouchdownDistributionSpec,
    stage_mode: SimulationStageMode,
    screening_mode: LandingScreeningMode,
    screening_n: int,
    finalist_n: int,
    custom_poses: Sequence[tuple[float, float, float]] | None = None,
    include_sensitivity: bool = False,
    search_cfg: CandidateSearchConfig | None = None,
) -> str:
    """Versioned simulation cache key isolated from display state & AI inference."""
    payload = {
        "engine_version": SIMULATION_ENGINE_VERSION,
        "evidence_digest": evidence.evidence_digest,
        "checkpoint_sha256": evidence.checkpoint_sha256,
        "inference_profile": evidence.inference_profile,
        "revision_id": evidence.revision_id,
        "hazard_version": evidence.hazard_version,
        "profile_digest": profile.canonical_digest(),
        "distribution_digest": dist.canonical_digest(),
        "stage_mode": stage_mode,
        "screening_mode": screening_mode,
        "screening_n": screening_n,
        "finalist_n": finalist_n,
        "custom_poses": [[round(x, 3), round(y, 3), round(t, 2)] for x, y, t in custom_poses]
        if custom_poses
        else None,
        "search_cfg": (
            {
                "pos": search_cfg.position_step_m,
                "ang": search_cfg.orientation_step_deg,
                "max_checks": search_cfg.max_exact_checks,
                "top_k": search_cfg.top_k,
            }
            if search_cfg
            else None
        ),
        "include_sensitivity": include_sensitivity,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]


class TouchdownSimulationEngine:
    """Stateful conditional touchdown simulation orchestrator with two-stage screening -> finalist."""

    def __init__(self) -> None:
        self._cache: dict[str, TouchdownSimulationResult] = {}

    def simulate_from_evidence(
        self,
        profile: SpacecraftProfile,
        evidence: MissionEvidenceBundle,
        dist: TouchdownDistributionSpec,
        *,
        stage_mode: SimulationStageMode = "two_stage",
        screening_mode: LandingScreeningMode = "strict_scientific",
        search_cfg: CandidateSearchConfig | None = None,
        custom_poses_xy_theta: Sequence[tuple[float, float, float]] | None = None,
        screening_samples_override: int | None = None,
        finalist_samples_override: int | None = None,
        include_sensitivity: bool = False,
        session: Any | None = None,
        cancel_token: Any | None = None,
        progress_cb: Callable[[float, str], None] | None = None,
        force_recompute: bool = False,
    ) -> TouchdownSimulationResult:
        t0 = time.perf_counter()
        if dist.sampling_method == "sobol":
            scr_n = int(screening_samples_override or min(dist.sample_count, SOBOL_SCREENING_SAMPLES))
            fin_n = int(finalist_samples_override or (dist.sample_count if stage_mode != "two_stage" else SOBOL_FINALIST_SAMPLES))
        else:
            scr_n = int(screening_samples_override or (dist.sample_count if stage_mode == "screening" else MC_SCREENING_SAMPLES))
            fin_n = int(finalist_samples_override or (dist.sample_count if stage_mode == "finalist" else MC_FINALIST_SAMPLES))

        if stage_mode == "screening":
            fin_n = scr_n
        elif stage_mode == "finalist":
            scr_n = fin_n

        cfg = search_cfg or CandidateSearchConfig(
            position_step_m=1.0,
            orientation_step_deg=15.0,
            top_k=5,
            min_separation_m=max(6.0, profile.body_length_m * 1.25),
            max_exact_checks=1200,
        )
        cache_key = build_simulation_cache_key(
            profile,
            evidence,
            dist,
            stage_mode,
            screening_mode,
            scr_n,
            fin_n,
            custom_poses=custom_poses_xy_theta,
            include_sensitivity=include_sensitivity,
            search_cfg=cfg,
        )
        if not force_recompute and cache_key in self._cache:
            cached = self._cache[cache_key]
            return TouchdownSimulationResult(
                **{
                    **cached.__dict__,
                    "cache_hit": True,
                    "ai_inference_reexecuted": False,
                }
            )

        if progress_cb:
            progress_cb(0.05, "Assessing compatibility & scientific gates")

        gate = assess_landing_mission_gate(profile, evidence, screening_mode=screening_mode)

        def _empty_result(status_out: str, scr_meta: Any) -> TouchdownSimulationResult:
            res = TouchdownSimulationResult(
                result_id=f"sim_{uuid.uuid4().hex[:12]}",
                analysis_id=evidence.analysis_id,
                revision_id=evidence.revision_id,
                hazard_version=evidence.hazard_version,
                simulation_cache_key=cache_key,
                cache_hit=False,
                ai_inference_reexecuted=False,
                profile=profile.to_dict(),
                distribution=dist,
                stage_mode=stage_mode,
                screening_sample_count=scr_n,
                finalist_sample_count=fin_n,
                sample_metadata=scr_meta,
                finalist_sample_metadata=None,
                screening_mode=screening_mode,
                outcome_status=status_out,
                gate_assessment=gate.to_dict(),
                candidates=(),
                exploratory_candidates=(),
                pareto_frontier_ids=(),
                sensitivity_runs=[],
                runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                diagnostics={
                    "screening_selection_bias_note": "No candidates reached finalist sampling due to gate abstention.",
                },
                coordinate_system_mode=evidence.grid.coordinate_system_mode,
                crs_id=evidence.grid.crs.crs_id if evidence.grid.crs else None,
                provenance={
                    "model_id": evidence.model_id,
                    "checkpoint_sha256": evidence.checkpoint_sha256,
                    "inference_profile": evidence.inference_profile,
                    "g1_validated": evidence.g1_validated,
                    "height_available": evidence.height_available,
                    "evidence_digest": evidence.evidence_digest,
                    "engine_version": SIMULATION_ENGINE_VERSION,
                },
                scientific_limitations=gate.scientific_limitations
                + (
                    "Conditional simulation evaluates mapped obstacles & unknown masks ONLY under user-assumed dispersion.",
                ),
                is_flight_certified=False,
                created_utc=datetime.now(timezone.utc).isoformat(),
            )
            self._cache[cache_key] = res
            return res

        # Pre-generate shared screening batch for provenance even when abstaining
        scr_batch = generate_touchdown_samples(dist, sample_count_override=scr_n, seed_override=dist.seed)

        if (not gate.full_suitability_supported) and (
            gate.outcome_status in ("UNSUPPORTED", "INSUFFICIENT_EVIDENCE") or screening_mode == "strict_scientific"
        ):
            return _empty_result(gate.outcome_status, scr_batch.metadata)

        # Resolve candidate pool (either explicit custom poses or bounded coarse-to-fine nominal survivors)
        opt_stats = None
        if custom_poses_xy_theta:
            nominal_evals = [
                evaluate_footprint_constraints(profile, evidence, xm, ym, th)
                for (xm, ym, th) in custom_poses_xy_theta[: cfg.top_k]
            ]
        else:
            if progress_cb:
                progress_cb(0.15, "Selecting nominal candidate poses")
            all_evals, opt_stats = run_coarse_to_fine_landing_optimization(
                profile, evidence, cfg, cancel_token=cancel_token
            )
            feas_nominal = [e for e in all_evals if e.feasible]
            nominal_evals = select_spatially_distinct_top_k(
                feas_nominal, top_k=cfg.top_k, min_separation_m=cfg.min_separation_m
            )

        if not nominal_evals:
            return _empty_result("NO_FEASIBLE_CANDIDATE", scr_batch.metadata)

        # Stage 1: Evaluate shared screening samples across finalists
        def _eval_batch_for_candidate(nom_ev: Any, batch: TouchdownSampleBatch) -> CandidateSimulationRecord:
            if cancel_token is not None:
                cancel_token.check()
            raw_res, rendered_pts = run_candidate_touchdown_samples(
                profile,
                evidence,
                nom_ev.x_m,
                nom_ev.y_m,
                nom_ev.theta_deg,
                batch,
                evaluate_terrain_per_sample=True,
                max_rendered_samples=min(300, batch.metadata.sample_count),
            )
            sobol_reps = None
            if dist.sampling_method == "sobol" and len(batch.scramble_batches_xy_theta) > 1:
                sobol_reps = []
                for rx, ry, rth in batch.scramble_batches_xy_theta:
                    sobol_reps.append(
                        evaluate_touchdown_batch_exact(
                            profile,
                            evidence,
                            nom_ev.x_m,
                            nom_ev.y_m,
                            nom_ev.theta_deg,
                            rx,
                            ry,
                            rth,
                            evaluate_terrain_per_sample=False,
                        )
                    )
            exp = summarize_exposure_metrics(
                raw_res,
                sampling_method=dist.sampling_method,
                sobol_replicates=sobol_reps,
            )
            conv = build_convergence_trace(raw_res, sampling_method=dist.sampling_method)
            contours = compute_dispersion_contours(nom_ev.x_m, nom_ev.y_m, dist, evidence)
            pg = build_spacecraft_geometry(profile, nom_ev.x_m, nom_ev.y_m, nom_ev.theta_deg)
            _, b_px, _ = polygon_rings_to_outputs(pg.body_polygon_m, evidence)
            _, buf_px, _ = polygon_rings_to_outputs(pg.buffered_envelope_m, evidence)
            f_px = [polygon_rings_to_outputs(fp, evidence)[1] for _, fp in pg.foot_polygons_m]
            cx_px, cy_px = evidence.metric_to_pixel(nom_ev.x_m, nom_ev.y_m)
            c_ll = evidence.metric_to_lonlat(nom_ev.x_m, nom_ev.y_m)

            sc_label = (
                "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY"
                if not gate.full_suitability_supported
                else "DETERMINISTIC_AND_CONDITIONAL_SIMULATION"
            )
            ci_txt = (
                f"95% Wilson [{exp.intervals['p_h_or_u'].lower*100:.2f}%, {exp.intervals['p_h_or_u'].upper*100:.2f}%]"
                if exp.intervals
                else f"Sobol scramble std={exp.sobol_variability['p_h_or_u'].std_dev*100:.3f}%"
                if exp.sobol_variability
                else ""
            )
            expl = (
                f"[{sc_label}] Under assumed {dist.sampling_method} (N={exp.sample_count}, sigma=({dist.sigma_x_m}m, {dist.sigma_y_m}m)): "
                f"P(H)={exp.p_h*100:.2f}% ({exp.h_count}), P(U)={exp.p_u*100:.2f}% ({exp.u_count}), "
                f"P(H ∪ U)={exp.p_h_or_u*100:.2f}% ({exp.h_or_u_count}) {ci_txt}; median clearance {exp.clearance_quantiles.median_m:.2f} m."
            )
            return CandidateSimulationRecord(
                candidate_id=nom_ev.candidate_id,
                risk_rank=None,
                pareto_optimal=False,
                screening_classification=sc_label,
                x_m=nom_ev.x_m,
                y_m=nom_ev.y_m,
                theta_deg=nom_ev.theta_deg,
                center_px=[round(cx_px, 2), round(cy_px, 2)],
                center_lunar_lon_lat_deg=list(c_ll) if c_ll else None,
                body_polygon_px=b_px,
                foot_polygons_px=f_px,
                buffered_polygon_px=buf_px,
                nominal_evaluation=nom_ev.to_dict(),
                exposure=exp,
                dispersion_contours=contours,
                full_sample_count=exp.sample_count,
                rendered_sample_count=len(rendered_pts),
                rendered_samples=rendered_pts,
                convergence_trace=conv,
                explanation=expl,
            )

        if progress_cb:
            progress_cb(0.35, f"Running screening evaluation (N={scr_n})")
        screening_records = [_eval_batch_for_candidate(ev, scr_batch) for ev in nominal_evals]
        screening_ranked = rank_simulation_candidates(screening_records)

        final_batch: TouchdownSampleBatch | None = None
        if stage_mode == "two_stage" and fin_n != scr_n:
            # Independently seeded shared finalist batch (eliminates screening selection bias!)
            fin_seed = int(dist.seed) + 7919
            final_batch = generate_touchdown_samples(dist, sample_count_override=fin_n, seed_override=fin_seed)
            top_ids = {r.candidate_id for r in screening_ranked[: cfg.top_k]}
            fin_nominals = [ev for ev in nominal_evals if ev.candidate_id in top_ids]
            final_records = []
            for idx_f, ev in enumerate(fin_nominals):
                if progress_cb:
                    progress_cb(0.55 + 0.35 * ((idx_f + 1) / max(1, len(fin_nominals))), f"Finalist N={fin_n} candidate {idx_f+1}/{len(fin_nominals)}")
                final_records.append(_eval_batch_for_candidate(ev, final_batch))
            ranked = rank_simulation_candidates(final_records)
            active_batch = final_batch
        else:
            ranked = screening_ranked
            active_batch = scr_batch

        pareto_ids = compute_pareto_frontier_ids_from_ranked(ranked)

        sensitivity_runs: list[dict[str, Any]] = []
        if include_sensitivity and ranked:
            if progress_cb:
                progress_cb(0.92, "Computing sensitivity suite on shared normal variates")
            top = ranked[0]
            sensitivity_runs = run_touchdown_sensitivity_suite(
                session,
                evidence,
                profile,
                dist,
                (top.x_m, top.y_m, top.theta_deg),
                active_batch,
            )

        official_cands = tuple(ranked) if gate.full_suitability_supported else ()
        exploratory_cands = () if gate.full_suitability_supported else tuple(ranked)
        final_status = "SUPPORTED" if gate.full_suitability_supported else gate.outcome_status

        res = TouchdownSimulationResult(
            result_id=f"sim_{uuid.uuid4().hex[:12]}",
            analysis_id=evidence.analysis_id,
            revision_id=evidence.revision_id,
            hazard_version=evidence.hazard_version,
            simulation_cache_key=cache_key,
            cache_hit=False,
            ai_inference_reexecuted=False,
            profile=profile.to_dict(),
            distribution=dist,
            stage_mode=stage_mode,
            screening_sample_count=scr_n,
            finalist_sample_count=fin_n,
            sample_metadata=scr_batch.metadata,
            finalist_sample_metadata=final_batch.metadata if final_batch else None,
            screening_mode=screening_mode,
            outcome_status=final_status,
            gate_assessment=gate.to_dict(),
            candidates=official_cands,
            exploratory_candidates=exploratory_cands,
            pareto_frontier_ids=pareto_ids,
            sensitivity_runs=sensitivity_runs,
            runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            diagnostics={
                "stage_mode": stage_mode,
                "independent_finalist_seed_used": final_batch.metadata.seed if final_batch else None,
                "screening_selection_bias_note": (
                    "Finalist estimates evaluated on independent seed batch (seed+7919) shared identically across top candidates."
                    if final_batch
                    else "Single-stage shared sample evaluation."
                ),
                "nominal_pool_count": len(nominal_evals),
                "search_configuration": {
                    "position_step_m": cfg.position_step_m,
                    "orientation_step_deg": cfg.orientation_step_deg,
                    "refinement_position_step_m": cfg.refinement_position_step_m,
                    "refinement_orientation_step_deg": cfg.refinement_orientation_step_deg,
                    "max_exact_checks": cfg.max_exact_checks,
                    "custom_poses_used": bool(custom_poses_xy_theta),
                },
                "candidate_domain": {
                    "coarse_centers_generated": opt_stats.coarse_centers_generated if opt_stats else len(nominal_evals),
                    "coarse_centers_survived": opt_stats.coarse_centers_survived if opt_stats else len(nominal_evals),
                    "total_exact_checks": opt_stats.total_exact_checks if opt_stats else len(nominal_evals),
                    "is_exhaustive_global_optimum": False,
                },
            },
            coordinate_system_mode=evidence.grid.coordinate_system_mode,
            crs_id=evidence.grid.crs.crs_id if evidence.grid.crs else None,
            provenance={
                "model_id": evidence.model_id,
                "checkpoint_sha256": evidence.checkpoint_sha256,
                "inference_profile": evidence.inference_profile,
                "g1_validated": evidence.g1_validated,
                "height_available": evidence.height_available,
                "evidence_digest": evidence.evidence_digest,
                "engine_version": SIMULATION_ENGINE_VERSION,
            },
            scientific_limitations=gate.scientific_limitations
            + (
                "Conditional H/U exposure depends strictly on mapped evidence and assumed dispersion; NOT physical mission probability.",
            ),
            is_flight_certified=False,
            created_utc=datetime.now(timezone.utc).isoformat(),
        )
        self._cache[cache_key] = res
        return res

    def simulate_from_session(
        self,
        session: Any,
        profile: SpacecraftProfile,
        dist: TouchdownDistributionSpec,
        **kwargs: Any,
    ) -> TouchdownSimulationResult:
        evidence = assemble_mission_evidence_from_session(
            session, min_hazardous_obstacle_m=profile.min_hazardous_obstacle_m
        )
        return self.simulate_from_evidence(profile, evidence, dist, session=session, **kwargs)


def compute_pareto_frontier_ids_from_ranked(ranked: Sequence[CandidateSimulationRecord]) -> tuple[str, ...]:
    return tuple(r.candidate_id for r in ranked if r.pareto_optimal)
