"""Comprehensive Stage 03G (LUNARIS VERIFY) automated verification suite — Task 15 (25 invariants)."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from science.hazards.thresholds import HazardThresholdConfig
from science.integration import (
    ALLOWED_CAPABILITY_STATUSES,
    MANIFEST_SCHEMA_VERSION,
    AnalysisRequest,
    CancellationToken,
    CancelledExecutionError,
    LunarisScienceEngine,
    StrictContractError,
    assert_no_earth_crs,
    dump_strict_json,
    pydantic_schema_compatibility_specs,
)
from science.schemas.contracts import Stage02DetectionsInterchange
from science.uncertainty.compatibility import small_obstacle_rover_mission
from science.verification import (
    ReviewActionInput,
    build_verification_audit_report,
    verify_revision_invariants,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
APOLLO_ORTHO = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif"
APOLLO_DEM = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "terrain" / "dem.tif"
APOLLO_COV = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif"
APOLLO_CAT = REPO_ROOT / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json"


class Stage03GVerifyTests(unittest.TestCase):
    """Covers all 25 Stage 03G integration, verification, caching, contract & safety requirements."""

    def test_01_02_03_04_14_23_25_apollo17_modes_and_optional_missing_inputs(self) -> None:
        engine = LunarisScienceEngine(repo_root=REPO_ROOT)

        # Essential mode WITHOUT DEM or coverage (Tests 2, 23, 24)
        s_min = engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                cached_catalogue_path=APOLLO_CAT,
                mode="essential",
                analysis_id="a17_min_essential",
            )
        )
        self.assertEqual(s_min.ai_inference_runs, 0)
        self.assertEqual(s_min.manifest["schema_version"], MANIFEST_SCHEMA_VERSION)
        self.assertIsNone(s_min.uncertainty_result)
        self.assertEqual(s_min.manifest["hazards"]["area_stats"]["LOW_MAPPED_HAZARD"]["cell_count"], 0)

        # Scientific mode without DEM (Tests 2, 23)
        s_nodem = engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                cached_catalogue_path=APOLLO_CAT,
                mode="scientific",
                analysis_id="a17_nodem_sci",
            )
        )
        self.assertFalse(s_nodem.uncertainty_result.evidence_availability.elevation_available)

        # Full Research mode on Apollo 17 (Tests 1, 3, 4, 14, 19, 25)
        s_res = engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                dem_path=APOLLO_DEM,
                coverage_path=APOLLO_COV,
                cached_catalogue_path=APOLLO_CAT,
                mode="research",
                solar_product_id="NAC_DTM_APOLLO17_2M_MOSAIC_60CM",
                population_n_bootstrap=20,
                analysis_id="a17_research_full",
            )
        )
        self.assertEqual(s_res.ai_inference_runs, 0)
        self.assertEqual(s_res.manifest["photometry"]["solar_geometry_status"], "SOLAR_GEOMETRY_UNAVAILABLE")
        self.assertEqual(s_res.manifest["photometry"]["heights_preserved_null"], 237)
        self.assertEqual(s_res.manifest["population"]["validation_status"], "DESCRIPTIVE_ONLY")
        self.assertIsNone(s_res.manifest["population"]["estimated_unresolved_density_per_m2"])
        self.assertFalse(s_res.manifest["scientific_validation"]["g1_detector_optimization_passed"])
        self.assertFalse(s_res.manifest["scientific_validation"]["g2_stage03_scientific_acceptance_passed"])
        self.assertIsNone(s_res.manifest["scientific_validation"]["certified_landing_safety_score"])
        self.assertEqual(s_res.manifest["hazards"]["area_stats"]["LOW_MAPPED_HAZARD"]["cell_count"], 0)

        caps = engine.get_capabilities("a17_research_full")["entries"]
        for c in caps.values():
            self.assertIn(c["status"], ALLOWED_CAPABILITY_STATUSES)
        self.assertEqual(caps["shadow_photometry"]["status"], "MISSING_REQUIRED_DATA")

        dash = engine.get_evidence_dashboard("a17_research_full")
        self.assertIsNone(dash["combined_accuracy_or_safety_pct"])
        self.assertEqual(dash["physical_evidence"]["mapped_boulder_count"], 237)

    def test_05_06_07_08_09_10_24_human_verification_revisions_invalidation_and_restore(self) -> None:
        engine = LunarisScienceEngine(repo_root=REPO_ROOT)
        s0 = engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                dem_path=APOLLO_DEM,
                coverage_path=APOLLO_COV,
                cached_catalogue_path=APOLLO_CAT,
                mode="scientific",
                analysis_id="a17_rev_test",
            )
        )
        orig_digest = s0.revision_history.baseline_digest
        orig_dens_sum = s0.hazard_result.evidence.density.accepted_boulder_count
        self.assertEqual(orig_dens_sum, 237)

        actions = [
            ReviewActionInput(action="accept_detection", target_boulder_id="orthomosaic_b0001", reason="Clear boulder"),
            ReviewActionInput(action="reject_false_positive", target_boulder_id="orthomosaic_b0002", reason="Shadow artifact"),
            ReviewActionInput(action="mark_uncertain", target_boulder_id="orthomosaic_b0003", reason="Ambiguous edge"),
            ReviewActionInput(
                action="edit_polygon",
                target_boulder_id="orthomosaic_b0004",
                polygon_px=[[100.0, 100.0], [120.0, 100.0], [120.0, 120.0], [100.0, 120.0]],
                reason="Refined mask extent",
            ),
            ReviewActionInput(
                action="add_missed_boulder",
                polygon_px=[[410.0, 410.0], [420.0, 410.0], [420.0, 420.0], [410.0, 420.0]],
                reason="Missed small block",
            ),
            ReviewActionInput(
                action="mark_unusable_area",
                unusable_polygon_px=[[5.0, 5.0], [15.0, 5.0], [15.0, 15.0], [5.0, 15.0]],
                reason="Seam saturation artifact",
            ),
            ReviewActionInput(action="add_note", reason="Audit comment", notes="Synthetic unit test batch"),
        ]
        s1 = engine.apply_review_revision(
            "a17_rev_test",
            actions,
            reviewer_id="qa_reviewer_01",
            summary_reason="Unit test batch",
            is_demonstration_only=True,
        )
        # 237 - 1 rejected + 1 human added = 237
        rev1 = s1.revision_history.active_revision
        self.assertEqual(len(rev1.active_records), 237)
        self.assertEqual(s1.ai_inference_runs, 0)
        self.assertIn("orthomosaic_b0001", rev1.accepted_boulder_ids)
        self.assertIn("orthomosaic_b0002", rev1.rejected_boulder_ids)
        self.assertIn("orthomosaic_b0003", rev1.uncertain_boulder_ids)
        self.assertIn("orthomosaic_b0004", rev1.edited_boulder_ids)
        self.assertEqual(len(rev1.human_added_boulder_ids), 1)
        added_id = rev1.human_added_boulder_ids[0]

        # Human-added detection MUST have None confidence (never fabricated!)
        added_rec = next(r for r in rev1.active_records if r.boulder_id == added_id)
        self.assertIsNone(added_rec.confidence_raw)
        self.assertIsNone(added_rec.confidence_calibrated)
        self.assertIn("HUMAN_ADDED_NO_AI_CONFIDENCE", added_rec.uncertainty_flags)
        self.assertEqual(len(verify_revision_invariants(rev1, baseline_digest=orig_digest)), 0)

        # Verify evidence layers updated cleanly (edited 20x20 px -> 144 m2 boulder area changed!)
        self.assertNotAlmostEqual(
            s0.hazard_result.evidence.abundance.total_mapped_rock_area_m2,
            s1.hazard_result.evidence.abundance.total_mapped_rock_area_m2,
            places=2,
        )

        # Non-destructive restore back to rev_0000_ai_baseline (Test 9)
        s2 = engine.restore_revision(
            "a17_rev_test",
            "rev_0000_ai_baseline",
            reviewer_id="qa_reviewer_01",
            reason="Undo unit test edits",
            is_demonstration_only=True,
        )
        self.assertEqual(s2.revision_history.active_revision.catalogue_digest, orig_digest)
        audit = build_verification_audit_report(s2.revision_history)
        self.assertTrue(audit["baseline_ai_immutable_intact"])
        self.assertEqual(audit["total_revisions"], 3)
        self.assertEqual(audit["invariant_errors"], [])

    def test_11_12_13_model_substitution_calibration_mismatch_and_unsupported_mission(self) -> None:
        engine = LunarisScienceEngine(repo_root=REPO_ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            fake_ckpt = Path(tmp) / "e01_candidate.pt"
            fake_bytes = b"synthetic_e01_candidate_weights_v1"
            fake_ckpt.write_bytes(fake_bytes)
            fake_sha = hashlib.sha256(fake_bytes).hexdigest()

            override = Stage02DetectionsInterchange(
                source_image="orthomosaic.tif",
                model_id="candidate-e01-yolo11s-seg",
                checkpoint_path=str(fake_ckpt),
                checkpoint_sha256=fake_sha,
                profile_id="quick_scan",
                method="standard_yolo",
                gsd_m_per_px=0.6,
                latency_ms=10.0,
                head_max_det=1000,
                scientifically_optimized=False,
                g1_status="G1_NOT_PASSED",
                detections=(
                    {
                        "bbox": [100.0, 100.0, 112.0, 112.0],
                        "polygon": [[100.0, 100.0], [112.0, 100.0], [112.0, 112.0], [100.0, 112.0]],
                        "confidence": 0.72,
                        "bbox_max_dim_px": 12.0,
                    },
                ),
            )
            # Even with Apollo EXP-C cached_catalogue_path passed, mismatched checkpoint SHA MUST NOT reuse EXP-C!
            s_sub = engine.analyze_region(
                AnalysisRequest(
                    source_imagery_path=APOLLO_ORTHO,
                    dem_path=APOLLO_DEM,
                    coverage_path=APOLLO_COV,
                    cached_catalogue_path=APOLLO_CAT,
                    checkpoint_path=fake_ckpt,
                    inference_profile="quick_scan",
                    mode="scientific",
                    mission_requirements=small_obstacle_rover_mission(),
                    analysis_id="model_sub_test",
                ),
                stage02_override=override,
            )
            self.assertEqual(s_sub.manifest["boulder_catalogue"]["active_count"], 1)
            self.assertEqual(s_sub.manifest["model"]["checkpoint_sha256"], fake_sha)
            # Calibration & detectability MUST NOT inherit EXP-C!
            self.assertNotEqual(s_sub.manifest["uncertainty"]["calibration_applicability"], "APPLICABLE")
            self.assertFalse(s_sub.manifest["uncertainty"]["detectability_supported"])
            self.assertEqual(s_sub.manifest["mission_compatibility"]["overall_status"], "UNSUPPORTED")

    def test_15_16_17_18_strict_json_lunar_crs_and_verified_export_bundle(self) -> None:
        # Test 15 & 16: NaN rejection + Earth CRS rejection + Pydantic contract specs
        with self.assertRaises(StrictContractError):
            dump_strict_json({"bad_nan": float("nan")})
        with self.assertRaises(StrictContractError):
            assert_no_earth_crs({"crs_id": "EPSG:4326"})
        specs = pydantic_schema_compatibility_specs()
        self.assertEqual(specs["lunar_crs_default"], "IAU_2015:30100")

        # Test 17 & 18: full export packaging & checksum verification
        engine = LunarisScienceEngine(repo_root=REPO_ROOT)
        engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                dem_path=APOLLO_DEM,
                coverage_path=APOLLO_COV,
                cached_catalogue_path=APOLLO_CAT,
                mode="scientific",
                analysis_id="a17_export_test",
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            exp = engine.export_analysis("a17_export_test", export_root=tmp, create_zip=True)
            bdir = Path(exp["bundle_dir"])
            zpath = Path(exp["zip_path"])
            self.assertTrue((bdir / "analysis_manifest.json").exists())
            self.assertTrue((bdir / "scientific_summary.json").exists())
            self.assertTrue((bdir / "provenance.json").exists())
            self.assertTrue((bdir / "README.md").exists())
            self.assertTrue((bdir / "catalogues" / "boulder_catalogue.csv").exists())
            self.assertTrue((bdir / "catalogues" / "boulder_features.lunar.geojson").exists())
            self.assertTrue((bdir / "rasters" / "hazard_classification.tif").exists())
            self.assertTrue((bdir / "rasters" / "uncertainty_layers" / "unknown_reason_flags.tif").exists())
            self.assertTrue(zpath.exists())

            lfc = json.loads((bdir / "catalogues" / "boulder_features.lunar.geojson").read_text(encoding="utf-8"))
            self.assertEqual(lfc["type"], "LunarFeatureCollection")
            self.assertFalse(lfc["rfc7946_earth_geojson"])

            # Verify every SHA-256 line
            chk_lines = (bdir / "checksums.sha256").read_text(encoding="utf-8").strip().splitlines()
            self.assertGreater(len(chk_lines), 12)
            for ln in chk_lines:
                expected_hex, rel = ln.split("  ", 1)
                self.assertEqual(hashlib.sha256((bdir / rel).read_bytes()).hexdigest(), expected_hex)

    def test_19_20_21_22_lifecycle_cache_cancellation_and_failure_recovery(self) -> None:
        engine = LunarisScienceEngine(repo_root=REPO_ROOT)
        events = []

        # Test 20: progress lifecycle
        engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                cached_catalogue_path=APOLLO_CAT,
                mode="essential",
                analysis_id="a17_prog",
            ),
            progress_callback=lambda rec: events.append((rec.state, rec.current_step, rec.progress_fraction)),
        )
        self.assertEqual(events[0][0], "PENDING")
        self.assertIn(events[-1][0], ("COMPLETED", "COMPLETED_WITH_LIMITATIONS"))
        self.assertEqual(events[-1][2], 1.0)

        # Test 19 & 24: warm cache restoration + fast hazard threshold recalculation + inspect cell/boulder
        s_warm = engine.analyze_region(
            AnalysisRequest(
                source_imagery_path=APOLLO_ORTHO,
                cached_catalogue_path=APOLLO_CAT,
                mode="essential",
                analysis_id="a17_prog_warm",
            )
        )
        self.assertEqual(s_warm.ai_inference_runs, 0)
        s_rec = engine.recalculate_hazards("a17_prog_warm", HazardThresholdConfig(diameter_high_above_m=6.5))
        self.assertGreater(s_rec.stage_runtimes_ms["last_hazard_recalculation_ms"], 0.0)
        self.assertIn("boulder_id", engine.inspect_boulder("a17_prog_warm", "orthomosaic_b0001"))
        c_exp = engine.inspect_cell("a17_prog_warm", row=50, col=50)
        self.assertTrue("hazard_class" in c_exp or "hazard_classification" in c_exp)

        # Test 21: cooperative cancellation
        tok = CancellationToken()
        tok.cancel("User aborted analysis.")
        with self.assertRaises(CancelledExecutionError):
            engine.analyze_region(
                AnalysisRequest(source_imagery_path=APOLLO_ORTHO, analysis_id="cancel_case"),
                cancel_token=tok,
            )
        self.assertEqual(engine.get_status("cancel_case").state, "CANCELLED")

        # Test 22: failure recovery records FAILED state cleanly & leaves earlier sessions intact
        with self.assertRaises(FileNotFoundError):
            engine.analyze_region(
                AnalysisRequest(source_imagery_path=REPO_ROOT / "nonexistent_raster_xyz.tif", analysis_id="fail_case")
            )
        self.assertEqual(engine.get_status("fail_case").state, "FAILED")
        self.assertEqual(len(engine.get_analysis("a17_prog_warm").manifest["analysis_id"]), len("a17_prog_warm"))


if __name__ == "__main__":
    unittest.main()
