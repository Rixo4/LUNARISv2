"""Stage 06A/06B/06C Application Service coordinating profiles, jobs, caching & persistence (Tasks 22–24)."""
from __future__ import annotations

import hashlib
import math
from typing import Any

from fastapi import HTTPException, status

from backend.repositories.base import AnalysisRepository
from backend.repositories.mission_repo import MissionResultRepository
from backend.services.artifact_service import ArtifactService
from backend.services.job_service import JobService
from backend.services.science_service import ScienceCoordinatorService
from science.geospatial.crs import build_projection
from science.integration.contracts import dump_strict_json
from science.mission import (
    BUILTIN_LANDER_PROFILES,
    BUILTIN_ROVER_PROFILES,
    CandidateSearchConfig,
    LandingFootSpec,
    LandingMissionEngine,
    RoverPathfinderEngine,
    RoverProfile,
    SpacecraftProfile,
    get_builtin_mission_profile,
    list_builtin_mission_profiles,
)
from science.mission.comparison import (
    MissionComparisonEngine,
    MissionScenarioRecord,
    build_scenario_record,
    duplicate_scenario_with_changes,
)
from science.mission.advanced import (
    assess_height_aware_underbody_clearance,
    audit_g3_to_g6_gates,
    build_residual_population_exposure_summary,
    build_unified_mission_explanation,
    build_unified_mission_provenance,
    evaluate_mission_staleness,
)
from science.mission.evidence import assemble_mission_evidence_from_session
from science.mission.simulation import TouchdownDistributionSpec, TouchdownSimulationEngine
from science.reconstruction import discover_advanced_capabilities
from science.schemas.contracts import make_lunar_feature_collection


def resolve_distribution_spec(payload: dict[str, Any]) -> TouchdownDistributionSpec:
    d_raw = payload.get("distribution") or {}
    try:
        return TouchdownDistributionSpec(
            distribution_id=str(d_raw.get("distribution_id", "illustrative_bivariate_gaussian_2m")),
            mean_x_m=float(d_raw.get("mean_x_m", 0.0)),
            mean_y_m=float(d_raw.get("mean_y_m", 0.0)),
            sigma_x_m=float(d_raw.get("sigma_x_m", 2.0)),
            sigma_y_m=float(d_raw.get("sigma_y_m", 2.0)),
            rho_xy=float(d_raw.get("rho_xy", 0.0)),
            orientation_sigma_deg=float(d_raw.get("orientation_sigma_deg", 0.0)),
            nominal_orientation_deg=float(d_raw.get("nominal_orientation_deg", 0.0)),
            seed=int(d_raw.get("seed", 42)),
            sampling_method=d_raw.get("sampling_method", "monte_carlo"),
            sample_count=int(d_raw.get("sample_count", 1000)),
            sobol_scramble_replicates=int(d_raw.get("sobol_scramble_replicates", 4)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def resolve_spacecraft_profile(payload: dict[str, Any]) -> SpacecraftProfile:
    cp = payload.get("custom_profile")
    pid = payload.get("profile_id")
    if cp:
        feet_raw = cp.get("landing_feet")
        if feet_raw is None:
            # Synthesize symmetric quad feet matching body span unless explicitly omitted
            hw = 0.5 * float(cp["body_width_m"]) + 0.25
            hl = 0.5 * float(cp["body_length_m"]) + 0.25
            feet = (
                LandingFootSpec("leg_fl", -hw, hl, "circle", radius_m=0.25),
                LandingFootSpec("leg_fr", hw, hl, "circle", radius_m=0.25),
                LandingFootSpec("leg_rl", -hw, -hl, "circle", radius_m=0.25),
                LandingFootSpec("leg_rr", hw, -hl, "circle", radius_m=0.25),
            )
        else:
            feet = tuple(LandingFootSpec(**f) for f in feet_raw)
        poly_loc = (
            tuple((float(p[0]), float(p[1])) for p in cp["body_polygon_local_m"])
            if cp.get("body_polygon_local_m")
            else None
        )
        return SpacecraftProfile(
            profile_id=str(cp.get("profile_id", "custom_lander")),
            display_name=str(cp.get("display_name", "Custom Lander (Illustrative)")),
            body_shape=cp.get("body_shape", "rectangle"),
            body_width_m=float(cp["body_width_m"]),
            body_length_m=float(cp["body_length_m"]),
            body_polygon_local_m=poly_loc,
            landing_feet=feet,
            horizontal_clearance_margin_m=float(cp.get("horizontal_clearance_margin_m", 1.0)),
            max_slope_deg=float(cp.get("max_slope_deg", 10.0)),
            max_roughness_m=cp.get("max_roughness_m", 1.0),
            min_hazardous_obstacle_m=float(cp.get("min_hazardous_obstacle_m", 2.0)),
            min_observation_coverage_fraction=float(cp.get("min_observation_coverage_fraction", 0.95)),
            require_clear_visibility=bool(cp.get("require_clear_visibility", True)),
            require_terrain_evidence=bool(cp.get("require_terrain_evidence", True)),
            require_vertical_clearance_evidence=bool(cp.get("require_vertical_clearance_evidence", False)),
            require_g1_validated_detector=bool(cp.get("require_g1_validated_detector", True)),
            max_mapped_exposure_fraction=float(cp.get("max_mapped_exposure_fraction", 0.0)),
            max_unknown_exposure_fraction=float(cp.get("max_unknown_exposure_fraction", 0.0)),
            position_sigma_m=float(cp.get("position_sigma_m", 2.0)),
            orientation_sigma_deg=float(cp.get("orientation_sigma_deg", 5.0)),
        )
    if pid and pid in BUILTIN_LANDER_PROFILES:
        return BUILTIN_LANDER_PROFILES[pid]
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unknown lander profile_id '{pid}' and no custom_profile provided.",
    )


def resolve_rover_profile(payload: dict[str, Any]) -> RoverProfile:
    cp = payload.get("custom_profile")
    pid = payload.get("profile_id")
    if cp:
        return RoverProfile(
            profile_id=str(cp.get("profile_id", "custom_rover")),
            display_name=str(cp.get("display_name", "Custom Surface Rover (Illustrative)")),
            rover_width_m=float(cp["rover_width_m"]),
            rover_length_m=float(cp["rover_length_m"]),
            horizontal_clearance_m=float(cp.get("horizontal_clearance_m", 0.5)),
            min_hazardous_obstacle_m=float(cp.get("min_hazardous_obstacle_m", 2.0)),
            max_slope_deg=float(cp.get("max_slope_deg", 12.0)),
            max_roughness_m=cp.get("max_roughness_m", 1.2),
            require_terrain_evidence=bool(cp.get("require_terrain_evidence", True)),
            require_g1_validated_detector=bool(cp.get("require_g1_validated_detector", True)),
            unknown_terrain_policy=cp.get("unknown_terrain_policy", "BLOCKED"),
            connectivity=int(cp.get("connectivity", 8)),  # type: ignore[arg-type]
            slope_penalty_weight=float(cp.get("slope_penalty_weight", 0.08)),
            roughness_penalty_weight=float(cp.get("roughness_penalty_weight", 0.25)),
            obstacle_proximity_penalty_weight=float(cp.get("obstacle_proximity_penalty_weight", 0.40)),
            allow_segment_smoothing=bool(cp.get("allow_segment_smoothing", True)),
        )
    if pid and pid in BUILTIN_ROVER_PROFILES:
        return BUILTIN_ROVER_PROFILES[pid]
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unknown rover profile_id '{pid}' and no custom_profile provided.",
    )


def resolve_session_point_to_xy_m(session: Any, pt: dict[str, Any], *, label: str) -> tuple[float, float]:
    """Resolve user `(x_m, y_m)` or `(px, py)` or `(lon_deg, lat_deg)` cleanly into grid projected metric coordinates."""
    if pt.get("x_m") is not None and pt.get("y_m") is not None:
        xm, ym = float(pt["x_m"]), float(pt["y_m"])
        if not (math.isfinite(xm) and math.isfinite(ym)):
            raise HTTPException(status_code=400, detail=f"Non-finite {label} projected coordinates.")
        return xm, ym

    src = session.source_raster
    grid = session.hazard_result.evidence.grid
    if pt.get("px") is not None and pt.get("py") is not None:
        px, py = float(pt["px"]), float(pt["py"])
        if not (math.isfinite(px) and math.isfinite(py)):
            raise HTTPException(status_code=400, detail=f"Non-finite {label} pixel coordinates.")
        if src.georeferenced and src.transform is not None:
            xm, ym = src.transform.forward(px, py, offset="corner")
            return float(xm), float(ym)
        gsd = src.nominal_gsd_m_per_px or grid.cell_size_x_m
        return float(px * gsd), float(-py * gsd)

    if pt.get("lon_deg") is not None and pt.get("lat_deg") is not None:
        if grid.coordinate_system_mode != "lunar_georeferenced" or grid.crs is None:
            raise HTTPException(
                status_code=400,
                detail=f"{label} supplied lunar lon/lat coordinates, but active dataset is image-local Tier B.",
            )
        lon, lat = float(pt["lon_deg"]), float(pt["lat_deg"])
        if not (math.isfinite(lon) and math.isfinite(lat) and -90.0 <= lat <= 90.0):
            raise HTTPException(status_code=400, detail=f"Invalid lunar geographic coordinates for {label}.")
        proj = build_projection(grid.crs)
        xm, ym = proj.lonlat_to_xy(lon, lat)
        return float(xm), float(ym)

    raise HTTPException(
        status_code=400,
        detail=f"{label} must supply one finite pair of (x_m, y_m), (px, py), or (lon_deg, lat_deg).",
    )


class MissionService:
    """Orchestrates Stage 06 mission profiles, background jobs & versioned mission result persistence."""

    def __init__(
        self,
        *,
        analysis_repo: AnalysisRepository,
        mission_repo: MissionResultRepository,
        science_service: ScienceCoordinatorService,
        job_service: JobService,
        artifact_service: ArtifactService,
    ) -> None:
        self._analyses = analysis_repo
        self._missions = mission_repo
        self._science = science_service
        self._jobs = job_service
        self._artifacts = artifact_service
        self.landing_engine = LandingMissionEngine()
        self.rover_engine = RoverPathfinderEngine()
        self.simulation_engine = TouchdownSimulationEngine()
        self.comparison_engine = MissionComparisonEngine(sim_engine=self.simulation_engine)

    def list_profiles(self) -> list[dict[str, Any]]:
        return list_builtin_mission_profiles()

    def get_profile(self, profile_id: str) -> dict[str, Any]:
        prof = get_builtin_mission_profile(profile_id)
        if prof is None:
            raise HTTPException(status_code=404, detail=f"Unknown mission profile_id: {profile_id}")
        return prof

    def _require_completed_analysis(self, analysis_id: str) -> dict[str, Any]:
        row = self._analyses.get(analysis_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"Unknown analysis_id: {analysis_id}")
        if not row.get("baseline_snapshot_key") or row["execution_state"] not in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS"):
            raise HTTPException(
                status_code=409,
                detail=f"Analysis '{analysis_id}' must complete before running mission planning (state={row['execution_state']}).",
            )
        return row

    def submit_landing_job(self, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        # Validate profile + search config synchronously before queueing
        resolve_spacecraft_profile(payload)
        s_raw = payload.get("search_settings") or {}
        CandidateSearchConfig(
            position_step_m=float(s_raw.get("position_step_m", 1.0)),
            orientation_step_deg=float(s_raw.get("orientation_step_deg", 15.0)),
            refinement_position_step_m=float(s_raw.get("refinement_position_step_m", 0.5)),
            refinement_orientation_step_deg=float(s_raw.get("refinement_orientation_step_deg", 5.0)),
            top_k=int(s_raw.get("top_k", 5)),
            min_separation_m=float(s_raw.get("min_separation_m", 6.0)),
            max_exact_checks=int(s_raw.get("max_exact_checks", 2400)),
        )
        job, _ = self._jobs.enqueue_job(
            analysis_id=analysis_id,
            job_type="OPTIMIZE_LANDING",
            payload=payload,
        )
        return {
            "analysis_id": analysis_id,
            "job_id": job["job_id"],
            "mission_kind": "LANDING",
            "status": job["status"],
            "job_url": f"/v1/jobs/{job['job_id']}",
            "results_url": f"/v1/analyses/{analysis_id}/landing",
        }

    def submit_rover_job(self, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        resolve_rover_profile(payload)
        session = self._science.ensure_session_loaded(analysis_id)
        resolve_session_point_to_xy_m(session, payload["start"], label="start")
        resolve_session_point_to_xy_m(session, payload["destination"], label="destination")
        job, _ = self._jobs.enqueue_job(
            analysis_id=analysis_id,
            job_type="PLAN_ROVER_ROUTE",
            payload=payload,
        )
        return {
            "analysis_id": analysis_id,
            "job_id": job["job_id"],
            "mission_kind": "ROVER",
            "status": job["status"],
            "job_url": f"/v1/jobs/{job['job_id']}",
            "results_url": f"/v1/analyses/{analysis_id}/rover",
        }

    def persist_mission_result(
        self,
        *,
        analysis_id: str,
        mission_kind: str,
        profile_id: str,
        job_id: str | None,
        result_dict: dict[str, Any],
    ) -> dict[str, Any]:
        row = self._require_completed_analysis(analysis_id)
        rid = str(result_dict["result_id"])
        rev_id = str(result_dict["revision_id"])
        hver = int(result_dict["hazard_version"])

        raw_bytes = dump_strict_json(result_dict).encode("utf-8")
        digest = hashlib.sha256(raw_bytes).hexdigest()
        kind = "mission_landing" if mission_kind == "LANDING" else "mission_rover"
        rel_name = f"mission/{rid}_{kind}.json"
        art = self._artifacts.publish_bytes_artifact(
            analysis_id=analysis_id,
            revision_id=rev_id,
            hazard_version=hver,
            kind=kind,
            relative_name=rel_name,
            data=raw_bytes,
            media_type="application/json",
        )

        if mission_kind == "LANDING":
            summary = {
                "outcome_status": result_dict["outcome_status"],
                "screening_mode": result_dict["screening_mode"],
                "official_candidate_count": len(result_dict.get("candidates") or []),
                "exploratory_candidate_count": len(result_dict.get("exploratory_candidates") or []),
                "cache_hit": bool(result_dict.get("cache_hit", False)),
                "exact_checks": result_dict.get("search_diagnostics", {}).get("exact_checks", 0),
                "total_runtime_ms": result_dict.get("search_diagnostics", {}).get("total_runtime_ms", 0.0),
                "artifact_id": art["artifact_id"],
            }
        else:
            summary = {
                "status": result_dict["status"],
                "feasible": bool(result_dict.get("feasible", False)),
                "route_length_m": result_dict.get("route_length_m"),
                "expanded_grid_nodes": result_dict.get("expanded_grid_nodes", 0),
                "cache_hit": bool(result_dict.get("cache_hit", False)),
                "total_runtime_ms": result_dict.get("diagnostics", {}).get("total_runtime_ms", 0.0),
                "artifact_id": art["artifact_id"],
            }

        art_row = self._artifacts._repo.get(art["artifact_id"]) or {}
        storage_key = str(
            art_row.get("storage_key")
            or f"analyses/{analysis_id}/{rev_id}/h{hver}/{rel_name}"
        )

        self._missions.save(
            {
                "result_id": rid,
                "analysis_id": analysis_id,
                "project_id": str(row.get("project_id") or "proj_local_demo"),
                "owner_user_id": str(row.get("owner_user_id") or "local_demo"),
                "mission_kind": mission_kind,
                "profile_id": profile_id,
                "revision_id": rev_id,
                "hazard_version": hver,
                "mission_cache_key": str(result_dict["mission_cache_key"]),
                "status": str(result_dict.get("outcome_status") or result_dict.get("status") or "UNKNOWN"),
                "job_id": job_id,
                "summary": summary,
                "payload_storage_key": storage_key,
                "result_sha256": digest,
                "created_utc": result_dict.get("created_utc"),
            }
        )
        return {
            "result_id": rid,
            "artifact_id": art["artifact_id"],
            "result_sha256": digest,
            "summary": summary,
        }

    def list_results(self, analysis_id: str, mission_kind: str, limit: int = 25) -> dict[str, Any]:
        row = self._require_completed_analysis(analysis_id)
        cur_rev = str(row.get("active_revision_id") or "")
        cur_hver = int(row.get("hazard_version") or 1)
        rows = self._missions.list_for_analysis(analysis_id, mission_kind=mission_kind, limit=limit)
        latest_payload = None
        if rows:
            latest_payload = self.get_result_payload(analysis_id, rows[0]["result_id"], expected_kind=mission_kind)
        formatted = []
        for r in rows:
            st_info = evaluate_mission_staleness(r, current_revision_id=cur_rev, current_hazard_version=cur_hver)
            formatted.append(
                {
                    "result_id": r["result_id"],
                    "analysis_id": r["analysis_id"],
                    "mission_kind": r["mission_kind"],
                    "profile_id": r["profile_id"],
                    "revision_id": r["revision_id"],
                    "hazard_version": r["hazard_version"],
                    "mission_cache_key": r["mission_cache_key"],
                    "status": r["status"],
                    "job_id": r["job_id"],
                    "summary": r["summary"],
                    "result_sha256": r["result_sha256"],
                    "stale": st_info["stale"],
                    "staleness": st_info,
                    "created_utc": r["created_utc"],
                }
            )
        return {
            "analysis_id": analysis_id,
            "mission_kind": mission_kind,
            "active_revision_id": cur_rev,
            "active_hazard_version": cur_hver,
            "count": len(rows),
            "results": formatted,
            "latest": latest_payload,
        }

    def get_result_payload(
        self,
        analysis_id: str,
        result_id: str,
        *,
        expected_kind: str | None = None,
    ) -> dict[str, Any]:
        arow = self._require_completed_analysis(analysis_id)
        row = self._missions.get(analysis_id, result_id)
        if row is None or (expected_kind and row["mission_kind"] != expected_kind):
            raise HTTPException(status_code=404, detail=f"Unknown mission result_id: {result_id}")
        import json

        data = self._science._storage.read_bytes(row["payload_storage_key"])
        if hashlib.sha256(data).hexdigest() != row["result_sha256"]:
            raise HTTPException(status_code=500, detail="Stored mission result failed SHA-256 integrity verification.")
        payload = json.loads(data.decode("utf-8"))
        st_info = evaluate_mission_staleness(
            row,
            current_revision_id=str(arow.get("active_revision_id") or ""),
            current_hazard_version=int(arow.get("hazard_version") or 1),
        )
        payload["result_sha256"] = row["result_sha256"]
        payload["job_id"] = row["job_id"]
        payload["stale"] = st_info["stale"]
        payload["staleness"] = st_info
        return payload

    def submit_simulation_job(self, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        resolve_spacecraft_profile(payload)
        dist = resolve_distribution_spec(payload)
        for ov_k in ("screening_sample_count", "finalist_sample_count"):
            ov_v = payload.get(ov_k)
            if ov_v is not None and dist.sampling_method == "sobol" and (int(ov_v) & (int(ov_v) - 1)) != 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Sobol sampling requires exact power-of-two {ov_k} (got {ov_v}).",
                )
        s_raw = payload.get("search_settings") or {}
        CandidateSearchConfig(
            position_step_m=float(s_raw.get("position_step_m", 1.0)),
            orientation_step_deg=float(s_raw.get("orientation_step_deg", 15.0)),
            refinement_position_step_m=float(s_raw.get("refinement_position_step_m", 0.5)),
            refinement_orientation_step_deg=float(s_raw.get("refinement_orientation_step_deg", 5.0)),
            top_k=int(s_raw.get("top_k", 5)),
            min_separation_m=float(s_raw.get("min_separation_m", 6.0)),
            max_exact_checks=int(s_raw.get("max_exact_checks", 2400)),
        )
        job, _ = self._jobs.enqueue_job(
            analysis_id=analysis_id,
            job_type="SIMULATE_TOUCHDOWN",
            payload=payload,
        )
        return {
            "analysis_id": analysis_id,
            "job_id": job["job_id"],
            "mission_kind": "SIMULATION",
            "status": job["status"],
            "job_url": f"/v1/jobs/{job['job_id']}",
            "results_url": f"/v1/analyses/{analysis_id}/simulations",
        }

    def create_scenario(self, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        row = self._require_completed_analysis(analysis_id)
        profile = resolve_spacecraft_profile(payload)
        dist = resolve_distribution_spec(payload)
        s_raw = payload.get("search_settings") or {}
        srch = CandidateSearchConfig(
            position_step_m=float(s_raw.get("position_step_m", 1.0)),
            orientation_step_deg=float(s_raw.get("orientation_step_deg", 15.0)),
            refinement_position_step_m=float(s_raw.get("refinement_position_step_m", 0.5)),
            refinement_orientation_step_deg=float(s_raw.get("refinement_orientation_step_deg", 5.0)),
            top_k=int(s_raw.get("top_k", 5)),
            min_separation_m=float(s_raw.get("min_separation_m", 6.0)),
            max_exact_checks=int(s_raw.get("max_exact_checks", 2400)),
        )
        session = self._science.ensure_session_loaded(analysis_id)
        ev = assemble_mission_evidence_from_session(session, min_hazardous_obstacle_m=profile.min_hazardous_obstacle_m)
        rec = build_scenario_record(
            label=str(payload["label"]),
            dataset_id=str(row.get("dataset_id") or ""),
            evidence=ev,
            profile=profile,
            distribution=dist,
            search_cfg=srch,
            screening_mode=payload.get("screening_mode", "exploratory_mapped_only"),
            stage_mode=payload.get("stage_mode", "two_stage"),
            parent_scenario_id=payload.get("parent_scenario_id"),
            notes=str(payload.get("notes", "")),
        )
        rec_dict = rec.to_dict()
        rec_dict["project_id"] = str(row.get("project_id") or "proj_local_demo")
        rec_dict["owner_user_id"] = str(row.get("owner_user_id") or "local_demo")
        self._missions.save_scenario(rec_dict)
        return rec_dict

    def list_scenarios(self, analysis_id: str, limit: int = 50) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        rows = self._missions.list_scenarios(analysis_id, limit=limit)
        return {"analysis_id": analysis_id, "count": len(rows), "scenarios": rows}

    def submit_comparison_job(self, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        kind = payload.get("comparison_kind", "paired_baselines")
        if kind == "paired_baselines":
            resolve_spacecraft_profile(payload)
            resolve_distribution_spec(payload)
        else:
            s_ids = payload.get("scenario_ids") or []
            if len(s_ids) < 2:
                raise HTTPException(
                    status_code=400,
                    detail="multi_scenario comparison requires at least 2 saved scenario_ids.",
                )
            for sid in s_ids:
                if self._missions.get_scenario(analysis_id, str(sid)) is None:
                    raise HTTPException(status_code=404, detail=f"Unknown scenario_id '{sid}' for analysis.")
            n = int(payload.get("sample_count", 1000))
            if payload.get("sampling_method") == "sobol" and (n & (n - 1)) != 0:
                raise HTTPException(status_code=400, detail=f"Sobol sampling requires power-of-two sample_count, got {n}.")
        job, _ = self._jobs.enqueue_job(
            analysis_id=analysis_id,
            job_type="COMPARE_MISSION_SCENARIOS",
            payload=payload,
        )
        return {
            "analysis_id": analysis_id,
            "job_id": job["job_id"],
            "mission_kind": "COMPARISON",
            "status": job["status"],
            "job_url": f"/v1/jobs/{job['job_id']}",
            "results_url": f"/v1/analyses/{analysis_id}/comparisons",
        }

    def persist_sim_or_cmp_result(
        self,
        *,
        analysis_id: str,
        result_kind: str,
        profile_id: str,
        job_id: str | None,
        result_dict: dict[str, Any],
    ) -> dict[str, Any]:
        row = self._require_completed_analysis(analysis_id)
        rid = str(result_dict["result_id"])
        rev_id = str(result_dict["revision_id"])
        hver = int(result_dict.get("hazard_version") or row.get("hazard_version") or 1)
        raw_bytes = dump_strict_json(result_dict).encode("utf-8")
        digest = hashlib.sha256(raw_bytes).hexdigest()
        kind_name = "mission_simulation" if result_kind == "SIMULATION" else "mission_comparison"
        rel_name = f"mission/{rid}_{kind_name}.json"
        art = self._artifacts.publish_bytes_artifact(
            analysis_id=analysis_id,
            revision_id=rev_id,
            hazard_version=hver,
            kind=kind_name,
            relative_name=rel_name,
            data=raw_bytes,
            media_type="application/json",
        )
        if result_kind == "SIMULATION":
            summary = {
                "outcome_status": result_dict["outcome_status"],
                "screening_mode": result_dict["screening_mode"],
                "stage_mode": result_dict["stage_mode"],
                "sampling_method": result_dict["distribution"]["sampling_method"],
                "screening_sample_count": result_dict["screening_sample_count"],
                "finalist_sample_count": result_dict["finalist_sample_count"],
                "candidate_count": len(result_dict.get("candidates") or []) + len(result_dict.get("exploratory_candidates") or []),
                "runtime_ms": result_dict.get("runtime_ms", 0.0),
                "artifact_id": art["artifact_id"],
            }
            cache_key = str(result_dict["simulation_cache_key"])
            status_val = str(result_dict["outcome_status"])
        else:
            summary = {
                "comparison_kind": result_dict["comparison_kind"],
                "runtime_ms": result_dict.get("runtime_ms", 0.0),
                "artifact_id": art["artifact_id"],
            }
            cache_key = str(result_dict["comparison_cache_key"])
            status_val = "COMPLETED"

        art_row = self._artifacts._repo.get(art["artifact_id"]) or {}
        storage_key = str(art_row.get("storage_key") or f"analyses/{analysis_id}/{rev_id}/h{hver}/{rel_name}")
        self._missions.save_sim_result(
            {
                "result_id": rid,
                "analysis_id": analysis_id,
                "project_id": str(row.get("project_id") or "proj_local_demo"),
                "owner_user_id": str(row.get("owner_user_id") or "local_demo"),
                "result_kind": result_kind,
                "profile_id": profile_id,
                "revision_id": rev_id,
                "hazard_version": hver,
                "cache_key": cache_key,
                "status": status_val,
                "job_id": job_id,
                "summary": summary,
                "payload_storage_key": storage_key,
                "result_sha256": digest,
                "created_utc": result_dict.get("created_utc"),
            }
        )
        return {"result_id": rid, "artifact_id": art["artifact_id"], "result_sha256": digest, "summary": summary}

    def list_sim_or_cmp_results(self, analysis_id: str, result_kind: str, limit: int = 25) -> dict[str, Any]:
        arow = self._require_completed_analysis(analysis_id)
        cur_rev = str(arow.get("active_revision_id") or "")
        cur_hver = int(arow.get("hazard_version") or 1)
        rows = self._missions.list_sim_results(analysis_id, result_kind=result_kind, limit=limit)
        latest = self.get_sim_or_cmp_payload(analysis_id, rows[0]["result_id"], expected_kind=result_kind) if rows else None
        enriched_rows = []
        for r in rows:
            st_info = evaluate_mission_staleness(r, current_revision_id=cur_rev, current_hazard_version=cur_hver)
            enriched_rows.append({**r, "stale": st_info["stale"], "staleness": st_info})
        return {
            "analysis_id": analysis_id,
            "result_kind": result_kind,
            "active_revision_id": cur_rev,
            "active_hazard_version": cur_hver,
            "count": len(rows),
            "results": enriched_rows,
            "latest": latest,
        }

    def get_sim_or_cmp_payload(self, analysis_id: str, result_id: str, *, expected_kind: str | None = None) -> dict[str, Any]:
        arow = self._require_completed_analysis(analysis_id)
        row = self._missions.get_sim_result(analysis_id, result_id)
        if row is None or (expected_kind and row["result_kind"] != expected_kind):
            raise HTTPException(status_code=404, detail=f"Unknown {expected_kind or 'mission'} result_id: {result_id}")
        import json

        data = self._science._storage.read_bytes(row["payload_storage_key"])
        if hashlib.sha256(data).hexdigest() != row["result_sha256"]:
            raise HTTPException(status_code=500, detail="Stored simulation/comparison failed SHA-256 verification.")
        payload = json.loads(data.decode("utf-8"))
        st_info = evaluate_mission_staleness(
            row,
            current_revision_id=str(arow.get("active_revision_id") or ""),
            current_hazard_version=int(arow.get("hazard_version") or 1),
        )
        payload["result_sha256"] = row["result_sha256"]
        payload["job_id"] = row["job_id"]
        payload["stale"] = st_info["stale"]
        payload["staleness"] = st_info
        return payload

    # ---------------- Stage 06F & 06G: Capabilities, Height Clearance, Scenario Duplicate, Reports & Exports ----------------

    def get_advanced_capabilities(self, analysis_id: str) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        session = self._science.ensure_session_loaded(analysis_id)
        recs = session.revision_history.active_revision.active_records
        heights_avail = any(r.height_m is not None for r in recs) and len(recs) > 0
        solar_avail = bool(
            session.photometry_summary
            and (session.photometry_summary.get("provenance") or {}).get("solar_geometry", {}).get("available")
        )
        pop_val_status = None
        if session.population_summary and session.population_summary.get("schema_record"):
            pop_val_status = session.population_summary["schema_record"].get("validation_status")

        caps = discover_advanced_capabilities(
            solar_geometry_available=solar_avail,
            individual_heights_available=heights_avail,
            height_uncertainty_available=heights_avail,
            repeated_observations_available=False,
            repeated_observations_count=0,
            multi_illumination_fused=False,
            stereo_observations_available=False,
            population_validation_status=pop_val_status,
            dem_available=session.dem is not None,
        )
        res_pop = build_residual_population_exposure_summary(session.population_summary)
        gate_audit = audit_g3_to_g6_gates(
            g1_passed=False,
            g2_passed=False,
            independent_held_out_terrain_evaluated=False,
            stereo_available=bool(caps["stereo_stack_probe"].get("ready")),
            multi_illum_real_validated=False,
        )
        return {
            "analysis_id": analysis_id,
            "revision_id": session.revision_history.active_revision.revision_id,
            "capabilities": caps,
            "residual_population": res_pop,
            "gate_audit": gate_audit,
        }

    def check_height_aware_clearance(
        self,
        analysis_id: str,
        *,
        underbody_clearance_m: float = 1.5,
        use_synthetic_fixture: bool = False,
    ) -> dict[str, Any]:
        self._require_completed_analysis(analysis_id)
        session = self._science.ensure_session_loaded(analysis_id)
        if use_synthetic_fixture:
            synth_boulders = [
                {"boulder_id": "synth_b1", "height_m": 0.45, "height_lower_m": 0.35, "height_upper_m": 0.55},
                {"boulder_id": "synth_b2", "height_m": 1.35, "height_lower_m": 1.10, "height_upper_m": 1.65},
            ]
            out = assess_height_aware_underbody_clearance(
                synth_boulders,
                underbody_clearance_m=underbody_clearance_m,
                geometry_verified=True,
                terrain_available=True,
                vertical_reference_compatible=True,
                is_synthetic=True,
            )
            return out.to_dict()

        recs = [
            {
                "boulder_id": r.boulder_id,
                "height_m": r.height_m,
                "height_lower_m": getattr(r, "height_lower_m", None),
                "height_upper_m": getattr(r, "height_upper_m", None),
            }
            for r in session.revision_history.active_revision.active_records
        ]
        solar_avail = bool(
            session.photometry_summary
            and (session.photometry_summary.get("provenance") or {}).get("solar_geometry", {}).get("available")
        )
        out = assess_height_aware_underbody_clearance(
            recs,
            underbody_clearance_m=underbody_clearance_m,
            geometry_verified=solar_avail and any(r["height_m"] is not None for r in recs),
            terrain_available=session.dem is not None,
            vertical_reference_compatible=session.dem is not None,
            is_synthetic=False,
        )
        return out.to_dict()

    def duplicate_scenario(self, analysis_id: str, scenario_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        row = self._require_completed_analysis(analysis_id)
        sd = self._missions.get_scenario(analysis_id, scenario_id)
        if sd is None:
            raise HTTPException(status_code=404, detail=f"Unknown scenario_id '{scenario_id}' for analysis.")
        from science.mission.candidate_generation import build_candidate_search_config

        parent_rec = MissionScenarioRecord(
            scenario_id=sd["scenario_id"],
            label=sd["label"],
            dataset_id=sd.get("dataset_id"),
            analysis_id=sd.get("analysis_id"),
            revision_id=sd["revision_id"],
            checkpoint_sha256=sd.get("checkpoint_sha256"),
            inference_profile=sd["inference_profile"],
            hazard_version=int(sd["hazard_version"]),
            evidence_digest=sd["evidence_digest"],
            profile=sd["profile"],
            distribution=sd["distribution"],
            search_settings=sd["search_settings"],
            screening_mode=sd["screening_mode"],
            stage_mode=sd["stage_mode"],
            scenario_digest=sd["scenario_digest"],
            parent_scenario_id=sd.get("parent_scenario_id"),
            notes=sd.get("notes", ""),
            scientific_limitations=tuple(sd.get("scientific_limitations", [])),
            created_utc=sd.get("created_utc", ""),
        )
        prof = resolve_spacecraft_profile(payload) if (payload.get("custom_profile") or payload.get("profile_id")) else resolve_spacecraft_profile({"custom_profile": sd["profile"]})
        dist = resolve_distribution_spec(payload) if payload.get("distribution") else resolve_distribution_spec({"distribution": sd["distribution"]})
        srch = build_candidate_search_config(payload.get("search_settings") or sd["search_settings"])

        session = self._science.ensure_session_loaded(analysis_id)
        ev = assemble_mission_evidence_from_session(session, min_hazardous_obstacle_m=prof.min_hazardous_obstacle_m)
        dup = duplicate_scenario_with_changes(
            parent_rec,
            label=str(payload["label"]),
            evidence=ev,
            profile=prof,
            distribution=dist,
            search_cfg=srch,
            screening_mode=payload.get("screening_mode"),
            stage_mode=payload.get("stage_mode"),
            notes=str(payload.get("notes", "")),
        )
        dup_d = dup.to_dict()
        dup_d["project_id"] = str(row.get("project_id") or "proj_local_demo")
        dup_d["owner_user_id"] = str(row.get("owner_user_id") or "local_demo")
        self._missions.save_scenario(dup_d)
        return dup_d

    def get_mission_overview(self, analysis_id: str) -> dict[str, Any]:
        arow = self._require_completed_analysis(analysis_id)
        adv = self.get_advanced_capabilities(analysis_id)
        landing = self.list_results(analysis_id, "LANDING", limit=5)
        rover = self.list_results(analysis_id, "ROVER", limit=5)
        sims = self.list_sim_or_cmp_results(analysis_id, "SIMULATION", limit=5)
        cmps = self.list_sim_or_cmp_results(analysis_id, "COMPARISON", limit=5)
        scens = self.list_scenarios(analysis_id, limit=25)
        latest_ref = sims["latest"] or landing["latest"] or rover["latest"]
        explanation = (
            build_unified_mission_explanation(
                result_kind="SIMULATION" if sims["latest"] else ("LANDING" if landing["latest"] else "ROVER"),
                mission_payload=latest_ref,
                capabilities=adv["capabilities"],
                staleness=latest_ref.get("staleness"),
            )
            if latest_ref
            else None
        )
        return {
            "analysis_id": analysis_id,
            "active_revision_id": arow.get("active_revision_id"),
            "active_hazard_version": int(arow.get("hazard_version") or 1),
            "landing": landing,
            "rover": rover,
            "simulations": sims,
            "comparisons": cmps,
            "scenarios": scens,
            "advanced_capabilities": adv["capabilities"],
            "residual_population": adv["residual_population"],
            "gate_audit": adv["gate_audit"],
            "unified_explanation": explanation,
        }

    def build_mission_report_bundle(self, analysis_id: str) -> dict[str, Any]:
        arow = self._require_completed_analysis(analysis_id)
        ov = self.get_mission_overview(analysis_id)
        session = self._science.ensure_session_loaded(analysis_id)
        manifest = session.manifest
        prov = build_unified_mission_provenance(
            dataset_id=str(arow.get("dataset_id") or manifest["source"].get("image_id") or ""),
            dataset_hash=manifest["source"].get("source_sha256"),
            analysis_id=analysis_id,
            model_id=manifest["model"]["model_id"],
            checkpoint_sha256=manifest["model"]["checkpoint_sha256"],
            inference_profile=manifest["inference"]["profile_id"],
            revision_id=str(ov["active_revision_id"]),
            hazard_version=int(ov["active_hazard_version"]),
            evidence_digest=str(session.revision_history.active_revision.catalogue_digest),
            terrain_gsd_m=(session.dem.nominal_gsd_m_per_px if session.dem else None),
            scientific_limitations=[
                "Conditional decision-support artifact ONLY; NOT flight certification or safe-landing guarantee.",
                "G1-G7 remain NOT_PASSED; individual boulder heights unavailable (null).",
            ],
        )
        l_latest = (ov["landing"] or {}).get("latest")
        s_latest = (ov["simulations"] or {}).get("latest")
        r_latest = (ov["rover"] or {}).get("latest")
        c_latest = (ov["comparisons"] or {}).get("latest")
        caps_entries = ov["advanced_capabilities"]["entries"]

        md_lines = [
            "# LUNARIS V3.1 — Conditional Mission Intelligence Decision-Support Report",
            "",
            "> **CRITICAL DISCLOSURE:** Ground-based conditional decision-support output ONLY. NOT flight-certified (`is_flight_certified: false`).",
            "",
            f"- **Analysis ID:** `{analysis_id}`",
            f"- **Dataset:** `{prov['dataset_id']}` | **Active Revision:** `{prov['revision_id']}` (`h{prov['hazard_version']}`)",
            f"- **Detector:** `{prov['model_id']}` (`{prov['checkpoint_sha256']}`) | Profile: `{prov['inference_profile']}`",
            f"- **Scientific Gates G1-G7:** `NOT_PASSED`",
            "",
            "## 1. Deterministic Landing Screening",
            f"- Outcome: `{(l_latest or {}).get('outcome_status', 'NOT_EXECUTED')}`"
            + (f" (stale: `{l_latest.get('stale')}`)" if l_latest else ""),
            "",
            "## 2. Conditional Touchdown Simulation",
            f"- Outcome: `{(s_latest or {}).get('outcome_status', 'NOT_EXECUTED')}`"
            + (
                f" | Method: `{s_latest.get('distribution', {}).get('sampling_method')}` | "
                f"N=`{s_latest.get('finalist_sample_count')}` | Stale: `{s_latest.get('stale')}`"
                if s_latest
                else ""
            ),
            "",
            "## 3. Rover Navigation (Pathfinder)",
            f"- Status: `{(r_latest or {}).get('status', 'NOT_EXECUTED')}`"
            + (f" | Length: `{r_latest.get('route_length_m')} m`" if r_latest and r_latest.get("route_length_m") is not None else ""),
            "",
            "## 4. Comparative Baseline / Scenario Audit",
            f"- Latest Comparison: `{(c_latest or {}).get('comparison_kind', 'NOT_EXECUTED')}`",
            "",
            "## 5. Stage 06F Advanced Capabilities Status",
        ]
        for k, v in caps_entries.items():
            md_lines.append(f"- **{v['display_name']} (`{k}`):** `{v['validation_status']}` — {v['reason']}")

        report_json = {
            "report_type": "LUNARIS_CONDITIONAL_MISSION_REPORT",
            "is_flight_certified": False,
            "scientific_gates_passed": False,
            "provenance": prov,
            "landing_summary": (l_latest or {}).get("outcome_status") if l_latest else None,
            "landing_latest": l_latest,
            "simulation_latest": s_latest,
            "rover_latest": r_latest,
            "comparison_latest": c_latest,
            "advanced_capabilities": ov["advanced_capabilities"],
            "residual_population": ov["residual_population"],
            "gate_audit": ov["gate_audit"],
        }
        return {
            "analysis_id": analysis_id,
            "report_json": report_json,
            "report_markdown": "\n".join(md_lines) + "\n",
        }

    def build_mission_export_files(self, analysis_id: str) -> dict[str, Any]:
        """Assemble Lunar-CRS mission export artifacts for inclusion inside `LUNARIS_ANALYSIS.zip` (Task 19)."""
        session = self._science.ensure_session_loaded(analysis_id)
        report_bundle = self.build_mission_report_bundle(analysis_id)
        rj = report_bundle["report_json"]
        crs_info = session.source_raster.crs.to_metadata_dict() if session.source_raster.crs else {"crs_id": "image_local", "radius_m": 1_737_400.0}
        coord_mode = session.source_raster.coordinate_system_mode
        prov = rj["provenance"]

        def _lunar_fc_from_candidates(cands: list[dict[str, Any]]) -> dict[str, Any]:
            feats = []
            for c in cands:
                coords_ll = c.get("body_polygon_lunar_lon_lat_deg") or []
                if len(coords_ll) >= 3:
                    ring = [list(pt) for pt in coords_ll]
                    if ring[0] != ring[-1]:
                        ring.append(ring[0])
                    geom: dict[str, Any] | None = {"type": "Polygon", "coordinates": [ring]}
                else:
                    geom = None
                feats.append(
                    {
                        "type": "Feature",
                        "id": c.get("candidate_id"),
                        "geometry": geom,
                        "properties": {
                            "rank": c.get("rank") or c.get("risk_rank"),
                            "x_m": c.get("x_m"),
                            "y_m": c.get("y_m"),
                            "theta_deg": c.get("theta_deg"),
                            "screening_classification": c.get("screening_classification"),
                            "foot_polygons_lunar_lon_lat_deg": c.get("foot_polygons_lunar_lon_lat_deg"),
                            "buffered_polygon_lunar_lon_lat_deg": c.get("buffered_polygon_lunar_lon_lat_deg"),
                            "nominal_clearance_m": (c.get("nominal_evaluation") or {}).get("nominal_clearance_m")
                            or c.get("nominal_clearance_m"),
                        },
                    }
                )
            return make_lunar_feature_collection(
                features=feats,
                crs_info=crs_info,
                provenance=prov,
                coordinate_system_mode=coord_mode,
            )

        l_lat = rj.get("landing_latest")
        l_cands = []
        if l_lat:
            l_cands = list(l_lat.get("candidates") or []) + list(l_lat.get("exploratory_candidates") or [])

        r_lat = rj.get("rover_latest")
        r_feats = []
        if r_lat and r_lat.get("waypoints_lunar_lon_lat_deg"):
            pts = r_lat["waypoints_lunar_lon_lat_deg"]
            if len(pts) >= 2:
                r_feats.append(
                    {
                        "type": "Feature",
                        "id": r_lat.get("result_id"),
                        "geometry": {"type": "LineString", "coordinates": [list(pt) for pt in pts]},
                        "properties": {
                            "status": r_lat.get("status"),
                            "feasible": r_lat.get("feasible"),
                            "route_length_m": r_lat.get("route_length_m"),
                            "min_clearance_m": r_lat.get("min_clearance_m"),
                            "elevation_profile_m": r_lat.get("elevation_profile_m"),
                        },
                    }
                )

        return {
            "landing_candidates_lunar.json": {
                "latest_landing": l_lat,
                "lunar_feature_collection": _lunar_fc_from_candidates(l_cands),
            },
            "rover_routes_lunar.json": {
                "latest_rover": r_lat,
                "lunar_feature_collection": make_lunar_feature_collection(
                    features=r_feats,
                    crs_info=crs_info,
                    provenance=prov,
                    coordinate_system_mode=coord_mode,
                ),
            },
            "touchdown_simulations.json": rj.get("simulation_latest"),
            "scenario_comparisons.json": rj.get("comparison_latest"),
            "advanced_capabilities.json": {
                "advanced_capabilities": rj["advanced_capabilities"],
                "residual_population": rj["residual_population"],
                "gate_audit": rj["gate_audit"],
            },
            "mission_provenance.json": prov,
            "mission_report.json": rj,
            "mission_report.md": report_bundle["report_markdown"],
        }
