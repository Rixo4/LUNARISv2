"""Automated scientific validation suite for Stage 03F (LUNARIS HORIZON) — Task 18 (22 invariants)."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

import numpy as np

from science.geospatial.raster import load_raster_product
from science.hazards.pipeline import Stage03HazardPipeline
from science.hazards.thresholds import HazardThresholdConfig
from science.pipelines.apollo17_population_demo import _load_apollo17_analysis
from science.population import (
    ALLOWED_POPULATION_STATUSES,
    POPULATION_SCHEMA_VERSION,
    FootprintGeometrySpec,
    Stage03FPopulationPipeline,
    analyze_spatial_heterogeneity,
    assess_detection_completeness,
    audit_external_validation_availability,
    check_parameter_transfer_validity,
    compare_candidate_models,
    compute_conditional_poisson_encounter,
    compute_modelled_rock_abundance,
    compute_observed_size_frequency,
    estimate_conditional_unresolved_population,
    evaluate_synthetic_population_suite,
    fit_distribution_mle,
    generate_synthetic_boulder_catalogue,
    load_population_catalogue,
    make_power_law_model,
    propagate_population_uncertainty,
)
from science.uncertainty.compatibility import general_terrain_screening_mission
from science.uncertainty.pipeline import Stage03DUncertaintyPipeline


REPO_ROOT = Path(__file__).resolve().parents[2]


class Stage03FPopulationTests(unittest.TestCase):
    """Comprehensive tests covering all 22 Stage 03F scientific, statistical & safety invariants."""

    def test_01_02_03_04_synthetic_powerlaw_exponential_truncated_and_completeness_recovery(self) -> None:
        # Tests 1, 2, 3, 4: synthetic PL, exponential, truncated PL, and completeness-corrected parameter recovery
        suite = evaluate_synthetic_population_suite(seed=2026)
        cases = {c["case"]: c for c in suite["cases"]}

        self.assertLess(cases["synthetic_power_law_b2p4"]["abs_error_b"], 0.25)
        self.assertGreater(cases["synthetic_power_law_b2p4"]["ks_pvalue"], 0.05)

        self.assertLess(cases["synthetic_exponential_lam0p75"]["abs_error_lambda"], 0.12)
        self.assertGreater(cases["synthetic_exponential_lam0p75"]["ks_pvalue"], 0.05)

        self.assertLess(cases["synthetic_truncated_power_law_b1p9"]["abs_error_b"], 0.25)
        self.assertGreater(cases["synthetic_truncated_power_law_b1p9"]["ks_pvalue"], 0.05)

        th = cases["synthetic_completeness_thinned_power_law_b2p2"]
        self.assertLess(th["abs_error_corrected_b"], 0.25)
        # Naive thinned MLE severely underestimates steep slope because small rocks were dropped
        self.assertLess(th["naive_biased_b"], th["corrected_b"])

    def test_05_06_07_empty_insufficient_and_invalid_diameter_handling(self) -> None:
        # Test 5: empty catalogue handling
        empty_cat = load_population_catalogue([], survey_area_m2=10_000.0, source_id="empty_test")
        pipe = Stage03FPopulationPipeline(repo_root=REPO_ROOT)
        empty_res = pipe.run(empty_cat, n_bootstrap=10)
        self.assertEqual(empty_res.observed_sfd_eq.mapped_count, 0)
        self.assertEqual(empty_res.schema_record.validation_status, "NOT_AVAILABLE")
        self.assertIsNone(empty_res.schema_record.estimated_unresolved_density_per_m2)

        # Test 6: insufficient fitting samples -> explicit rejection, no forced convergence
        tiny_fit = fit_distribution_mle(
            np.array([3.1, 3.5, 4.0, 4.5, 5.2]),
            family="power_law",
            d_min_m=3.0,
            survey_area_m2=10_000.0,
            min_sample_size=20,
        )
        self.assertFalse(tiny_fit.accepted_fit)
        self.assertFalse(tiny_fit.converged)
        self.assertIn("Insufficient", tiny_fit.rejection_reason or "")

        # Test 7: invalid diameters (<=0, NaN, mixed definition rejection, invalid survey area)
        raw_bad = [
            {"boulder_id": "bad0", "equivalent_diameter_m": -1.2, "feret_max_m": 2.0, "area_m2": 1.0},
            {"boulder_id": "bad1", "equivalent_diameter_m": float("nan"), "feret_max_m": None},
            {"boulder_id": "good1", "equivalent_diameter_m": 2.5, "feret_max_m": 3.1, "area_m2": 4.9},
        ]
        cat_clean = load_population_catalogue(raw_bad, survey_area_m2=100.0, source_id="bad_filter")
        self.assertEqual(cat_clean.total_records, 1)
        self.assertEqual(len(cat_clean.rejected_invalid_records), 2)

        with self.assertRaises(ValueError):
            cat_clean.extract_diameters("mixed_diameters")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            load_population_catalogue([], survey_area_m2=0.0)

    def test_08_surveyed_area_normalization_and_diameter_separation(self) -> None:
        # Test 8: Valid surveyed area normalizes density instead of nominal extent; eq vs feret stay distinct
        cat_nom = load_population_catalogue(
            [
                {"boulder_id": "b1", "equivalent_diameter_m": 2.0, "feret_max_m": 4.0, "area_m2": 3.14},
                {"boulder_id": "b2", "equivalent_diameter_m": 3.0, "feret_max_m": 6.0, "area_m2": 7.07},
            ],
            survey_area_m2=500.0,
            nominal_raster_area_m2=1000.0,
            source_id="partial_survey",
        )
        sfd_eq = compute_observed_size_frequency(cat_nom, diameter_definition="equivalent_diameter_m")
        sfd_fer = compute_observed_size_frequency(cat_nom, diameter_definition="feret_max_m")
        self.assertAlmostEqual(sfd_eq.total_density_per_m2, 2.0 / 500.0, places=8)
        self.assertNotAlmostEqual(sfd_eq.total_density_per_m2, 2.0 / 1000.0, places=5)
        self.assertAlmostEqual(sfd_eq.active_summary_m["mean"], 2.5, places=4)
        self.assertAlmostEqual(sfd_fer.active_summary_m["mean"], 5.0, places=4)

    def test_09_10_13_14_completeness_extrapolation_abundance_and_double_counting(self) -> None:
        # Test 9: missing benchmark profile -> COMPLETENESS_UNESTABLISHED (never fabricates completeness)
        cat_unb = load_population_catalogue(
            [
                {
                    "boulder_id": f"u{i}",
                    "model_id": "exp_c",
                    "checkpoint_sha256": "373073d0b41b710206278d541d7edc17d552c3fdaf4989c537058fa4ea9ff645",
                    "profile_id": "regional_scan",
                    "gsd_m_per_px": 0.6,
                    "equivalent_diameter_m": 2.5 + 0.1 * i,
                    "feret_max_m": 3.0 + 0.1 * i,
                    "area_m2": 5.0,
                }
                for i in range(40)
            ],
            survey_area_m2=10_000.0,
            source_id="unbenchmarked_region",
        )
        comp = assess_detection_completeness(cat_unb, repo_root=REPO_ROOT)
        self.assertEqual(comp.completeness_status, "COMPLETENESS_UNESTABLISHED")
        self.assertFalse(comp.empirical_completeness_established)
        self.assertFalse(comp.completeness_curve_supported)

        # Test 10: Unsupported size range / extrapolation toward 0 or > 25x ratio rejected
        mod_steep = make_power_law_model(d_min_m=4.0, b=3.2, n_ref_per_m2=0.05)
        with self.assertRaises(ValueError):
            estimate_conditional_unresolved_population(mod_steep, survey_area_m2=1000.0, d_low_m=0.0, d_high_m=4.0)
        far_res = estimate_conditional_unresolved_population(mod_steep, survey_area_m2=1000.0, d_low_m=0.1, d_high_m=4.0)
        self.assertEqual(far_res.output_semantics, "UNSUPPORTED_UNPHYSICAL")

        # Test 13: Physically inconsistent abundance > 100% rejected, NEVER silently clipped to 1.0
        ab_blowup = compute_modelled_rock_abundance(mod_steep, d_low_m=0.2, d_high_m=4.0, survey_area_m2=1000.0)
        self.assertFalse(ab_blowup.physically_consistent)
        self.assertGreater(ab_blowup.modelled_summed_projected_area_fraction, 1.0)
        self.assertTrue(any("UNPHYSICAL_ABUNDANCE" in f for f in ab_blowup.flags))

        # Test 14: Prevention of mapped vs unresolved double-counting + completeness distinction
        mod_mild = make_power_law_model(d_min_m=3.0, b=1.5, n_ref_per_m2=0.01, d_max_m=15.0)
        cat_part = load_population_catalogue(
            [
                {"boulder_id": f"m{i}", "equivalent_diameter_m": 1.2 + 0.05 * i, "feret_max_m": 1.5 + 0.05 * i, "area_m2": 1.2}
                for i in range(10)
            ] + [
                {"boulder_id": f"g{i}", "equivalent_diameter_m": 3.5 + 0.1 * i, "feret_max_m": 4.2 + 0.1 * i, "area_m2": 10.0}
                for i in range(50)
            ],
            survey_area_m2=5_000.0,
            source_id="partial_mapped_check",
        )
        extrap_res = estimate_conditional_unresolved_population(
            mod_mild,
            catalogue=cat_part,
            completeness=comp,
            d_low_m=0.5,
            d_high_m=3.0,
        )
        self.assertEqual(extrap_res.mapped_count_in_interval, 10)
        # Completeness unknown -> strictly sets MODEL_EXTRAPOLATED_TOTAL_IN_INTERVAL and leaves incremental null
        self.assertEqual(extrap_res.output_semantics, "MODEL_EXTRAPOLATED_TOTAL_IN_INTERVAL")
        self.assertIsNone(extrap_res.incremental_unseen_count_in_area)
        self.assertFalse(extrap_res.fabricated_individual_coordinates)

    def test_11_12_22_uncertainty_seed_reproducibility_and_no_coord_fabrication(self) -> None:
        # Tests 11, 12, 22: measurement sensitivity + reproducible seeded spatial block bootstrap + no coords
        cat, _ = generate_synthetic_boulder_catalogue(
            family="truncated_power_law",
            true_params={"b": 1.8},
            d_min_m=1.5,
            d_max_m=15.0,
            n_true=250,
            survey_area_m2=40_000.0,
            seed=99,
        )
        u1 = propagate_population_uncertainty(cat, family="truncated_power_law", d_min_m=1.5, d_max_m=15.0, n_bootstrap=25, seed=77)
        u2 = propagate_population_uncertainty(cat, family="truncated_power_law", d_min_m=1.5, d_max_m=15.0, n_bootstrap=25, seed=77)
        self.assertEqual(u1.param_bootstrap_summary, u2.param_bootstrap_summary)
        self.assertEqual(u1.extrap_density_03_3m_per_m2_interval, u2.extrap_density_03_3m_per_m2_interval)
        self.assertIn("lower_bound_minus_0p5px", u1.measurement_perturbation_sensitivity)
        self.assertIsNone(u1.empirically_validated_predictive_interval)

    def test_15_16_encounter_zero_and_minkowski_footprint(self) -> None:
        # Tests 15 & 16: Poisson 1 - exp(-mu), zero density, zero footprint, center vs Minkowski intersection
        e_zero_d = compute_conditional_poisson_encounter(unresolved_density_per_m2=0.0, effective_footprint_area_m2=10.0)
        self.assertEqual(e_zero_d.p_at_least_one_encounter, 0.0)
        self.assertEqual(e_zero_d.status, "ZERO_RATE_OR_AREA")

        e_zero_a = compute_conditional_poisson_encounter(unresolved_density_per_m2=0.5, effective_footprint_area_m2=0.0)
        self.assertEqual(e_zero_a.p_at_least_one_encounter, 0.0)

        fp_c = FootprintGeometrySpec("pad_c", "circular_lander", physical_radius_m=2.0, representative_obstacle_diameter_m=0.0)
        fp_m = FootprintGeometrySpec("pad_m", "circular_lander", physical_radius_m=2.0, representative_obstacle_diameter_m=1.0, spacecraft_clearance_buffer_m=0.25)
        e_c = compute_conditional_poisson_encounter(unresolved_density_per_m2=0.05, footprint=fp_c, clustering_detected=True)
        e_m = compute_conditional_poisson_encounter(unresolved_density_per_m2=0.05, footprint=fp_m, clustering_detected=True)
        self.assertAlmostEqual(e_m.obstacle_radius_expansion_m, 0.5, places=4)
        self.assertAlmostEqual(e_m.spacecraft_clearance_buffer_m, 0.25, places=4)
        self.assertAlmostEqual(e_m.total_radial_buffer_m, 0.75, places=4)
        self.assertGreater(e_m.effective_footprint_area_m2, e_c.effective_footprint_area_m2)
        self.assertGreater(e_m.p_at_least_one_encounter, e_c.p_at_least_one_encounter)
        self.assertEqual(e_m.status, "HYPOTHETICAL_POISSON_ASSUMPTION_ONLY")
        self.assertFalse(e_m.is_certified_landing_failure_probability)

    def test_17_18_spatial_clustering_and_checkpoint_literature_safeguards(self) -> None:
        # Test 17: strong clustering detection -> REGION_LEVEL_ONLY & clustering warning
        clustered_recs = [
            {
                "boulder_id": f"cl{i}",
                "equivalent_diameter_m": 2.5 + 0.05 * (i % 10),
                "feret_max_m": 3.0,
                "area_m2": 5.0,
                "projected_centroid_m": [10.0 + (i % 5), 10.0 + (i // 5)] if i < 45 else [450.0, 450.0],
                "coverage_valid": True,
            }
            for i in range(50)
        ]
        cat_cl = load_population_catalogue(clustered_recs, survey_area_m2=250_000.0, source_id="clustered_test")
        sp = analyze_spatial_heterogeneity(cat_cl, n_rows=3, n_cols=3)
        self.assertTrue(sp.clustering_detected)
        self.assertEqual(sp.clustering_status, "CLUSTERED")
        self.assertEqual(sp.spatial_support_level, "REGION_LEVEL_ONLY")

        # Test 18: literature transfer & checkpoint mismatch safeguards
        xfer = check_parameter_transfer_validity(
            target_region_id="apollo17", target_gsd_m_per_px=0.6, reference_id="watkins_2019"
        )
        self.assertFalse(xfer["transfer_allowed_without_local_fit"])
        ext = audit_external_validation_availability(target_region_id="apollo17")
        self.assertFalse(ext.has_validated_external_reference)
        div = [c for c in ext.external_references_checked if c.reference_id == "lro_diviner_bandfield_2011"][0]
        self.assertFalse(div.individual_rock_ground_truth)

    def test_19_20_21_apollo17_integration_schema_and_unknown_hazard_preservation(self) -> None:
        # Tests 19, 20, 21: real Apollo 17 integration into Stage 03C & 03D, schema, and UNKNOWN preservation
        analysis = _load_apollo17_analysis(REPO_ROOT)
        dem = load_raster_product(REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "terrain" / "dem.tif", expected_role="dem_elevation_m")
        cov = load_raster_product(REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif", expected_role="discrete_coverage_mask")

        unc_summary = json.loads((REPO_ROOT / "science" / "reports" / "apollo17_uncertainty_v1" / "apollo17_uncertainty_scenarios_summary.json").read_text(encoding="utf-8"))
        survey_area = float(unc_summary["scenarios"]["scenario_a_general_screening"]["coverage_summary"]["observed_area_m2"])
        cat_a17 = load_population_catalogue(
            REPO_ROOT / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json",
            survey_area_m2=survey_area,
            source_id="apollo17_orthomosaic_60cm",
        )
        pipe_f = Stage03FPopulationPipeline(repo_root=REPO_ROOT)
        res_f = pipe_f.run(cat_a17, n_bootstrap=20, seed=42)

        rec = res_f.schema_record
        self.assertEqual(rec.schema_version, POPULATION_SCHEMA_VERSION)
        self.assertIn(rec.validation_status, ALLOWED_POPULATION_STATUSES)
        # Apollo 17 with regional_scan (unbenchmarked) + G1 pending MUST stay DESCRIPTIVE_ONLY with null unresolved estimate!
        self.assertEqual(rec.validation_status, "DESCRIPTIVE_ONLY")
        self.assertIsNone(rec.estimated_unresolved_density_per_m2)
        self.assertEqual(rec.observed_population_count, 237)
        self.assertEqual(rec.completeness_model_status, "COMPLETENESS_UNESTABLISHED")
        self.assertFalse(rec.provenance["fabricated_individual_coordinates"])

        # Verify Stage 03C & Stage 03D integration never flips UNKNOWN -> LOW_MAPPED_HAZARD or fabricates safety score
        hpipe = Stage03HazardPipeline()
        hcfg = HazardThresholdConfig()
        h_base = hpipe.run(analysis, hcfg, dem=dem, coverage=cov)
        h_pop = hpipe.run(analysis, hcfg, dem=dem, coverage=cov, population_record=rec.to_dict())
        self.assertTrue(np.array_equal(h_base.classification.hazard_class_grid, h_pop.classification.hazard_class_grid))
        self.assertEqual(h_pop.population_model_status, "DESCRIPTIVE_ONLY")

        upipe = Stage03DUncertaintyPipeline(repo_root=REPO_ROOT)
        mission = general_terrain_screening_mission()
        u_base = upipe.run(analysis, hazard_config=hcfg, mission=mission, dem=dem, coverage=cov)
        u_pop = upipe.run(analysis, hazard_config=hcfg, mission=mission, dem=dem, coverage=cov, population_record=rec.to_dict())
        self.assertTrue(np.array_equal(u_base.propagation.propagated_hazard_grid, u_pop.propagation.propagated_hazard_grid))
        self.assertIsNone(u_pop.certified_landing_safety_score)
        self.assertEqual(u_pop.population_model_status, "DESCRIPTIVE_ONLY")


if __name__ == "__main__":
    unittest.main()
