"""Stage 06E LUNARIS COMPARE orchestrator — Baseline Audits & Multi-Scenario Comparisons (Tasks 14–18)."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Sequence

from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.comparison.baselines import run_fair_paired_baseline_comparison
from science.mission.comparison.paired_evaluation import compute_paired_exposure_difference
from science.mission.comparison.scenarios import MissionScenarioRecord, check_scenario_compatibility
from science.mission.evidence import MissionEvidenceBundle, assemble_mission_evidence_from_session
from science.mission.profiles import SpacecraftProfile
from science.mission.simulation.contracts import SamplingMethod, TouchdownDistributionSpec
from science.mission.simulation.exposure import summarize_exposure_metrics
from science.mission.simulation.geometry_evaluation import evaluate_touchdown_batch_exact
from science.mission.simulation.pipeline import TouchdownSimulationEngine
from science.mission.simulation.sampling import generate_touchdown_samples

COMPARISON_ENGINE_VERSION = "06E-v1"


def build_comparison_cache_key(payload_dict: dict[str, Any]) -> str:
    raw = json.dumps({"v": COMPARISON_ENGINE_VERSION, **payload_dict}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


class MissionComparisonEngine:
    """Runs fair paired baseline audits and cross-scenario mission comparisons."""

    def __init__(self, sim_engine: TouchdownSimulationEngine | None = None) -> None:
        self._sim = sim_engine or TouchdownSimulationEngine()
        self._cache: dict[str, dict[str, Any]] = {}

    def compare_baselines_from_session(
        self,
        session: Any,
        profile: SpacecraftProfile,
        dist: TouchdownDistributionSpec,
        *,
        search_cfg: CandidateSearchConfig | None = None,
        sample_count_override: int | None = None,
        force_recompute: bool = False,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        evidence = assemble_mission_evidence_from_session(
            session, min_hazardous_obstacle_m=profile.min_hazardous_obstacle_m
        )
        haz_grid = (
            session.uncertainty_result.propagation.propagated_hazard_grid
            if session.uncertainty_result is not None
            else session.hazard_result.classification.hazard_class_grid
        )
        n = int(sample_count_override if sample_count_override is not None else dist.sample_count)
        ck = build_comparison_cache_key(
            {
                "kind": "baseline_comparison",
                "evidence_digest": evidence.evidence_digest,
                "profile_digest": profile.canonical_digest(),
                "dist_digest": dist.canonical_digest(),
                "n": n,
            }
        )
        if not force_recompute and ck in self._cache:
            return {**self._cache[ck], "cache_hit": True, "ai_inference_reexecuted": False}

        batch = generate_touchdown_samples(dist, sample_count_override=n, seed_override=dist.seed)
        outcomes, paired_diffs = run_fair_paired_baseline_comparison(
            profile,
            evidence,
            batch,
            hazard_class_grid=haz_grid,
            search_cfg=search_cfg,
            independent_reference_available=False,
        )
        out = {
            "result_id": f"cmp_{uuid.uuid4().hex[:12]}",
            "comparison_kind": "paired_baselines",
            "analysis_id": evidence.analysis_id,
            "revision_id": evidence.revision_id,
            "hazard_version": evidence.hazard_version,
            "comparison_cache_key": ck,
            "cache_hit": False,
            "ai_inference_reexecuted": False,
            "profile": profile.to_dict(),
            "distribution": dist.to_dict(),
            "sample_metadata": batch.metadata.to_dict(),
            "baseline_outcomes": [o.to_dict() for o in outcomes],
            "paired_differences": paired_diffs,
            "scientific_limitations": [
                "Compares mapped-evidence conditional exposure under shared assumed touchdown offsets ONLY.",
                "Does NOT establish true physical safety percentage improvements or G5 held-out terrain pass.",
            ],
            "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
        self._cache[ck] = out
        return out

    def compare_scenarios_from_session(
        self,
        session: Any,
        scenarios: Sequence[MissionScenarioRecord],
        *,
        scenario_specs: Sequence[tuple[SpacecraftProfile, TouchdownDistributionSpec, CandidateSearchConfig]],
        target_pose_xy_theta: tuple[float, float, float] | None = None,
        sampling_method: SamplingMethod = "monte_carlo",
        seed: int = 42,
        sample_count: int = 1000,
        force_recompute: bool = False,
    ) -> dict[str, Any]:
        """Compare multiple immutable mission scenarios fairly using shared standard-normal realizations."""
        t0 = time.perf_counter()
        scen_list = list(scenarios)
        compatible, compat_warnings = check_scenario_compatibility(scen_list)

        ck = build_comparison_cache_key(
            {
                "kind": "multi_scenario",
                "scenario_digests": [s.scenario_digest for s in scen_list],
                "target_pose": list(target_pose_xy_theta) if target_pose_xy_theta else None,
                "method": sampling_method,
                "seed": seed,
                "n": sample_count,
            }
        )
        if not force_recompute and ck in self._cache:
            return {**self._cache[ck], "cache_hit": True, "ai_inference_reexecuted": False}

        # Shared standard-normal draw reused cleanly across every scenario so paired comparisons remain low-variance!
        base_dist = TouchdownDistributionSpec(
            distribution_id="shared_comparison_stdnorm",
            sigma_x_m=1.0,
            sigma_y_m=1.0,
            seed=seed,
            sampling_method=sampling_method,
            sample_count=sample_count,
        )
        shared_std = generate_touchdown_samples(base_dist, sample_count_override=sample_count, seed_override=seed)

        entries: list[dict[str, Any]] = []
        raw_results: list[Any] = []
        for s_rec, (prof, dist_s, srch_s) in zip(scen_list, scenario_specs):
            ev_s = assemble_mission_evidence_from_session(
                session, min_hazardous_obstacle_m=prof.min_hazardous_obstacle_m
            )
            sim_res = self._sim.simulate_from_evidence(
                prof,
                ev_s,
                dist_s,
                stage_mode="screening",
                screening_mode=s_rec.screening_mode,
                search_cfg=srch_s,
                custom_poses_xy_theta=[target_pose_xy_theta] if target_pose_xy_theta else None,
                screening_samples_override=sample_count,
                session=session,
            )
            pool = sim_res.candidates or sim_res.exploratory_candidates
            top = pool[0] if pool else None
            pose = (top.x_m, top.y_m, top.theta_deg) if top else None

            raw_paired = None
            paired_exp = None
            if pose is not None:
                from science.mission.simulation.distributions import transform_standard_normal_variates

                dx_m, dy_m, dth = transform_standard_normal_variates(shared_std.z_xy, shared_std.z_theta, dist_s)
                raw_paired = evaluate_touchdown_batch_exact(
                    prof, ev_s, pose[0], pose[1], pose[2], dx_m, dy_m, dth, evaluate_terrain_per_sample=True
                )
                paired_exp = summarize_exposure_metrics(raw_paired, sampling_method=sampling_method).to_dict()
            raw_results.append((s_rec.label, raw_paired))

            entries.append(
                {
                    "scenario_id": s_rec.scenario_id,
                    "label": s_rec.label,
                    "scenario_digest": s_rec.scenario_digest,
                    "profile_id": prof.profile_id,
                    "body_width_m": prof.body_width_m,
                    "body_length_m": prof.body_length_m,
                    "clearance_margin_m": prof.horizontal_clearance_margin_m,
                    "min_hazardous_obstacle_m": prof.min_hazardous_obstacle_m,
                    "sigma_x_m": dist_s.sigma_x_m,
                    "sigma_y_m": dist_s.sigma_y_m,
                    "orientation_sigma_deg": dist_s.orientation_sigma_deg,
                    "outcome_status": sim_res.outcome_status,
                    "abstained": top is None,
                    "selected_pose_xy_theta": list(pose) if pose else None,
                    "nominal_clearance_m": top.nominal_evaluation["nominal_clearance_m"] if top else None,
                    "retained_candidates_count": len(pool),
                    "p_h": paired_exp["p_h"] if paired_exp else None,
                    "p_u": paired_exp["p_u"] if paired_exp else None,
                    "p_h_or_u": paired_exp["p_h_or_u"] if paired_exp else None,
                    "exposure_summary": paired_exp,
                    "runtime_ms": sim_res.runtime_ms,
                    "scientific_limitations": list(s_rec.scientific_limitations),
                }
            )

        paired_vs_first: list[dict[str, Any]] = []
        if len(raw_results) >= 2:
            ref_lbl, ref_raw = raw_results[0]
            for lbl, cur_raw in raw_results[1:]:
                paired_vs_first.append(
                    compute_paired_exposure_difference(
                        lbl, cur_raw, ref_lbl, ref_raw, sampling_method=sampling_method
                    )
                )

        out = {
            "result_id": f"cmp_{uuid.uuid4().hex[:12]}",
            "comparison_kind": "multi_scenario",
            "analysis_id": session.analysis_id,
            "revision_id": scen_list[0].revision_id if scen_list else "rev_0000_ai_baseline",
            "comparison_cache_key": ck,
            "cache_hit": False,
            "ai_inference_reexecuted": False,
            "evidence_compatible": compatible,
            "compatibility_warnings": compat_warnings,
            "shared_standard_normal_digest": shared_std.metadata.standard_normal_digest,
            "sample_count": sample_count,
            "sampling_method": sampling_method,
            "scenario_entries": entries,
            "paired_differences": paired_vs_first,
            "scientific_limitations": [
                "Scenarios differ strictly by explicitly disclosed spacecraft/distribution parameters using shared standard-normal draws.",
                "Zero claims of percentage improvement in physical lunar landing success.",
            ],
            "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
        self._cache[ck] = out
        return out
