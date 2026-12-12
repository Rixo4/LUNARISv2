"""Stage 03F (LUNARIS HORIZON) Apollo 17 & synthetic verification demo (Tasks 16 & 17)."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from science.geospatial.raster import load_raster_product
from science.hazards.thresholds import HazardThresholdConfig
from science.measurements.boulder import BoulderAnalysisResult
from science.population import (
    FootprintGeometrySpec,
    Stage03FPopulationPipeline,
    compute_conditional_poisson_encounter,
    evaluate_synthetic_population_suite,
    load_population_catalogue,
)
from science.schemas.contracts import BoulderCatalogueRecord, Stage02DetectionsInterchange
from science.uncertainty.compatibility import general_terrain_screening_mission
from science.uncertainty.pipeline import Stage03DUncertaintyPipeline


def _load_apollo17_analysis(repo_root: Path) -> BoulderAnalysisResult:
    """Reconstruct immutable Stage 03B/03E `BoulderAnalysisResult` from cached JSON (zero AI inference)."""
    cat_path = repo_root / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json"
    if not cat_path.exists():
        cat_path = repo_root / "science" / "reports" / "apollo17_exp_c_regional_v1" / "boulder_catalogue.json"
    man_path = repo_root / "science" / "reports" / "apollo17_exp_c_regional_v1" / "apollo17_run_manifest.json"
    ortho_path = repo_root / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif"

    payload = json.loads(cat_path.read_text(encoding="utf-8"))
    raw_records = payload["records"] if isinstance(payload, dict) and "records" in payload else payload
    manifest = json.loads(man_path.read_text(encoding="utf-8"))

    records: list[BoulderCatalogueRecord] = []
    for d in raw_records:
        records.append(
            BoulderCatalogueRecord(
                boulder_id=d["boulder_id"],
                source_image=d["source_image"],
                model_id=d["model_id"],
                checkpoint_sha256=d["checkpoint_sha256"],
                profile_id=d["profile_id"],
                confidence_raw=d["confidence_raw"],
                confidence_calibrated=d.get("confidence_calibrated"),
                bbox_px=d["bbox_px"],
                polygon_px=d["polygon_px"],
                pixel_centroid=d["pixel_centroid"],
                projected_centroid_m=d.get("projected_centroid_m"),
                lunar_lon_lat_deg=d.get("lunar_lon_lat_deg"),
                crs=d["crs"],
                gsd_m_per_px=d.get("gsd_m_per_px"),
                pixel_area=d["pixel_area"],
                area_m2=d.get("area_m2"),
                feret_max_px=d["feret_max_px"],
                feret_max_m=d.get("feret_max_m"),
                feret_min_px=d["feret_min_px"],
                feret_min_m=d.get("feret_min_m"),
                equivalent_diameter_px=d["equivalent_diameter_px"],
                equivalent_diameter_m=d.get("equivalent_diameter_m"),
                major_axis_m=d.get("major_axis_m"),
                minor_axis_m=d.get("minor_axis_m"),
                aspect_ratio=d.get("aspect_ratio"),
                perimeter_m=d.get("perimeter_m"),
                height_m=d.get("height_m"),
                dem_elevation_m=d.get("dem_elevation_m"),
                dem_slope_deg=d.get("dem_slope_deg"),
                coverage_valid=d.get("coverage_valid"),
                uncertainty_flags=d.get("uncertainty_flags", []),
                detectability_note=d.get("detectability_note", ""),
                provenance=d.get("provenance", {}),
                polygon_projected_m=d.get("polygon_projected_m"),
                polygon_lunar_lon_lat_deg=d.get("polygon_lunar_lon_lat_deg"),
                uncertainty=d.get("uncertainty", {}),
                raw_detection_snapshot=d.get("raw_detection_snapshot", {}),
            )
        )

    raster = load_raster_product(ortho_path, expected_role="orthomosaic_imagery")
    first = records[0]
    s02 = Stage02DetectionsInterchange(
        source_image=str(ortho_path.name),
        model_id=first.model_id,
        checkpoint_path="",
        checkpoint_sha256=first.checkpoint_sha256,
        profile_id=first.profile_id,
        method=str(first.provenance.get("method", "overlapping_tiled_native")),
        gsd_m_per_px=first.gsd_m_per_px,
        latency_ms=None,
        head_max_det=1000,
        scientifically_optimized=bool(first.provenance.get("scientifically_optimized", False)),
        g1_status=str(first.provenance.get("g1_status", "G1_NOT_PASSED_FALLBACK_ACTIVE")),
        detections=tuple(r.raw_detection_snapshot for r in records),
    )
    return BoulderAnalysisResult(
        source_raster=raster,
        stage02=s02,
        records=tuple(records),
        lunar_feature_collection={},
        registration=None,
        runtime_sec=0.0,
        summary=manifest.get("summary", {}),
    )


def _render_visualizations(
    *,
    out_dir: Path,
    res: Any,
    synth_suite: dict[str, Any],
) -> dict[str, str]:
    """Generate publication-quality Task 17 figures strictly separating observed vs fitted vs unvalidated extrapolation."""
    paths: dict[str, str] = {}

    # Figure 1: Observed SFD + Candidate Models + Cutoff Sensitivity + Fractional Area
    fig1_path = out_dir / "apollo17_sfd_and_model_comparison.png"
    fig, axes = plt.subplots(2, 2, figsize=(15, 11), dpi=160)

    # Panel A: Log-Log Cumulative SFD
    ax = axes[0, 0]
    d_eq = np.asarray(res.observed_sfd_eq.sorted_diameters_m, dtype=np.float64)
    n_eq = np.asarray(res.observed_sfd_eq.cumulative_density_per_m2, dtype=np.float64)
    d_fer = np.asarray(res.observed_sfd_feret.sorted_diameters_m, dtype=np.float64)
    n_fer = np.asarray(res.observed_sfd_feret.cumulative_density_per_m2, dtype=np.float64)

    ax.axvspan(0.3, 3.0, color="#f8d7da", alpha=0.45, label="Sub-5px / Unvalidated Extrapolation Zone (<3.0 m)")
    ax.step(d_eq, n_eq, where="post", color="#0d6efd", lw=2.0, label="Observed Equivalent Circular D (N=237)")
    ax.step(d_fer, n_fer, where="post", color="#6c757d", lw=1.4, ls=":", label="Observed Max Feret D (Reported Separately)")

    d_cut = res.model_comparison.d_min_m
    ax.axvline(d_cut, color="#212529", lw=1.5, ls="--", label=f"Reference Fitting Cutoff ({d_cut:.2f} m)")

    styles = {
        "power_law": ("#dc3545", "-."),
        "exponential": ("#198754", "--"),
        "truncated_power_law": ("#fd7e14", "-"),
    }
    d_grid_fit = np.geomspace(d_cut, float(d_eq.max()), 150)
    d_grid_ext = np.geomspace(0.3, d_cut, 80)
    for fam, (col, ls) in styles.items():
        fit = res.fit_results.get(fam)
        if fit and fit.accepted_fit and fit.model:
            ax.plot(d_grid_fit, fit.model.cumulative_number_density(d_grid_fit), color=col, ls=ls, lw=1.8, label=f"Fitted {fam} (D>={d_cut:.1f}m)")
            y_ext = np.array([fit.model._untruncated_extrapolated_cum_density(float(dv)) for dv in d_grid_ext])
            ax.plot(d_grid_ext, y_ext, color=col, ls=":", lw=1.3, alpha=0.75)

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.28, 22.0)
    ax.set_xlabel("Boulder Diameter D (m)")
    ax.set_ylabel("Cumulative Number Density N(>=D) (m^-2)")
    ax.set_title("A. Observed Cumulative SFD vs Candidate Fits (Observed vs Extrapolated)")
    ax.grid(True, which="both", ls=":", alpha=0.5)
    ax.legend(fontsize=7.5, loc="lower left")

    # Panel B: Differential Size Histogram
    ax = axes[0, 1]
    bins = res.observed_sfd_eq.log_bins
    mids = [b.d_mid_geom_m for b in bins]
    diffs = [b.differential_density_per_m2_per_m for b in bins]
    widths = [b.bin_width_m for b in bins]
    yerrs = [b.poisson_count_sigma / (res.catalogue.survey_area_m2 * b.bin_width_m) for b in bins]
    ax.bar(mids, diffs, width=[w * 0.85 for w in widths], color="#0d6efd", alpha=0.65, edgecolor="#084298", label="Observed Eq. Diam Differential SFD")
    ax.errorbar(mids, diffs, yerr=yerrs, fmt="none", ecolor="#212529", capsize=3, lw=1.0)
    ax.axvline(3.0, color="#dc3545", ls="--", lw=1.5, label="Provisional 5 px Floor (3.00 m)")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Geometric Bin Center D (m)")
    ax.set_ylabel("Differential SFD dN / (dD * Area) (m^-3)")
    ax.set_title("B. Differential Population Histogram & Turnaround Check")
    ax.grid(True, which="both", ls=":", alpha=0.5)
    ax.legend(fontsize=8)

    # Panel C: Cutoff Sensitivity
    ax = axes[1, 0]
    cuts = [r["d_min_m"] for r in res.cutoff_sensitivity if r["accepted_fit"]]
    bs = [r["params"]["b"] for r in res.cutoff_sensitivity if r["accepted_fit"]]
    ses = [r["parameter_se"].get("b") or 0.0 for r in res.cutoff_sensitivity if r["accepted_fit"]]
    ksp = [r["ks_pvalue"] for r in res.cutoff_sensitivity if r["accepted_fit"]]
    ax.errorbar(cuts, bs, yerr=ses, marker="o", color="#dc3545", capsize=4, lw=2.0, label="Power-Law MLE Exponent b (+/- SE)")
    ax.set_xlabel("Lower Fitting Cutoff d_min (m)")
    ax.set_ylabel("Estimated Power-Law Slope b", color="#dc3545")
    ax.set_title("C. Lower-Cutoff Sensitivity Analysis (Parameter Stability)")
    ax.grid(True, ls=":", alpha=0.5)
    ax2 = ax.twinx()
    ax2.plot(cuts, ksp, marker="s", color="#198754", ls="--", lw=1.5, label="KS Bootstrap p-value")
    ax2.set_ylabel("KS Monte Carlo p-value", color="#198754")
    ax2.set_ylim(0, 1.05)

    # Panel D: Observed Cumulative Fractional Rock Area
    ax = axes[1, 1]
    frac_area = np.asarray(res.observed_sfd_eq.cumulative_mapped_fractional_area, dtype=np.float64) * 100.0
    ax.step(d_eq, frac_area, where="post", color="#0d6efd", lw=2.0, label="Observed Mapped Polygon Fractional Area (%)")
    sel_fit = res.fit_results.get(res.selected_family)
    if sel_fit and sel_fit.accepted_fit and sel_fit.model:
        d_top = float(sel_fit.model.d_max_m) if sel_fit.model.d_max_m is not None else float(d_eq.max()) * 1.05
        d_a = np.geomspace(d_cut, float(d_eq.max()) * 0.98, 40)
        mod_f = [sel_fit.model.interval_projected_fractional_area(float(dv), d_top) * 100.0 for dv in d_a]
        ax.plot(d_a, mod_f, color="#fd7e14", ls="--", lw=2.0, label=f"Modelled Area (D >= d_cut, {res.selected_family})")
    ax.set_xscale("log")
    ax.set_xlabel("Boulder Diameter D (m)")
    ax.set_ylabel("Cumulative Fractional Area (%)")
    ax.set_title("D. Cumulative Mapped Area Fraction (Distinct from N(>=D))")
    ax.grid(True, which="both", ls=":", alpha=0.5)
    ax.legend(fontsize=8)

    fig.suptitle(
        "LUNARIS Stage 03F (Apollo 17 | EXP-C regional_scan): Observed SFD & Conditional Fits\n"
        "NOTE: Completeness Unestablished & G1 Pending — Fits Are Descriptive/Exploratory Only",
        fontsize=12, fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(fig1_path, bbox_inches="tight")
    plt.close(fig)
    paths["apollo17_sfd_and_model_comparison_png"] = str(fig1_path)

    # Figure 2: Completeness Evidence, Spatial Strata, Extrapolation Uncertainty & Mapped vs Conditional
    fig2_path = out_dir / "apollo17_completeness_and_uncertainty.png"
    fig, axes = plt.subplots(2, 2, figsize=(15, 11), dpi=160)

    # Panel A: Completeness Benchmark Evidence
    ax = axes[0, 0]
    from science.uncertainty.detectability import DetectabilityRegistry
    reg = DetectabilityRegistry.from_workspace()
    bands = ["1_to_3px", "gt_3_to_5px", "gt_5_to_10px", "gt_10px"]
    std_entry = reg._entries.get((res.catalogue.checkpoint_sha256.lower(), "standard_yolo"))
    recalls = []
    lo_errs = []
    hi_errs = []
    for bk in bands:
        bdat = (std_entry or {}).get("pixel_bands", {}).get(bk, {}) if std_entry else {}
        rec = bdat.get("recall")
        if rec is None:
            recalls.append(0.0)
            lo_errs.append(0.0)
            hi_errs.append(0.0)
        else:
            recalls.append(float(rec))
            gt = int(bdat["gt_count"])
            tp = int(bdat["tp"])
            from science.uncertainty.detectability import wilson_binomial_interval
            wlo, whi = wilson_binomial_interval(tp, gt)
            lo_errs.append(float(rec) - float(wlo or rec))
            hi_errs.append(float(whi or rec) - float(rec))
    x_pos = np.arange(len(bands))
    ax.bar(x_pos, recalls, yerr=[lo_errs, hi_errs], capsize=5, color=["#adb5bd", "#ffc107", "#0d6efd", "#0d6efd"], edgecolor="#212529")
    ax.axhline(0.90, color="#dc3545", ls="--", lw=1.6, label="Mission Recall Target (0.90)")
    ax.set_xticks(x_pos)
    ax.set_xticklabels(["1-3 px\n(0 GT labels)", ">3-5 px", ">5-10 px", ">10 px"])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Stage 02 Mask Recall (with 95% Wilson CI)")
    ax.set_title("A. Completeness Evidence Panel (EXP-C val Proxy; regional_scan Unbenchmarked)")
    ax.text(0.02, 0.82, "5 px floor is NOT 100% completeness\n& regional_scan has 0 val benchmarks", transform=ax.transAxes, fontsize=8.5, bbox=dict(boxstyle="round", facecolor="#fff3cd", edgecolor="#856404"))
    ax.legend(fontsize=8)
    ax.grid(True, axis="y", ls=":", alpha=0.5)

    # Panel B: Coarse 3x3 Spatial Dispersion
    ax = axes[0, 1]
    cnt_grid = np.array(res.spatial.quadrat_counts, dtype=float).reshape(res.spatial.grid_rows_x_cols)
    im = ax.imshow(cnt_grid, cmap="YlOrBr", origin="lower")
    for r in range(cnt_grid.shape[0]):
        for c in range(cnt_grid.shape[1]):
            ax.text(c, r, f"n={int(cnt_grid[r, c])}", ha="center", va="center", color="#212529", fontweight="bold")
    fig.colorbar(im, ax=ax, label="Mapped Boulders per ~28,190 m^2 Block")
    ax.set_title(
        f"B. Coarse 3x3 Spatial Heterogeneity ({res.spatial.spatial_support_level})\n"
        f"Dispersion I={res.spatial.dispersion_index_var_to_mean:.2f}, Clark-Evans R={res.spatial.clark_evans_nearest_neighbor_r:.2f} ({res.spatial.clustering_status})"
    )
    ax.set_xlabel("West -> East Block Index")
    ax.set_ylabel("South -> North Block Index")

    # Panel C: Model-Conditional Extrapolation Uncertainty Comparison
    ax = axes[1, 0]
    fam_names = ["power_law", "truncated_power_law", "exponential", "weibull"]
    dens_vals = []
    for fm in fam_names:
        v = (res.uncertainty.model_choice_sensitivity_span.get(fm) or {}).get("extrap_density_03_3m_per_m2") if res.uncertainty else None
        dens_vals.append(float(v) if v is not None else 0.0)
    bars = ax.bar(fam_names, dens_vals, color=["#dc3545", "#fd7e14", "#198754", "#6f42c1"], alpha=0.8)
    ax.set_ylabel("Hypothetical Extrapolated N(0.3..3.0 m) (/m^2)")
    ax.set_title("C. Cross-Model Extrapolation Divergence [0.3, 3.0] m (Unvalidated!)")
    for b_bar, val in zip(bars, dens_vals):
        ax.text(b_bar.get_x() + b_bar.get_width() / 2, val, f"{val:.3f}", ha="center", va="bottom", fontsize=8.5)
    ax.tick_params(axis="x", rotation=15)
    ax.grid(True, axis="y", ls=":", alpha=0.5)

    # Panel D: Mapped vs Modelled Scenario Abundance (No Location Fabrication)
    ax = axes[1, 1]
    mapped_pct = res.observed_sfd_eq.mapped_fractional_area * 100.0
    ab_vals = [mapped_pct]
    ab_labels = ["Observed Mapped\n(D>=1.59m)"]
    ab_cols = ["#0d6efd"]
    for fm in ("truncated_power_law", "exponential", "power_law"):
        v = (res.uncertainty.model_choice_sensitivity_span.get(fm) or {}).get("extrap_abundance_03_3m_fraction") if res.uncertainty else None
        if v is not None:
            ab_vals.append(float(v) * 100.0)
            ab_labels.append(f"Hypothetical {fm}\n([0.3, 3.0] m)")
            ab_cols.append("#fd7e14" if fm != "power_law" else "#dc3545")
    b2 = ax.bar(ab_labels, ab_vals, color=ab_cols, alpha=0.8)
    for b_bar, val in zip(b2, ab_vals):
        ax.text(b_bar.get_x() + b_bar.get_width() / 2, val, f"{val:.2f}%", ha="center", va="bottom", fontsize=8.5)
    ax.set_ylabel("Projected Rock Area Fraction (%)")
    ax.set_title("D. Mapped Visible Area vs Experimental Conditional Model Scenarios")
    ax.tick_params(axis="x", rotation=12)
    ax.grid(True, axis="y", ls=":", alpha=0.5)

    fig.suptitle(
        "LUNARIS Stage 03F: Completeness Limitations, Spatial Clustering & Extrapolation Sensitivity\n"
        "WARNING: Unobserved boulder locations are NOT predicted; sub-resolution estimates are unvalidated.",
        fontsize=12, fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(fig2_path, bbox_inches="tight")
    plt.close(fig)
    paths["apollo17_completeness_and_uncertainty_png"] = str(fig2_path)

    # Figure 3: Synthetic Mathematical Validation + Conditional Encounter Curves
    fig3_path = out_dir / "synthetic_horizon_validation_and_encounter.png"
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), dpi=160)

    ax = axes[0]
    cases = synth_suite["cases"]
    labels_s = []
    true_vals = []
    est_vals = []
    for c in cases:
        if "b" in c["true_params"]:
            labels_s.append(c["case"].replace("synthetic_", "").replace("_", "\n"))
            true_vals.append(c["true_params"]["b"])
            if "fitted_params" in c:
                est_vals.append(c["fitted_params"]["b"])
            else:
                est_vals.append(c["corrected_b"])
        elif "lambda_per_m" in c["true_params"]:
            labels_s.append(c["case"].replace("synthetic_", "").replace("_", "\n"))
            true_vals.append(c["true_params"]["lambda_per_m"])
            est_vals.append(c["fitted_params"]["lambda_per_m"])
    xs_s = np.arange(len(labels_s))
    ax.bar(xs_s - 0.18, true_vals, width=0.35, color="#6c757d", label="Analytical Ground Truth Parameter")
    ax.bar(xs_s + 0.18, est_vals, width=0.35, color="#198754", label="Recovered MLE / Corrected MLE")
    ax.set_xticks(xs_s)
    ax.set_xticklabels(labels_s, fontsize=8)
    ax.set_ylabel("Parameter Value (b dimensionless or lambda m^-1)")
    ax.set_title("A. Synthetic Population Recovery (Labeled Mathematical Verification)")
    ax.legend(fontsize=8)
    ax.grid(True, axis="y", ls=":", alpha=0.5)

    ax = axes[1]
    fp_areas = np.linspace(0.5, 40.0, 80)
    lam_hyp = 0.05  # Illustrative 0.05 /m^2 synthetic Poisson rate
    p_center = [
        compute_conditional_poisson_encounter(
            unresolved_density_per_m2=lam_hyp,
            effective_footprint_area_m2=float(a),
            completeness_established=True,
        ).p_at_least_one_encounter
        for a in fp_areas
    ]
    # Expanded Minkowski area for 0.8 m diameter obstacle on square footprint of area A
    p_mink = [
        compute_conditional_poisson_encounter(
            unresolved_density_per_m2=lam_hyp,
            footprint=FootprintGeometrySpec(
                footprint_id="demo",
                footprint_shape="rectangular_rover_or_pad",
                width_m=math.sqrt(float(a)),
                length_m=math.sqrt(float(a)),
                representative_obstacle_diameter_m=0.8,
            ),
            completeness_established=True,
        ).p_at_least_one_encounter
        for a in fp_areas
    ]
    ax.plot(fp_areas, p_center, color="#0d6efd", lw=2.0, label="Obstacle-Center Model (D_obs = 0 m)")
    ax.plot(fp_areas, p_mink, color="#fd7e14", lw=2.0, ls="--", label="Physical Intersection Minkowski (D_obs = 0.8 m)")
    ax.set_xlabel("Nominal Footprint Area A_nom (m^2)")
    ax.set_ylabel("Conditional P(>=1 Encounter)")
    ax.set_title("B. Hypothetical Poisson Encounter Interface (rho=0.05/m^2 Illustration)")
    ax.text(0.04, 0.08, "HYPOTHETICAL POINT-PROCESS INTERFACE ONLY\nNOT certified spacecraft landing-failure probability", transform=ax.transAxes, fontsize=8, bbox=dict(boxstyle="round", facecolor="#f8d7da", edgecolor="#842029"))
    ax.legend(fontsize=8)
    ax.grid(True, ls=":", alpha=0.5)

    fig.tight_layout()
    fig.savefig(fig3_path, bbox_inches="tight")
    plt.close(fig)
    paths["synthetic_horizon_validation_and_encounter_png"] = str(fig3_path)

    return paths


def main() -> None:
    t0 = time.perf_counter()
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "science" / "reports" / "apollo17_population_v1"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load exact valid surveyed area & visibility summary from Stage 03D outputs (never nominal extent!)
    unc_summary_path = repo_root / "science" / "reports" / "apollo17_uncertainty_v1" / "apollo17_uncertainty_scenarios_summary.json"
    unc_data = json.loads(unc_summary_path.read_text(encoding="utf-8"))
    scen_a = unc_data["scenarios"]["scenario_a_general_screening"]
    valid_survey_area_m2 = float(scen_a["coverage_summary"]["observed_area_m2"])
    vis_summary = dict(scen_a["visibility_summary"])

    cat_path = repo_root / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json"
    haz_sum_path = repo_root / "science" / "reports" / "apollo17_hazard_v1" / "apollo17_scenarios_summary.json"
    unioned_area_m2 = None
    if haz_sum_path.exists():
        haz_d = json.loads(haz_sum_path.read_text(encoding="utf-8"))
        unioned_area_m2 = float(haz_d["scenarios"]["scenario_a_default"]["rock_abundance_summary"]["mapped_rock_area_m2"])
    catalogue = load_population_catalogue(
        cat_path,
        survey_area_m2=valid_survey_area_m2,
        source_id="apollo17_orthomosaic_60cm",
        nominal_raster_area_m2=840 * 0.6 * 840 * 0.6,
        provenance={"from_stage03d_observed_area_m2": valid_survey_area_m2},
    )

    footprints = (
        FootprintGeometrySpec(
            footprint_id="illustrative_small_rover_center_only",
            footprint_shape="rectangular_rover_or_pad",
            width_m=1.5,
            length_m=2.0,
            representative_obstacle_diameter_m=0.0,
            spacecraft_clearance_buffer_m=0.0,
        ),
        FootprintGeometrySpec(
            footprint_id="illustrative_small_rover_obs_d0p5m_r0p25m",
            footprint_shape="rectangular_rover_or_pad",
            width_m=1.5,
            length_m=2.0,
            representative_obstacle_diameter_m=0.5,
            spacecraft_clearance_buffer_m=0.0,
        ),
        FootprintGeometrySpec(
            footprint_id="illustrative_small_rover_obs_d0p5m_plus_0p25m_clr",
            footprint_shape="rectangular_rover_or_pad",
            width_m=1.5,
            length_m=2.0,
            representative_obstacle_diameter_m=0.5,
            spacecraft_clearance_buffer_m=0.25,
        ),
        FootprintGeometrySpec(
            footprint_id="illustrative_lander_4m_pad_obs_d0p5m_r0p25m",
            footprint_shape="circular_lander",
            physical_radius_m=2.0,
            representative_obstacle_diameter_m=0.5,
            spacecraft_clearance_buffer_m=0.0,
        ),
    )

    pipe = Stage03FPopulationPipeline(repo_root=repo_root)
    pop_res = pipe.run(
        catalogue,
        diameter_definition="equivalent_diameter_m",
        unresolved_interval_m=(0.3, 3.0),
        visibility_summary=vis_summary,
        n_bootstrap=100,
        seed=42,
        footprints=footprints,
        unioned_occupied_rock_area_m2=unioned_area_m2,
    )

    # Also evaluate Feret max SFD separately as non-merged check
    pop_feret = pipe.run(
        catalogue,
        diameter_definition="feret_max_m",
        unresolved_interval_m=(0.3, 3.0),
        visibility_summary=vis_summary,
        n_bootstrap=40,
        seed=42,
    )

    # Synthetic analytical parameter-recovery verification suite
    synth_suite = evaluate_synthetic_population_suite(seed=2026)

    # Stage 03D integration check preserving UNKNOWN & HIGH_MAPPED_HAZARD
    analysis = _load_apollo17_analysis(repo_root)
    dem_path = repo_root / "scientific_data" / "sample_regions" / "apollo17" / "terrain" / "dem.tif"
    cov_path = repo_root / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif"
    dem = load_raster_product(dem_path, expected_role="dem_elevation_m")
    cov = load_raster_product(cov_path, expected_role="discrete_coverage_mask")

    unc_pipe = Stage03DUncertaintyPipeline(repo_root=repo_root)
    hcfg = HazardThresholdConfig()
    mission = general_terrain_screening_mission()
    unc_base = unc_pipe.run(analysis, hazard_config=hcfg, mission=mission, dem=dem, coverage=cov)
    unc_with_pop = unc_pipe.run(
        analysis,
        hazard_config=hcfg,
        mission=mission,
        dem=dem,
        coverage=cov,
        population_record=pop_res.schema_record.to_dict(),
        conditional_encounter_estimates=[e.to_dict() for e in pop_res.encounter_estimates],
    )

    # Verify strict hazard preservation invariant
    hazard_grids_identical = bool(
        np.array_equal(unc_base.propagation.propagated_hazard_grid, unc_with_pop.propagation.propagated_hazard_grid)
    )

    fig_paths = _render_visualizations(out_dir=out_dir, res=pop_res, synth_suite=synth_suite)

    schema_out_path = out_dir / "apollo17_population_record.json"
    schema_out_path.write_text(json.dumps(pop_res.schema_record.to_dict(), indent=2), encoding="utf-8")

    summary_payload = {
        "apollo17_population": pop_res.to_summary_dict(),
        "apollo17_feret_max_comparison_summary": {
            "schema_record": pop_feret.schema_record.to_dict(),
            "model_comparison": pop_feret.model_comparison.to_dict(),
        },
        "synthetic_validation_suite": synth_suite,
        "stage03d_integration": {
            "population_model_status_exposed": unc_with_pop.population_model_status,
            "certified_landing_safety_score": unc_with_pop.certified_landing_safety_score,
            "hazard_grids_identical_to_base": hazard_grids_identical,
            "area_stats_preserved": unc_with_pop.propagation.area_stats,
        },
        "visualizations": fig_paths,
        "total_demo_runtime_ms": round((time.perf_counter() - t0) * 1000.0, 3),
    }
    summary_path = out_dir / "apollo17_population_summary.json"
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    print(json.dumps({
        "validation_status": pop_res.schema_record.validation_status,
        "completeness_status": pop_res.completeness.completeness_status,
        "d_min_fit_m": pop_res.schema_record.fitting_diameter_min_m,
        "n_fit": pop_res.schema_record.fitting_population_count,
        "selected_family": pop_res.selected_family,
        "best_in_sample_aic": pop_res.model_comparison.best_in_sample_aic_family,
        "best_ks": pop_res.model_comparison.best_ks_family,
        "spatial_support": pop_res.spatial.spatial_support_level,
        "clustering_status": pop_res.spatial.clustering_status,
        "hazard_grids_identical_to_base": hazard_grids_identical,
        "total_demo_runtime_ms": summary_payload["total_demo_runtime_ms"],
    }, indent=2))


if __name__ == "__main__":
    main()
