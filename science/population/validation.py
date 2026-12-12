"""External validation provenance checks & analytical synthetic population recovery suite (Tasks 13 & 18)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np

from science.population.catalogue import PopulationCatalogue, load_population_catalogue
from science.population.distributions import DistributionFamily
from science.population.fitting import fit_distribution_mle
from science.population.literature import VERIFIED_LUNAR_POPULATION_LITERATURE


@dataclass(frozen=True)
class ExternalReferenceCheck:
    """Provenance audit of one potential external reference source for local validation."""

    reference_id: str
    reference_type: str
    geographic_overlap_verified: bool
    compatible_resolution_and_footprint: bool
    individual_rock_ground_truth: bool
    available_in_workspace: bool
    usable_for_unresolved_validation: bool
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class ExternalValidationReport:
    """Honest scene-level external validation audit (refuses unrelated regions & Diviner point-rock misuse)."""

    target_region_id: str
    has_validated_external_reference: bool
    external_references_checked: tuple[ExternalReferenceCheck, ...]
    conclusion: str
    validation_status_allowed: str  # "EXPERIMENTAL_CONDITIONAL" | "DESCRIPTIVE_ONLY" (never "INDEPENDENTLY_VALIDATED" without overlap!)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_region_id": self.target_region_id,
            "has_validated_external_reference": self.has_validated_external_reference,
            "external_references_checked": [asdict(r) for r in self.external_references_checked],
            "conclusion": self.conclusion,
            "validation_status_allowed": self.validation_status_allowed,
        }


def audit_external_validation_availability(
    *,
    target_region_id: str,
    repo_root: str | Path | None = None,
    has_co_located_highres_nac: bool = False,
    has_co_located_human_counts: bool = False,
    has_co_located_descent_or_surface_counts: bool = False,
) -> ExternalValidationReport:
    """Verify whether genuine overlapping independent rock observations exist for `target_region_id`."""
    _ = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    checks = [
        ExternalReferenceCheck(
            reference_id="higher_res_lroc_nac_imagery",
            reference_type="Orbital NAC sub-0.5 m/px single-frame optical verification",
            geographic_overlap_verified=has_co_located_highres_nac,
            compatible_resolution_and_footprint=has_co_located_highres_nac,
            individual_rock_ground_truth=has_co_located_highres_nac,
            available_in_workspace=has_co_located_highres_nac,
            usable_for_unresolved_validation=has_co_located_highres_nac,
            limitations=(
                "Workspace Apollo 17 bundle contains 0.6 m/px mosaic (`NAC_DTM_APOLLO17_2M_MOSAIC_60CM`) only; "
                "no higher-resolution single-frame NAC image or co-located <0.3 m/px check image is bundled locally.",
            ),
        ),
        ExternalReferenceCheck(
            reference_id="human_reviewed_local_catalogue",
            reference_type="Independent local human boulder survey inside target AOI",
            geographic_overlap_verified=has_co_located_human_counts,
            compatible_resolution_and_footprint=has_co_located_human_counts,
            individual_rock_ground_truth=has_co_located_human_counts,
            available_in_workspace=has_co_located_human_counts,
            usable_for_unresolved_validation=has_co_located_human_counts,
            limitations=(
                "Stage 01/02 human review tiles come from cratered dataset tiles (`shared_evaluation_v1`, with 25 disputed tiles pending); "
                "none overlap the Apollo 17 504x504 m Taurus-Littrow AOI.",
            ),
        ),
        ExternalReferenceCheck(
            reference_id="apollo17_surface_traverse_or_descent",
            reference_type="Apollo 17 surface traverse / descent close-up rock counts",
            geographic_overlap_verified=has_co_located_descent_or_surface_counts,
            compatible_resolution_and_footprint=has_co_located_descent_or_surface_counts,
            individual_rock_ground_truth=has_co_located_descent_or_surface_counts,
            available_in_workspace=has_co_located_descent_or_surface_counts,
            usable_for_unresolved_validation=has_co_located_descent_or_surface_counts,
            limitations=(
                "No co-registered Apollo 17 traverse surface pebble survey or descent image footprint file exists locally for the 504x504 m AOI; "
                "literature Apollo/Chang'e sites cannot validate local terrain without geographic & footprint matching.",
            ),
        ),
        ExternalReferenceCheck(
            reference_id="lro_diviner_bandfield_2011",
            reference_type=VERIFIED_LUNAR_POPULATION_LITERATURE["bandfield_2011"].citation,
            geographic_overlap_verified=False,
            compatible_resolution_and_footprint=False,
            individual_rock_ground_truth=False,  # Hard invariant!
            available_in_workspace=False,
            usable_for_unresolved_validation=False,
            limitations=(
                "Bandfield et al. (2011) Diviner RA has ~120-240 m/px footprint and measures nighttime thermal areal fraction ONLY; "
                "Diviner products MUST NOT be treated as individual boulder ground truth and cannot validate <2 m count distributions.",
            ),
        ),
        ExternalReferenceCheck(
            reference_id="published_watkins_2019_and_wang_wu_2018",
            reference_type="Published LROC / descent rock SFDs (different regions)",
            geographic_overlap_verified=False,
            compatible_resolution_and_footprint=False,
            individual_rock_ground_truth=False,
            available_in_workspace=True,
            usable_for_unresolved_validation=False,
            limitations=(
                "Published parameters (Watkins et al. 2019 crater rims; Wang/Wu 2018 Chang'e-3 / Luna sites) come from geographically "
                "distinct terrains, resolutions, and diameter definitions; NEVER valid as proof of local Apollo 17 accuracy.",
            ),
        ),
    ]

    any_valid = any(c.usable_for_unresolved_validation for c in checks)
    return ExternalValidationReport(
        target_region_id=target_region_id,
        has_validated_external_reference=any_valid,
        external_references_checked=tuple(checks),
        conclusion=(
            "Co-located independent external ground truth verified."
            if any_valid
            else "NO overlapping independent external rock counts available for this region; "
            "any extrapolated unresolved population remains EXPERIMENTAL / UNVALIDATED."
        ),
        validation_status_allowed="INDEPENDENTLY_VALIDATED" if any_valid else "EXPERIMENTAL_CONDITIONAL",
    )


def generate_synthetic_boulder_catalogue(
    *,
    family: DistributionFamily,
    true_params: dict[str, float],
    d_min_m: float,
    d_max_m: float | None = None,
    n_true: int = 800,
    survey_area_m2: float = 100_000.0,
    seed: int = 123,
    completeness_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    gsd_m_per_px: float = 0.5,
) -> tuple[PopulationCatalogue, np.ndarray]:
    """Generate a reproducible synthetic boulder catalogue for parameter-recovery verification."""
    rng = np.random.default_rng(seed)
    u = rng.uniform(1e-9, 1.0 - 1e-9, size=n_true)

    if family == "power_law":
        b = float(true_params["b"])
        d_true = d_min_m * ((1.0 - u) ** (-1.0 / b))
    elif family == "exponential":
        lam = float(true_params["lambda_per_m"])
        d_true = d_min_m - np.log(1.0 - u) / lam
    elif family == "truncated_power_law":
        assert d_max_m is not None
        b = float(true_params["b"])
        t0 = d_min_m ** (-b)
        t1 = d_max_m ** (-b)
        d_true = (t0 - u * (t0 - t1)) ** (-1.0 / b)
    else:
        raise ValueError(f"Unsupported synthetic test family: {family}")

    if completeness_fn is not None:
        probs = np.clip(np.asarray(completeness_fn(d_true), dtype=np.float64), 0.0, 1.0)
        keep = rng.uniform(0.0, 1.0, size=n_true) < probs
        d_obs = d_true[keep]
    else:
        d_obs = d_true

    side = math.sqrt(survey_area_m2)
    xs = rng.uniform(0.0, side, size=d_obs.size)
    ys = rng.uniform(0.0, side, size=d_obs.size)

    raw_recs: list[dict[str, Any]] = []
    for i, d_val in enumerate(d_obs):
        area = 0.25 * math.pi * (float(d_val) ** 2)
        raw_recs.append(
            {
                "boulder_id": f"synth_{family}_{i:04d}",
                "source_image": f"synthetic_{family}.tif",
                "model_id": "synthetic_analytical_generator",
                "checkpoint_sha256": "synthetic_0000",
                "profile_id": "synthetic_complete" if completeness_fn is None else "synthetic_thinned",
                "gsd_m_per_px": gsd_m_per_px,
                "confidence_raw": 0.99,
                "confidence_calibrated": 0.99,
                "equivalent_diameter_m": round(float(d_val), 6),
                "feret_max_m": round(float(d_val * 1.15), 6),
                "area_m2": round(float(area), 6),
                "perimeter_m": round(float(math.pi * d_val), 6),
                "projected_centroid_m": [round(float(xs[i]), 3), round(float(ys[i]), 3)],
                "lunar_lon_lat_deg": [0.0, 0.0],
                "dem_slope_deg": 2.0,
                "coverage_valid": True,
                "uncertainty_flags": ["SYNTHETIC_ANALYTICAL_VALIDATION"],
                "uncertainty": {
                    "below_5px_provisional_floor": bool(d_val < 5.0 * gsd_m_per_px),
                    "half_pixel_diameter_uncertainty_m": 0.5 * gsd_m_per_px,
                    "registration_uncertainty_m": 0.0,
                },
                "provenance": {
                    "g1_status": "SYNTHETIC_GROUND_TRUTH",
                    "scientifically_optimized": True,
                },
            }
        )

    cat = load_population_catalogue(
        raw_recs,
        survey_area_m2=survey_area_m2,
        source_id=f"synthetic_{family}",
    )
    return cat, d_true


def evaluate_synthetic_population_suite(seed: int = 2026) -> dict[str, Any]:
    """Run controlled analytical parameter-recovery checks (distinct from Apollo 17 science)."""
    results: list[dict[str, Any]] = []

    # 1. Canonical Power Law recovery (b = 2.4)
    cat_pl, _ = generate_synthetic_boulder_catalogue(
        family="power_law", true_params={"b": 2.4}, d_min_m=2.0, n_true=600, survey_area_m2=50_000.0, seed=seed
    )
    d_pl, _, _ = cat_pl.extract_diameters("equivalent_diameter_m")
    fit_pl = fit_distribution_mle(d_pl, family="power_law", d_min_m=2.0, survey_area_m2=cat_pl.survey_area_m2, seed=seed)
    results.append({
        "case": "synthetic_power_law_b2p4",
        "true_params": {"b": 2.4},
        "fitted_params": fit_pl.model.params if fit_pl.model else {},
        "abs_error_b": round(abs(fit_pl.model.params["b"] - 2.4), 4) if fit_pl.model else None,
        "ks_pvalue": round(fit_pl.ks_pvalue, 4) if fit_pl.ks_pvalue is not None else None,
        "n_fit": fit_pl.fitting_sample_size,
    })

    # 2. Exponential recovery (lambda = 0.75 m^-1)
    cat_ex, _ = generate_synthetic_boulder_catalogue(
        family="exponential", true_params={"lambda_per_m": 0.75}, d_min_m=2.0, n_true=600, survey_area_m2=50_000.0, seed=seed + 1
    )
    d_ex, _, _ = cat_ex.extract_diameters("equivalent_diameter_m")
    fit_ex = fit_distribution_mle(d_ex, family="exponential", d_min_m=2.0, survey_area_m2=cat_ex.survey_area_m2, seed=seed)
    results.append({
        "case": "synthetic_exponential_lam0p75",
        "true_params": {"lambda_per_m": 0.75},
        "fitted_params": fit_ex.model.params if fit_ex.model else {},
        "abs_error_lambda": round(abs(fit_ex.model.params["lambda_per_m"] - 0.75), 4) if fit_ex.model else None,
        "ks_pvalue": round(fit_ex.ks_pvalue, 4) if fit_ex.ks_pvalue is not None else None,
        "n_fit": fit_ex.fitting_sample_size,
    })

    # 3. Truncated Power Law recovery (b = 1.9, [1.5, 16.0] m)
    cat_tp, _ = generate_synthetic_boulder_catalogue(
        family="truncated_power_law", true_params={"b": 1.9}, d_min_m=1.5, d_max_m=16.0, n_true=600, survey_area_m2=50_000.0, seed=seed + 2
    )
    d_tp, _, _ = cat_tp.extract_diameters("equivalent_diameter_m")
    fit_tp = fit_distribution_mle(d_tp, family="truncated_power_law", d_min_m=1.5, d_max_m=16.0, survey_area_m2=cat_tp.survey_area_m2, seed=seed)
    results.append({
        "case": "synthetic_truncated_power_law_b1p9",
        "true_params": {"b": 1.9, "d_max_m": 16.0},
        "fitted_params": fit_tp.model.params if fit_tp.model else {},
        "abs_error_b": round(abs(fit_tp.model.params["b"] - 1.9), 4) if fit_tp.model else None,
        "ks_pvalue": round(fit_tp.ks_pvalue, 4) if fit_tp.ks_pvalue is not None else None,
        "n_fit": fit_tp.fitting_sample_size,
    })

    # 4. Known completeness thinning + completeness-corrected MLE recovery (b = 2.2)
    def _known_c(d: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-2.2 * (d - 2.0)))

    cat_th, d_th_true = generate_synthetic_boulder_catalogue(
        family="power_law",
        true_params={"b": 2.2},
        d_min_m=1.0,
        n_true=1000,
        survey_area_m2=50_000.0,
        seed=seed + 3,
        completeness_fn=_known_c,
    )
    d_th_obs, _, _ = cat_th.extract_diameters("equivalent_diameter_m")
    fit_naive = fit_distribution_mle(d_th_obs, family="power_law", d_min_m=1.0, survey_area_m2=50_000.0, ks_bootstrap_draws=0)
    fit_corr = fit_distribution_mle(d_th_obs, family="power_law", d_min_m=1.0, survey_area_m2=50_000.0, completeness_fn=_known_c)
    results.append({
        "case": "synthetic_completeness_thinned_power_law_b2p2",
        "true_params": {"b": 2.2},
        "true_n": int(d_th_true.size),
        "observed_n": int(d_th_obs.size),
        "naive_biased_b": round(fit_naive.model.params["b"], 4) if fit_naive.model else None,
        "corrected_b": round(fit_corr.model.params["b"], 4) if fit_corr.model else None,
        "abs_error_corrected_b": round(abs(fit_corr.model.params["b"] - 2.2), 4) if fit_corr.model else None,
        "true_density_per_m2": round(float(d_th_true.size / 50_000.0), 6),
        "corrected_density_per_m2": round(fit_corr.model.n_ref_per_m2, 6) if fit_corr.model else None,
    })

    return {
        "scope": "mathematical_and_parameter_recovery_verification_only",
        "note": "Synthetic recovery tests mathematical MLE & completeness-weighting implementations; NOT Apollo 17 empirical validation.",
        "cases": results,
    }
