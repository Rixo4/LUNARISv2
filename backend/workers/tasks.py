"""Serializable RQ & Local worker task entrypoints wrapping LunarisScienceEngine (Tasks 13 & 14)."""
from __future__ import annotations

import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from backend.core.logging import configure_logging
from backend.services.science_service import hazard_config_from_api_payload
from backend.workers.phases import ENGINE_STEP_TO_WORKER_PHASE
from science.hazards.thresholds import HazardThresholdConfig
from science.integration import CancelledExecutionError, CancellationToken, dump_strict_json
from science.uncertainty.compatibility import MissionRequirements
from science.verification import ReviewActionInput

_LOGGER = configure_logging()

# Global runtime context resolved by local in-process pool OR bootstrapped in RQ worker process
_WORKER_CONTEXT: Any | None = None
_CONTEXT_LOCK = threading.Lock()


def register_worker_context(container: Any) -> None:
    """Register initialized service container for local worker thread & RQ task execution."""
    global _WORKER_CONTEXT
    with _CONTEXT_LOCK:
        _WORKER_CONTEXT = container


def get_worker_context() -> Any:
    global _WORKER_CONTEXT
    with _CONTEXT_LOCK:
        if _WORKER_CONTEXT is None:
            # Cold standalone RQ worker process bootstrap
            from backend.core.config import BackendSettings
            from backend.api.dependencies import build_app_container

            _WORKER_CONTEXT = build_app_container(BackendSettings(), start_worker=False)
        return _WORKER_CONTEXT


def execute_job_entrypoint(job_id: str) -> dict[str, Any]:
    """RQ & Local worker serializable task entrypoint (receives `job_id: str` ONLY)."""
    ctx = get_worker_context()
    job_repo = ctx.job_repo
    analysis_repo = ctx.analysis_repo
    science = ctx.science_service
    artifacts = ctx.artifact_service

    job = job_repo.get(job_id)
    if job is None:
        raise RuntimeError(f"Unknown job_id dispatched to worker: {job_id}")
    aid = job["analysis_id"]
    jtype = job["job_type"]
    payload = job["payload"]
    is_primary_analysis = jtype == "ANALYZE_REGION"
    prior_row = analysis_repo.get(aid) or {}
    prior_execution_state = str(prior_row.get("execution_state") or "PENDING")

    if job["status"] == "CANCELLED" or job["cancel_requested"]:
        job_repo.update_progress(
            job_id,
            status="CANCELLED",
            phase="CANCELLED",
            progress_fraction=job["progress_fraction"],
            message="Job skipped because cancellation was requested prior to start.",
            error="Cancelled by caller.",
        )
        if is_primary_analysis:
            analysis_repo.update_state(aid, execution_state="CANCELLED")
        return {"job_id": job_id, "status": "CANCELLED"}

    cancel_tok = CancellationToken()

    # Background heartbeat + DB cancel_requested watcher thread
    stop_hb = threading.Event()

    def _heartbeat_loop() -> None:
        while not stop_hb.wait(timeout=max(0.5, float(ctx.settings.heartbeat_interval_sec))):
            cur = job_repo.get(job_id)
            if cur and cur["cancel_requested"]:
                cancel_tok.cancel("Cancellation requested via API.")
                break
            cur_phase = cur["phase"] if cur else "RUNNING"
            if getattr(ctx, "metrics", None) is not None:
                ctx.metrics.record_worker_heartbeat(job_id=job_id, phase=cur_phase)
            job_repo.update_progress(
                job_id,
                status="RUNNING",
                phase=cur_phase,
                progress_fraction=cur["progress_fraction"] if cur else 0.1,
                heartbeat_only=True,
            )

    hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True, name=f"lunaris-hb-{job_id}")
    hb_thread.start()

    lock = science.lock_for(aid)
    t_job0 = time.perf_counter()
    metrics = getattr(ctx, "metrics", None)
    if metrics is not None:
        metrics.record_worker_heartbeat(job_id=job_id, phase="VALIDATING_INPUT")
    try:
        job_repo.update_progress(
            job_id,
            status="RUNNING",
            phase="VALIDATING_INPUT",
            progress_fraction=0.05,
            message=f"Worker started {jtype} (attempt {job['attempts'] + 1}).",
            increment_attempts=True,
        )
        analysis_repo.update_state(
            aid,
            execution_state="RUNNING" if is_primary_analysis else prior_execution_state,
            latest_job_id=job_id,
        )

        with lock:
            cur_chk = job_repo.get(job_id)
            if cur_chk and cur_chk["cancel_requested"]:
                cancel_tok.cancel("Cancellation requested before scientific execution.")
            cancel_tok.check()

            result_summary: dict[str, Any] = {}
            if jtype == "ANALYZE_REGION":
                result_summary = _run_analyze_region_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "RECALCULATE_HAZARDS":
                result_summary = _run_recalc_hazards_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "APPLY_REVIEW_REVISION":
                result_summary = _run_review_revision_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "RESTORE_REVISION":
                result_summary = _run_restore_revision_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "GENERATE_EXPORT":
                result_summary = _run_export_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "OPTIMIZE_LANDING":
                result_summary = _run_optimize_landing_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "PLAN_ROVER_ROUTE":
                result_summary = _run_plan_rover_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "SIMULATE_TOUCHDOWN":
                result_summary = _run_simulate_touchdown_job(ctx, aid, payload, job_id, cancel_tok)
            elif jtype == "COMPARE_MISSION_SCENARIOS":
                result_summary = _run_compare_scenarios_job(ctx, aid, payload, job_id, cancel_tok)
            else:
                raise ValueError(f"Unsupported job_type: {jtype}")

            job_repo.update_progress(
                job_id,
                status="COMPLETED",
                phase="COMPLETED",
                progress_fraction=1.0,
                message=f"Completed {jtype} cleanly.",
                result_json=result_summary,
            )
            if metrics is not None:
                metrics.inc("jobs_completed_total")
                metrics.observe_timing("worker_job_ms", (time.perf_counter() - t_job0) * 1000.0)
            return {"job_id": job_id, "status": "COMPLETED", "result": result_summary}

    except CancelledExecutionError as exc:
        if metrics is not None:
            metrics.inc("jobs_cancelled_total")
        job_repo.update_progress(
            job_id,
            status="CANCELLED",
            phase="CANCELLED",
            progress_fraction=0.0,
            message="Worker cancelled cooperatively; no partial artifacts published.",
            error=str(exc),
        )
        analysis_repo.update_state(
            aid,
            execution_state="CANCELLED" if is_primary_analysis else prior_execution_state,
            latest_job_id=job_id,
        )
        return {"job_id": job_id, "status": "CANCELLED"}
    except Exception as exc:
        if metrics is not None:
            metrics.inc("jobs_failed_total")
        _LOGGER.exception("Worker job %s failed cleanly", job_id)
        job_repo.update_progress(
            job_id,
            status="FAILED",
            phase="FAILED",
            progress_fraction=0.0,
            message=f"Worker failure: {type(exc).__name__}: {exc}",
            error=f"{type(exc).__name__}: {exc}",
        )
        analysis_repo.update_state(
            aid,
            execution_state="FAILED" if is_primary_analysis else prior_execution_state,
            latest_job_id=job_id,
        )
        return {"job_id": job_id, "status": "FAILED", "error": str(exc)}
    finally:
        stop_hb.set()
        hb_thread.join(timeout=1.0)


def _run_analyze_region_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    job_repo = ctx.job_repo
    science = ctx.science_service

    req = science.build_analysis_request(
        analysis_id=aid,
        dataset_id=payload["dataset_id"],
        model_id=payload["model_id"],
        inference_profile=payload["inference_profile"],
        execution_mode=payload["execution_mode"],
        reuse_cached_detections=bool(payload.get("reuse_cached_detections", True)),
        confidence_threshold=payload.get("confidence_threshold"),
        hazard_config=payload.get("hazard_configuration") or {},
        mission_requirements=payload.get("mission_requirements") or {},
        is_demonstration=bool(payload.get("is_demonstration", False)),
    )
    using_cache = req.cached_catalogue_path is not None
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="LOADING_MODEL",
        progress_fraction=0.20,
        message=(
            f"Reusing cached detections for {payload['dataset_id']} ({payload['model_id']})."
            if using_cache
            else f"Running live perception engine for {payload['model_id']} ({payload['inference_profile']})."
        ),
    )

    def _on_progress(st: Any) -> None:
        if (j := job_repo.get(job_id)) and j["cancel_requested"]:
            cancel_tok.cancel("Cancellation requested mid-pipeline.")
        phase, default_frac = ENGINE_STEP_TO_WORKER_PHASE.get(st.current_step, ("RUNNING_OPTIONAL_SCIENCE", st.progress_fraction))
        if st.current_step == "perception_and_measurements" and not using_cache:
            phase = "RUNNING_INFERENCE"
        job_repo.update_progress(
            job_id,
            status="RUNNING",
            phase=phase,
            progress_fraction=min(0.92, max(0.22, float(default_frac))),
            message=st.message,
        )

    session = science.engine.analyze_region(
        req,
        progress_callback=_on_progress,
        cancel_token=cancel_tok,
    )
    cancel_tok.check()

    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="PACKAGING_ARTIFACTS",
        progress_fraction=0.95,
        message="Persisting atomic manifest & baseline revision snapshot.",
    )
    science.persist_completed_session(session, hazard_version=1, job_id=job_id)

    # Export canonical GeoTIFF + JSON summary manifest cleanly into ArtifactService
    _publish_core_manifest_artifact(ctx, session, hazard_version=1)

    # Automatically register non-demo georeferenced or AI-localized imagery into Discovery Atlas.
    # For non-georeferenced imagery, run PDS/CV localization asynchronously so PACKAGING_ARTIFACTS never stalls at 95%.
    discovery_status: str | None = None
    ds_id = str(payload["dataset_id"])
    try:
        import logging
        import threading
        from science.localization.atlas import auto_register_analysis_discovery

        ds_row = science._datasets.get_dataset(ds_id)
        sr = session.source_raster
        bounds_ll = None
        if sr.coordinate_system_mode == "lunar_georeferenced" and sr.bounds_lonlat_deg is not None:
            bounds_ll = list(sr.bounds_lonlat_deg)

        reg_kwargs = {
            "db_path": Path(ctx.settings.sqlite_db_path),
            "dataset_id": ds_id,
            "dataset_name": str(ds_row.get("name") or ds_id),
            "analysis_id": aid,
            "revision_id": session.revision_history.active_revision.revision_id,
            "coordinate_system_mode": str(sr.coordinate_system_mode),
            "imagery_path": Path(req.source_imagery_path),
            "width_px": ds_row.get("width_px"),
            "height_px": ds_row.get("height_px"),
            "gsd_m_per_px": ds_row.get("gsd_m_per_px"),
            "crs_id": sr.crs.crs_id if sr.crs else ds_row.get("crs_id"),
            "bounds_lonlat_deg": bounds_ll,
            "is_demonstration": bool(payload.get("is_demonstration", False)),
        }

        if sr.coordinate_system_mode == "lunar_georeferenced":
            reg_res = auto_register_analysis_discovery(**reg_kwargs)
            discovery_status = reg_res.get("status") if reg_res else "SKIPPED_DEMO"
        else:
            def _bg_register() -> None:
                try:
                    auto_register_analysis_discovery(**reg_kwargs)
                except Exception:
                    logging.getLogger("lunaris.worker").exception(
                        "Background Discovery auto-registration failed for analysis=%s dataset=%s", aid, ds_id
                    )

            threading.Thread(
                target=_bg_register,
                name=f"lunaris-discovery-reg-{aid[:8]}",
                daemon=True,
            ).start()
            discovery_status = "BACKGROUND_QUEUED"
    except Exception:
        logging.getLogger("lunaris.worker").exception(
            "Discovery auto-registration failed for analysis=%s dataset=%s", aid, ds_id
        )
        discovery_status = "ERROR"

    return {
        "analysis_id": aid,
        "execution_state": session.execution_status.state,
        "ai_inference_runs": session.ai_inference_runs,
        "boulder_count": len(session.revision_history.active_revision.active_records),
        "hazard_version": 1,
        "discovery_status": discovery_status,
    }


def _run_recalc_hazards_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    job_repo = ctx.job_repo
    science = ctx.science_service

    session = science.ensure_session_loaded(aid)
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="BUILDING_HAZARD_LAYERS",
        progress_fraction=0.45,
        message="Rebuilding spatial evidence & hazard layers cleanly without AI re-inference.",
    )
    cancel_tok.check()

    new_cfg = hazard_config_from_api_payload(payload.get("hazard_configuration"))
    updated = science.engine.recalculate_hazards(aid, new_cfg)
    cancel_tok.check()

    cur_row = ctx.analysis_repo.get(aid)
    new_ver = int((cur_row or {}).get("hazard_version", 1)) + 1
    science.persist_completed_session(updated, hazard_version=new_ver, job_id=job_id)
    _publish_core_manifest_artifact(ctx, updated, hazard_version=new_ver)
    return {
        "analysis_id": aid,
        "hazard_version": new_ver,
        "revision_id": updated.revision_history.active_revision.revision_id,
        "ai_inference_reexecuted": False,
    }


def _run_review_revision_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    job_repo = ctx.job_repo
    science = ctx.science_service

    session = science.ensure_session_loaded(aid)
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="MEASURING_BOULDERS",
        progress_fraction=0.35,
        message="Applying manual boulder review actions & recomputing local AEQD geometry.",
    )
    cancel_tok.check()

    actions = [ReviewActionInput(**a) for a in payload["actions"]]
    updated = science.engine.apply_review_revision(
        aid,
        actions,
        reviewer_id=payload["reviewer_id"],
        summary_reason=payload["summary_reason"],
        is_demonstration_only=bool(payload.get("is_demonstration_only", False)),
    )
    cancel_tok.check()

    cur_row = ctx.analysis_repo.get(aid)
    new_ver = int((cur_row or {}).get("hazard_version", 1)) + 1
    science.persist_completed_session(updated, hazard_version=new_ver, job_id=job_id)
    _publish_core_manifest_artifact(ctx, updated, hazard_version=new_ver)
    return {
        "analysis_id": aid,
        "revision_id": updated.revision_history.active_revision.revision_id,
        "hazard_version": new_ver,
        "active_boulder_count": len(updated.revision_history.active_revision.active_records),
    }


def _run_restore_revision_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    job_repo = ctx.job_repo
    science = ctx.science_service

    science.ensure_session_loaded(aid)
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="BUILDING_HAZARD_LAYERS",
        progress_fraction=0.50,
        message=f"Restoring revision {payload['target_revision_id']} cleanly.",
    )
    cancel_tok.check()

    updated = science.engine.restore_revision(
        aid,
        payload["target_revision_id"],
        reviewer_id=payload["reviewer_id"],
        reason=payload["reason"],
        is_demonstration_only=bool(payload.get("is_demonstration_only", False)),
    )
    cancel_tok.check()

    cur_row = ctx.analysis_repo.get(aid)
    new_ver = int((cur_row or {}).get("hazard_version", 1)) + 1
    science.persist_completed_session(updated, hazard_version=new_ver, job_id=job_id)
    _publish_core_manifest_artifact(ctx, updated, hazard_version=new_ver)
    return {
        "analysis_id": aid,
        "revision_id": updated.revision_history.active_revision.revision_id,
        "hazard_version": new_ver,
    }


def _run_export_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    import tempfile

    job_repo = ctx.job_repo
    science = ctx.science_service
    artifacts = ctx.artifact_service

    session = science.ensure_session_loaded(aid)
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="PACKAGING_ARTIFACTS",
        progress_fraction=0.70,
        message="Generating verified Stage 03G LUNARIS_ANALYSIS export bundle & ZIP archive.",
    )
    cancel_tok.check()

    cur_row = ctx.analysis_repo.get(aid)
    hver = int((cur_row or {}).get("hazard_version", 1))
    rev_id = session.revision_history.active_revision.revision_id

    vis_paths: list[Path] = []
    if payload.get("include_visualizations", True) and (cur_row or {}).get("dataset_id") == "apollo17":
        pop_vis = ctx.settings.repo_root / "science" / "reports" / "apollo17_population_v1" / "apollo17_sfd_and_model_comparison.png"
        phot_vis = ctx.settings.repo_root / "science" / "reports" / "apollo17_photometry_v1" / "apollo17_candidate_dark_regions.png"
        for vp in (pop_vis, phot_vis):
            if vp.is_file():
                vis_paths.append(vp)

    with tempfile.TemporaryDirectory(prefix=f"lunaris_exp_{aid}_") as tmp:
        miss_files = (
            ctx.mission_service.build_mission_export_files(aid)
            if payload.get("include_mission_intelligence", True) and hasattr(ctx, "mission_service")
            else None
        )
        exp = science.engine.export_analysis(
            aid,
            export_root=tmp,
            visualization_paths=vis_paths,
            mission_exports=miss_files,
            create_zip=bool(payload.get("create_zip", True)),
        )
        cancel_tok.check()
        pub = artifacts.publish_export_bundle(
            analysis_id=aid,
            revision_id=rev_id,
            hazard_version=hver,
            export_result=exp,
        )
    return pub


def _run_optimize_landing_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    from backend.services.mission_service import resolve_spacecraft_profile
    from science.mission import CandidateSearchConfig

    job_repo = ctx.job_repo
    science = ctx.science_service
    mission = ctx.mission_service

    session = science.ensure_session_loaded(aid)
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="RUNNING_OPTIONAL_SCIENCE",
        progress_fraction=0.25,
        message="Running deterministic Stage 06A/06B landing & exact footprint optimization.",
    )
    cancel_tok.check()

    from science.mission.candidate_generation import build_candidate_search_config
    profile = resolve_spacecraft_profile(payload)
    cfg = build_candidate_search_config(payload.get("search_settings"), default_max_exact_checks=2400)
    screening_mode = str(payload.get("screening_mode", "strict_scientific"))
    res = mission.landing_engine.optimize_from_session(
        session,
        profile,
        search_cfg=cfg,
        screening_mode=screening_mode,  # type: ignore[arg-type]
        cancel_token=cancel_tok,
        force_recompute=bool(payload.get("force_recompute", False)),
    )
    cancel_tok.check()

    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="PACKAGING_ARTIFACTS",
        progress_fraction=0.85,
        message="Persisting SHA-256 verified landing screening result bundle.",
    )
    res_dict = res.to_dict()
    persisted = mission.persist_mission_result(
        analysis_id=aid,
        mission_kind="LANDING",
        profile_id=profile.profile_id,
        job_id=job_id,
        result_dict=res_dict,
    )
    return {
        "analysis_id": aid,
        "mission_kind": "LANDING",
        "outcome_status": res.outcome_status,
        "ai_inference_reexecuted": False,
        **persisted,
    }


def _run_plan_rover_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    from backend.services.mission_service import resolve_rover_profile, resolve_session_point_to_xy_m

    job_repo = ctx.job_repo
    science = ctx.science_service
    mission = ctx.mission_service

    session = science.ensure_session_loaded(aid)
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="RUNNING_OPTIONAL_SCIENCE",
        progress_fraction=0.25,
        message="Running Stage 06C LUNARIS PATHFINDER traversability inflation & A* search.",
    )
    cancel_tok.check()

    profile = resolve_rover_profile(payload)
    s_xy = resolve_session_point_to_xy_m(session, payload["start"], label="start")
    e_xy = resolve_session_point_to_xy_m(session, payload["destination"], label="destination")
    res = mission.rover_engine.plan_route_from_session(
        session,
        profile,
        start_xy_m=s_xy,
        end_xy_m=e_xy,
        allow_exploratory_mapped_only=bool(payload.get("allow_exploratory_mapped_only", False)),
        cancel_token=cancel_tok,
        force_recompute=bool(payload.get("force_recompute", False)),
    )
    cancel_tok.check()

    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="PACKAGING_ARTIFACTS",
        progress_fraction=0.85,
        message="Persisting SHA-256 verified rover pathfinding result bundle.",
    )
    res_dict = res.to_dict()
    persisted = mission.persist_mission_result(
        analysis_id=aid,
        mission_kind="ROVER",
        profile_id=profile.profile_id,
        job_id=job_id,
        result_dict=res_dict,
    )
    return {
        "analysis_id": aid,
        "mission_kind": "ROVER",
        "status": res.status,
        "feasible": res.feasible,
        "ai_inference_reexecuted": False,
        **persisted,
    }


def _run_simulate_touchdown_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    from backend.services.mission_service import resolve_distribution_spec, resolve_spacecraft_profile
    from science.mission.candidate_generation import CandidateSearchConfig

    job_repo = ctx.job_repo
    science = ctx.science_service
    mission = ctx.mission_service
    session = science.ensure_session_loaded(aid)
    cancel_tok.check()

    from science.mission.candidate_generation import build_candidate_search_config
    profile = resolve_spacecraft_profile(payload)
    dist = resolve_distribution_spec(payload)
    cfg = build_candidate_search_config(payload.get("search_settings"), default_max_exact_checks=2400)
    custom_poses = (
        [(float(p[0]), float(p[1]), float(p[2])) for p in payload["custom_poses_xy_theta"]]
        if payload.get("custom_poses_xy_theta")
        else None
    )

    def _on_sim_progress(frac: float, msg: str) -> None:
        if (j := job_repo.get(job_id)) and j["cancel_requested"]:
            cancel_tok.cancel("Simulation cancelled via API.")
        job_repo.update_progress(
            job_id,
            status="RUNNING",
            phase="RUNNING_OPTIONAL_SCIENCE",
            progress_fraction=min(0.85, max(0.10, float(frac))),
            message=msg,
        )

    res = mission.simulation_engine.simulate_from_session(
        session,
        profile,
        dist,
        stage_mode=payload.get("stage_mode", "two_stage"),
        screening_mode=payload.get("screening_mode", "strict_scientific"),
        search_cfg=cfg,
        custom_poses_xy_theta=custom_poses,
        screening_samples_override=payload.get("screening_sample_count"),
        finalist_samples_override=payload.get("finalist_sample_count"),
        include_sensitivity=bool(payload.get("include_sensitivity", False)),
        cancel_token=cancel_tok,
        progress_cb=_on_sim_progress,
        force_recompute=bool(payload.get("force_recompute", False)),
    )
    cancel_tok.check()

    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="PACKAGING_ARTIFACTS",
        progress_fraction=0.92,
        message="Persisting SHA-256 verified conditional simulation bundle.",
    )
    persisted = mission.persist_sim_or_cmp_result(
        analysis_id=aid,
        result_kind="SIMULATION",
        profile_id=profile.profile_id,
        job_id=job_id,
        result_dict=res.to_dict(),
    )
    return {
        "analysis_id": aid,
        "mission_kind": "SIMULATION",
        "outcome_status": res.outcome_status,
        "ai_inference_reexecuted": False,
        **persisted,
    }


def _run_compare_scenarios_job(
    ctx: Any,
    aid: str,
    payload: dict[str, Any],
    job_id: str,
    cancel_tok: CancellationToken,
) -> dict[str, Any]:
    from backend.services.mission_service import resolve_distribution_spec, resolve_spacecraft_profile
    from science.mission.candidate_generation import CandidateSearchConfig
    from science.mission.comparison.scenarios import MissionScenarioRecord

    job_repo = ctx.job_repo
    science = ctx.science_service
    mission = ctx.mission_service
    session = science.ensure_session_loaded(aid)
    cancel_tok.check()

    kind = payload.get("comparison_kind", "paired_baselines")
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="RUNNING_OPTIONAL_SCIENCE",
        progress_fraction=0.25,
        message=f"Executing Stage 06E paired mission comparison ({kind}).",
    )

    if kind == "paired_baselines":
        from science.mission.candidate_generation import build_candidate_search_config
        profile = resolve_spacecraft_profile(payload)
        dist = resolve_distribution_spec(payload)
        cfg = build_candidate_search_config(payload.get("search_settings"), default_max_exact_checks=2400)
        res_dict = mission.comparison_engine.compare_baselines_from_session(
            session,
            profile,
            dist,
            search_cfg=cfg,
            sample_count_override=int(payload.get("sample_count", dist.sample_count)),
            force_recompute=bool(payload.get("force_recompute", False)),
        )
        profile_label = profile.profile_id
    else:
        s_ids = payload.get("scenario_ids") or []
        scen_objs: list[MissionScenarioRecord] = []
        scen_specs: list[Any] = []
        for sid in s_ids:
            sd = mission._missions.get_scenario(aid, str(sid))
            if sd is None:
                raise RuntimeError(f"Scenario not found: {sid}")
            sr = MissionScenarioRecord(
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
            scen_objs.append(sr)
            from science.mission.candidate_generation import build_candidate_search_config
            prof_s = resolve_spacecraft_profile({"custom_profile": sd["profile"]})
            dist_s = resolve_distribution_spec({"distribution": sd["distribution"]})
            cfg_s = build_candidate_search_config(sd["search_settings"], default_max_exact_checks=2400)
            scen_specs.append((prof_s, dist_s, cfg_s))

        res_dict = mission.comparison_engine.compare_scenarios_from_session(
            session,
            scen_objs,
            scenario_specs=scen_specs,
            sampling_method=payload.get("sampling_method", "monte_carlo"),
            seed=int(payload.get("seed", 42)),
            sample_count=int(payload.get("sample_count", 1000)),
            force_recompute=bool(payload.get("force_recompute", False)),
        )
        profile_label = f"multi:{len(scen_objs)}"

    cancel_tok.check()
    job_repo.update_progress(
        job_id,
        status="RUNNING",
        phase="PACKAGING_ARTIFACTS",
        progress_fraction=0.92,
        message="Persisting SHA-256 verified mission comparison bundle.",
    )
    persisted = mission.persist_sim_or_cmp_result(
        analysis_id=aid,
        result_kind="COMPARISON",
        profile_id=profile_label,
        job_id=job_id,
        result_dict=res_dict,
    )
    return {
        "analysis_id": aid,
        "mission_kind": "COMPARISON",
        "comparison_kind": kind,
        "ai_inference_reexecuted": False,
        **persisted,
    }


def _publish_core_manifest_artifact(ctx: Any, session: Any, *, hazard_version: int) -> None:
    aid = session.analysis_id
    rev_id = session.revision_history.active_revision.revision_id
    ctx.artifact_service.publish_bytes_artifact(
        analysis_id=aid,
        revision_id=rev_id,
        hazard_version=hazard_version,
        kind="manifest",
        relative_name="analysis_manifest.json",
        data=dump_strict_json(session.manifest).encode("utf-8"),
        media_type="application/json",
    )
    ctx.artifact_service.publish_bytes_artifact(
        analysis_id=aid,
        revision_id=rev_id,
        hazard_version=hazard_version,
        kind="evidence_summary",
        relative_name="scientific_summary.json",
        data=dump_strict_json(ctx.science_service.engine.get_evidence_dashboard(aid)).encode("utf-8"),
        media_type="application/json",
    )
