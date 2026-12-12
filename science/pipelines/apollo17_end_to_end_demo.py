"""Unified Stage 03G Apollo 17 End-to-End Engine Demonstration & Benchmark (Tasks 11 & 14)."""
from __future__ import annotations

import hashlib
import json
import time
import tracemalloc
from pathlib import Path
from typing import Any

from science.hazards.thresholds import HazardThresholdConfig
from science.integration import AnalysisRequest, LunarisScienceEngine, dump_strict_json
from science.uncertainty.compatibility import (
    large_obstacle_lander_mission,
    small_obstacle_rover_mission,
)
from science.verification import ReviewActionInput, build_verification_audit_report


def _verify_checksums_file(chk_path: Path, bundle_dir: Path) -> tuple[bool, int]:
    lines = [ln.strip() for ln in chk_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for ln in lines:
        expected_hash, rel_path = ln.split("  ", 1)
        fp = bundle_dir / rel_path
        if not fp.exists():
            return False, len(lines)
        h = hashlib.sha256(fp.read_bytes()).hexdigest()
        if h != expected_hash:
            return False, len(lines)
    return True, len(lines)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "science" / "reports" / "apollo17_end_to_end_v1"
    out_dir.mkdir(parents=True, exist_ok=True)
    export_dir = out_dir / "export_bundle"

    ortho = repo_root / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif"
    dem = repo_root / "scientific_data" / "sample_regions" / "apollo17" / "terrain" / "dem.tif"
    cov = repo_root / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif"
    cat = repo_root / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json"

    tracemalloc.start()
    t_init0 = time.perf_counter()
    engine = LunarisScienceEngine(repo_root=repo_root)
    init_ms = (time.perf_counter() - t_init0) * 1000.0

    # 1. Essential mode (cold cache, cached AI detections)
    req_ess = AnalysisRequest(
        source_imagery_path=ortho,
        dem_path=dem,
        coverage_path=cov,
        cached_catalogue_path=cat,
        mode="essential",
        analysis_id="apollo17_essential",
    )
    t0 = time.perf_counter()
    s_ess = engine.analyze_region(req_ess)
    ess_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Scientific mode (cold Stage 03D, cached detections)
    req_sci = AnalysisRequest(
        source_imagery_path=ortho,
        dem_path=dem,
        coverage_path=cov,
        cached_catalogue_path=cat,
        mode="scientific",
        analysis_id="apollo17_scientific",
    )
    t0 = time.perf_counter()
    s_sci = engine.analyze_region(req_sci)
    sci_cold_ms = (time.perf_counter() - t0) * 1000.0

    # 2b. Cached scientific restoration
    req_sci_warm = AnalysisRequest(
        source_imagery_path=ortho,
        dem_path=dem,
        coverage_path=cov,
        cached_catalogue_path=cat,
        mode="scientific",
        analysis_id="apollo17_scientific_warm",
    )
    t0 = time.perf_counter()
    s_sci_warm = engine.analyze_region(req_sci_warm)
    sci_warm_ms = (time.perf_counter() - t0) * 1000.0

    # 3. Research mode (photometry SOLAR_GEOMETRY_UNAVAILABLE + descriptive population)
    req_res = AnalysisRequest(
        source_imagery_path=ortho,
        dem_path=dem,
        coverage_path=cov,
        cached_catalogue_path=cat,
        mode="research",
        solar_product_id="NAC_DTM_APOLLO17_2M_MOSAIC_60CM",
        population_n_bootstrap=40,
        analysis_id="apollo17_research",
    )
    t0 = time.perf_counter()
    s_res = engine.analyze_region(req_res)
    research_ms = (time.perf_counter() - t0) * 1000.0

    # 4. Dynamic threshold recalculation (warm evidence cache!)
    t0 = time.perf_counter()
    s_thresh = engine.recalculate_hazards(
        "apollo17_research",
        HazardThresholdConfig(diameter_high_above_m=6.0, diameter_low_upper_m=3.5),
    )
    thresh_recalc_ms = (time.perf_counter() - t0) * 1000.0

    # 5. Mission compatibility switches
    t0 = time.perf_counter()
    engine.assess_mission_compatibility("apollo17_research", small_obstacle_rover_mission())
    rover_status = engine.get_manifest("apollo17_research")["mission_compatibility"]["overall_status"]
    engine.assess_mission_compatibility("apollo17_research", large_obstacle_lander_mission())
    lander_status = engine.get_manifest("apollo17_research")["mission_compatibility"]["overall_status"]
    mission_switch_ms = (time.perf_counter() - t0) * 1000.0

    # 6. Per-boulder & per-cell inspection
    t0 = time.perf_counter()
    boulder_info = engine.inspect_boulder("apollo17_research", "orthomosaic_b0001")
    boulder_inspect_ms = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    cell_info = engine.inspect_cell("apollo17_research", row=100, col=100)
    cell_inspect_ms = (time.perf_counter() - t0) * 1000.0

    # 7. Demonstration-only human verification revision + revision recalculation + restore
    demo_actions = [
        ReviewActionInput(action="accept_detection", target_boulder_id="orthomosaic_b0001", reason="Demo confirm clear boulder."),
        ReviewActionInput(action="mark_uncertain", target_boulder_id="orthomosaic_b0002", reason="Demo flag shadow ambiguity."),
        ReviewActionInput(action="reject_false_positive", target_boulder_id="orthomosaic_b0003", reason="Demo reject crater-rim shadow."),
        ReviewActionInput(
            action="edit_polygon",
            target_boulder_id="orthomosaic_b0004",
            polygon_px=[[120.0, 120.0], [130.0, 120.0], [130.0, 130.0], [120.0, 130.0]],
            reason="Demo tighten mask vertices.",
        ),
        ReviewActionInput(
            action="add_missed_boulder",
            polygon_px=[[400.0, 400.0], [408.0, 400.0], [408.0, 408.0], [400.0, 408.0]],
            reason="Demo manual addition (no fabricated AI confidence).",
        ),
        ReviewActionInput(
            action="mark_unusable_area",
            unusable_polygon_px=[[10.0, 10.0], [30.0, 10.0], [30.0, 30.0], [10.0, 30.0]],
            reason="Demo unusable strip test.",
        ),
        ReviewActionInput(action="add_note", reason="Demo reviewer log", notes="Demonstration-only revision verification."),
    ]
    t0 = time.perf_counter()
    s_rev = engine.apply_review_revision(
        "apollo17_research",
        demo_actions,
        reviewer_id="demo_reviewer_stage03g",
        summary_reason="Stage 03G demonstration-only review test",
        is_demonstration_only=True,
    )
    rev_recalc_ms = (time.perf_counter() - t0) * 1000.0
    demo_rev_id = s_rev.revision_history.active_revision.revision_id
    demo_active_count = len(s_rev.revision_history.active_revision.active_records)

    # Restore back to canonical baseline rev_0000_ai_baseline so canonical catalogue stays intact
    t0 = time.perf_counter()
    s_restored = engine.restore_revision(
        "apollo17_research",
        "rev_0000_ai_baseline",
        reviewer_id="demo_reviewer_stage03g",
        reason="Restore baseline Apollo 17 after demonstration revision check.",
        is_demonstration_only=True,
    )
    restore_ms = (time.perf_counter() - t0) * 1000.0
    restored_count = len(s_restored.revision_history.active_revision.active_records)
    audit_report = build_verification_audit_report(s_restored.revision_history)

    # 8. Complete scientific export & checksum verification
    vis_paths = [
        repo_root / "science" / "reports" / "apollo17_population_v1" / "apollo17_sfd_and_model_comparison.png",
        repo_root / "science" / "reports" / "apollo17_photometry_v1" / "apollo17_candidate_dark_regions.png",
    ]
    t0 = time.perf_counter()
    export_res = engine.export_analysis(
        "apollo17_research",
        export_root=export_dir,
        visualization_paths=vis_paths,
        create_zip=True,
    )
    export_ms = (time.perf_counter() - t0) * 1000.0
    checksums_ok, chk_count = _verify_checksums_file(
        Path(export_res["checksums_path"]),
        Path(export_res["bundle_dir"]),
    )

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    summary: dict[str, Any] = {
        "region_id": "apollo17_taurus_littrow_504m",
        "ai_inference_runs_executed": s_ess.ai_inference_runs + s_sci.ai_inference_runs + s_res.ai_inference_runs,
        "execution_modes": {
            "essential_state": s_ess.execution_status.state,
            "scientific_state": s_sci.execution_status.state,
            "research_state": s_res.execution_status.state,
        },
        "capabilities_research": engine.get_capabilities("apollo17_research"),
        "evidence_dashboard": engine.get_evidence_dashboard("apollo17_research"),
        "mission_compatibility_switches": {
            "small_rover_0p3m": rover_status,
            "large_lander_4p0m": lander_status,
        },
        "inspection_samples": {
            "boulder_id": boulder_info["boulder_id"],
            "boulder_eq_diam_m": boulder_info["record"]["equivalent_diameter_m"],
            "boulder_height_m": boulder_info["record"]["height_m"],
            "cell_100_100_reason_codes": cell_info.get("reason_codes", []),
        },
        "human_verification_demo": {
            "demo_revision_id": demo_rev_id,
            "demo_active_count": demo_active_count,
            "restored_count": restored_count,
            "baseline_immutable_intact": audit_report["baseline_ai_immutable_intact"],
            "invariant_errors": audit_report["invariant_errors"],
            "total_revisions_recorded": audit_report["total_revisions"],
        },
        "export_verification": {
            "bundle_dir": export_res["bundle_dir"],
            "zip_path": export_res["zip_path"],
            "artifact_count": export_res["artifact_count"],
            "all_sha256_checksums_verified": checksums_ok,
            "verified_checksum_entries": chk_count,
        },
        "benchmarks_host": {
            "engine_init_ms": round(init_ms, 3),
            "essential_cold_ms": round(ess_ms, 3),
            "scientific_cold_ms": round(sci_cold_ms, 3),
            "scientific_warm_cache_ms": round(sci_warm_ms, 3),
            "research_ms": round(research_ms, 3),
            "threshold_recalculation_ms": round(thresh_recalc_ms, 3),
            "mission_compatibility_switch_ms": round(mission_switch_ms, 3),
            "boulder_inspect_ms": round(boulder_inspect_ms, 3),
            "cell_inspect_ms": round(cell_inspect_ms, 3),
            "revision_recalculation_ms": round(rev_recalc_ms, 3),
            "revision_restore_ms": round(restore_ms, 3),
            "export_bundle_ms": round(export_ms, 3),
            "python_tracemalloc_peak_mb": round(peak_bytes / (1024.0 * 1024.0), 3),
        },
    }

    sum_path = out_dir / "apollo17_end_to_end_summary.json"
    sum_path.write_text(dump_strict_json(summary), encoding="utf-8")
    print(dump_strict_json({
        "ai_inference_runs_executed": summary["ai_inference_runs_executed"],
        "research_state": summary["execution_modes"]["research_state"],
        "mission_switches": summary["mission_compatibility_switches"],
        "verification_demo": summary["human_verification_demo"],
        "export_verification": summary["export_verification"],
        "benchmarks_host": summary["benchmarks_host"],
    }))


if __name__ == "__main__":
    main()
