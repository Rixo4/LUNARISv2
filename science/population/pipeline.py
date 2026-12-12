"""End-to-end Stage 03F LUNARIS HORIZON population modeling orchestrator (Tasks 01-15)."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

from science.population.catalogue import DiameterDefinition, PopulationCatalogue
from science.population.completeness import CompletenessAssessment, assess_detection_completeness
from science.population.distributions import DistributionFamily
from science.population.encounter import (
    ConditionalEncounterEstimate,
    FootprintGeometrySpec,
    compute_conditional_poisson_encounter,
)
from science.population.extrapolation import UnresolvedExtrapolationResult, estimate_conditional_unresolved_population
from science.population.fitting import FitResult, sweep_lower_cutoff_sensitivity
from science.population.literature import list_literature_references
from science.population.model_selection import ModelComparisonResult, compare_candidate_models
from science.population.schema import PopulationModelRecord, PopulationValidationStatus
from science.population.size_frequency import ObservedSizeFrequencyResult, compute_observed_size_frequency
from science.population.spatial_strata import SpatialHeterogeneityResult, analyze_spatial_heterogeneity
from science.population.uncertainty import PopulationUncertaintyResult, propagate_population_uncertainty
from science.population.validation import ExternalValidationReport, audit_external_validation_availability
from science.uncertainty.detectability import DetectabilityRegistry


@dataclass(frozen=True)
class Stage03FPopulationResult:
    """Complete Stage 03F scientific output bundle + immutable provenance schema record."""

    catalogue: PopulationCatalogue
    observed_sfd_eq: ObservedSizeFrequencyResult
    observed_sfd_feret: ObservedSizeFrequencyResult
    completeness: CompletenessAssessment
    spatial: SpatialHeterogeneityResult
    cutoff_sensitivity: tuple[dict[str, Any], ...]
    model_comparison: ModelComparisonResult
    fit_results: dict[DistributionFamily, FitResult]
    selected_family: DistributionFamily | None
    extrapolation: UnresolvedExtrapolationResult | None
    uncertainty: PopulationUncertaintyResult | None
    encounter_estimates: tuple[ConditionalEncounterEstimate, ...]
    external_validation: ExternalValidationReport
    schema_record: PopulationModelRecord
    runtime_ms: float

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "schema_record": self.schema_record.to_dict(),
            "observed_sfd_equivalent_diameter": self.observed_sfd_eq.to_summary_dict(),
            "observed_sfd_feret_max": self.observed_sfd_feret.to_summary_dict(),
            "completeness": self.completeness.to_dict(),
            "spatial_heterogeneity": self.spatial.to_summary_dict(),
            "cutoff_sensitivity": list(self.cutoff_sensitivity),
            "model_comparison": self.model_comparison.to_dict(),
            "fit_results": {k: v.to_summary_dict() for k, v in self.fit_results.items()},
            "extrapolation": self.extrapolation.to_dict() if self.extrapolation else None,
            "uncertainty": self.uncertainty.to_dict() if self.uncertainty else None,
            "encounter_estimates": [e.to_dict() for e in self.encounter_estimates],
            "external_validation": self.external_validation.to_dict(),
            "literature_references": list_literature_references(),
            "runtime_ms": self.runtime_ms,
        }


class Stage03FPopulationPipeline:
    """Orchestrates honest lunar boulder population inference strictly distinguishing observation vs extrapolation."""

    def __init__(
        self,
        *,
        detectability_registry: DetectabilityRegistry | None = None,
        repo_root: str | Path | None = None,
    ) -> None:
        self._repo_root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
        self._detectability = detectability_registry or DetectabilityRegistry.from_workspace(repo_root=self._repo_root)

    def run(
        self,
        catalogue: PopulationCatalogue,
        *,
        diameter_definition: DiameterDefinition = "equivalent_diameter_m",
        d_min_fit_m: float | None = None,
        d_max_fit_m: float | None = None,
        unresolved_interval_m: tuple[float, float] = (0.3, 3.0),
        visibility_summary: dict[str, Any] | None = None,
        min_sample_size_fit: int = 20,
        bin_ratio: float = 10.0 ** 0.1,
        n_bootstrap: int = 80,
        seed: int = 42,
        footprints: Sequence[FootprintGeometrySpec] = (),
        has_overlapping_external_validation: bool = False,
        unioned_occupied_rock_area_m2: float | None = None,
    ) -> Stage03FPopulationResult:
        """Execute Stage 03F population modeling without fabricating unestablished completeness or ground truth."""
        t0 = time.perf_counter()

        # 1. Observed SFDs for BOTH equivalent circular diameter & Feret max separately
        sfd_eq = compute_observed_size_frequency(
            catalogue,
            diameter_definition="equivalent_diameter_m",
            bin_ratio=bin_ratio,
            unioned_occupied_rock_area_m2=unioned_occupied_rock_area_m2,
        )
        sfd_fer = compute_observed_size_frequency(
            catalogue,
            diameter_definition="feret_max_m",
            bin_ratio=bin_ratio,
            unioned_occupied_rock_area_m2=unioned_occupied_rock_area_m2,
        )
        active_sfd = sfd_eq if diameter_definition == "equivalent_diameter_m" else sfd_fer

        # 2. Completeness audit (Stage 02 + Stage 03D)
        comp = assess_detection_completeness(
            catalogue,
            diameter_definition=diameter_definition,
            detectability_registry=self._detectability,
            visibility_summary=visibility_summary,
            repo_root=self._repo_root,
        )

        # 3. Spatial heterogeneity & clustering checks
        spat = analyze_spatial_heterogeneity(
            catalogue,
            diameter_definition=diameter_definition,
        )

        # 4. External validation audit
        ext_val = audit_external_validation_availability(
            target_region_id=catalogue.source_id,
            repo_root=self._repo_root,
            has_co_located_highres_nac=has_overlapping_external_validation,
        )

        diams, _, _ = catalogue.extract_diameters(diameter_definition)

        # Handle empty or micro-sample catalogue honestly
        if diams.size == 0:
            rt = round((time.perf_counter() - t0) * 1000.0, 3)
            rec = PopulationModelRecord(
                source_id=catalogue.source_id,
                model_checkpoint_sha256=catalogue.checkpoint_sha256 or None,
                inference_profile=catalogue.profile_id or None,
                survey_area_m2=catalogue.survey_area_m2,
                diameter_definition=diameter_definition,
                observed_population_count=0,
                fitting_population_count=0,
                fitting_diameter_min_m=None,
                fitting_diameter_max_m=None,
                distribution_type=None,
                distribution_parameters={},
                unresolved_diameter_interval_m=None,
                estimated_unresolved_density_per_m2=None,
                estimated_unresolved_abundance=None,
                uncertainty_interval=None,
                uncertainty_type=None,
                completeness_model_status=comp.completeness_status,
                validation_status="NOT_AVAILABLE",
                assumptions=("Empty observed boulder catalogue.",),
                quality_flags=("EMPTY_CATALOGUE",),
                provenance={"g1_status": catalogue.g1_status, "gsd_m_per_px": catalogue.gsd_m_per_px},
            )
            empty_cmp = ModelComparisonResult(
                d_min_m=d_min_fit_m or (comp.provisional_5px_floor_m or 1.0),
                d_max_m=d_max_fit_m,
                common_sample_size=0,
                candidates=(),
                best_in_sample_aic_family=None,
                best_ks_family=None,
                best_heldout_spatial_family=None,
                most_stable_conditional_family=None,
                validated_for_unresolved_family=None,
                warnings=("Zero mapped detections.",),
                interpretation="Zero detections available; statistical fitting skipped.",
            )
            return Stage03FPopulationResult(
                catalogue=catalogue,
                observed_sfd_eq=sfd_eq,
                observed_sfd_feret=sfd_fer,
                completeness=comp,
                spatial=spat,
                cutoff_sensitivity=(),
                model_comparison=empty_cmp,
                fit_results={},
                selected_family=None,
                extrapolation=None,
                uncertainty=None,
                encounter_estimates=(),
                external_validation=ext_val,
                schema_record=rec,
                runtime_ms=rt,
            )

        # Select defensible lower cutoff
        cut_val = float(
            d_min_fit_m
            if d_min_fit_m is not None
            else (comp.recommended_descriptive_cutoff_m or float(np.quantile(diams, 0.25)))
        )

        # Cutoff sensitivity sweep across candidate thresholds
        sweep_cuts = sorted({c.d_min_m for c in comp.cutoff_candidates} | {round(cut_val, 4)})
        if not sweep_cuts:
            sweep_cuts = [round(cut_val, 4)]
        cutoff_rows = sweep_lower_cutoff_sensitivity(
            diams,
            cutoffs_m=sweep_cuts,
            survey_area_m2=catalogue.survey_area_m2,
            family="power_law",
            min_sample_size=min_sample_size_fit,
            d_max_m=d_max_fit_m,
        )

        # 5. Model comparison across candidate distributions
        cmp_res, fit_map = compare_candidate_models(
            diams,
            d_min_m=cut_val,
            survey_area_m2=catalogue.survey_area_m2,
            d_max_m=d_max_fit_m,
            spatial_block_ids=np.asarray(spat.block_ids_per_record, dtype=int) if spat.block_ids_per_record else None,
            min_sample_size=min_sample_size_fit,
            seed=seed,
        )

        sel_fam = cmp_res.most_stable_conditional_family or cmp_res.best_in_sample_aic_family
        sel_fit = fit_map.get(sel_fam) if sel_fam is not None else None

        if sel_fit is None or not sel_fit.accepted_fit or sel_fit.model is None:
            rt = round((time.perf_counter() - t0) * 1000.0, 3)
            rec = PopulationModelRecord(
                source_id=catalogue.source_id,
                model_checkpoint_sha256=catalogue.checkpoint_sha256 or None,
                inference_profile=catalogue.profile_id or None,
                survey_area_m2=catalogue.survey_area_m2,
                diameter_definition=diameter_definition,
                observed_population_count=active_sfd.mapped_count,
                fitting_population_count=cmp_res.common_sample_size,
                fitting_diameter_min_m=round(cut_val, 4),
                fitting_diameter_max_m=d_max_fit_m,
                distribution_type=None,
                distribution_parameters={},
                unresolved_diameter_interval_m=None,
                estimated_unresolved_density_per_m2=None,
                estimated_unresolved_abundance=None,
                uncertainty_interval=None,
                uncertainty_type=None,
                completeness_model_status=comp.completeness_status,
                validation_status="INSUFFICIENT_DATA",
                assumptions=tuple(comp.limitations),
                quality_flags=("INSUFFICIENT_FITTING_SAMPLES",),
                provenance={"g1_status": catalogue.g1_status, "spatial_support": spat.spatial_support_level},
            )
            return Stage03FPopulationResult(
                catalogue=catalogue,
                observed_sfd_eq=sfd_eq,
                observed_sfd_feret=sfd_fer,
                completeness=comp,
                spatial=spat,
                cutoff_sensitivity=tuple(cutoff_rows),
                model_comparison=cmp_res,
                fit_results=fit_map,
                selected_family=None,
                extrapolation=None,
                uncertainty=None,
                encounter_estimates=(),
                external_validation=ext_val,
                schema_record=rec,
                runtime_ms=rt,
            )

        # 6. Conditional extrapolation & abundance on finite interval
        d_lo_u, d_hi_u = float(unresolved_interval_m[0]), float(unresolved_interval_m[1])
        extrap_res = estimate_conditional_unresolved_population(
            sel_fit.model,
            catalogue=catalogue,
            completeness=comp,
            diameter_definition=diameter_definition,
            d_low_m=d_lo_u,
            d_high_m=d_hi_u,
        )

        # 7. Spatial block bootstrap + multi-source uncertainty
        unc_res = propagate_population_uncertainty(
            catalogue,
            diameter_definition=diameter_definition,
            family=sel_fit.family,
            d_min_m=cut_val,
            d_max_m=sel_fit.d_max_m,
            block_ids_per_record=spat.block_ids_per_record,
            n_bootstrap=n_bootstrap,
            seed=seed,
            min_sample_size=min_sample_size_fit,
            extrap_d_low_m=d_lo_u,
            extrap_d_high_m=d_hi_u,
        )

        # 8. Optional conditional encounter demos (ONLY if extrapolation was physically consistent)
        enc_list: list[ConditionalEncounterEstimate] = []
        if (
            footprints
            and extrap_res.output_semantics != "UNSUPPORTED_UNPHYSICAL"
            and extrap_res.modelled_total_density_per_m2 is not None
        ):
            for fp in footprints:
                enc_list.append(
                    compute_conditional_poisson_encounter(
                        unresolved_density_per_m2=extrap_res.modelled_total_density_per_m2,
                        footprint=fp,
                        clustering_detected=spat.clustering_detected,
                        completeness_established=comp.empirical_completeness_established,
                    )
                )

        # 9. Honest validation_status classification
        q_flags: list[str] = [spat.spatial_support_level]
        if spat.clustering_detected:
            q_flags.append("SPATIAL_CLUSTERING_DETECTED")
        if not comp.empirical_completeness_established:
            q_flags.append("COMPLETENESS_NOT_ESTABLISHED")
        if not ext_val.has_validated_external_reference:
            q_flags.append("NO_CO_LOCATED_EXTERNAL_VALIDATION")
        if not catalogue.scientifically_optimized:
            q_flags.append("STAGE02_G1_PENDING_FALLBACK_ACTIVE")

        if ext_val.has_validated_external_reference and comp.empirical_completeness_established and catalogue.scientifically_optimized:
            val_status: PopulationValidationStatus = "INDEPENDENTLY_VALIDATED"
        elif comp.empirical_completeness_established or extrap_res.output_semantics != "UNSUPPORTED_UNPHYSICAL":
            # Experimental conditional: fits exist, completeness unestablished / no external ref
            val_status = "EXPERIMENTAL_CONDITIONAL" if comp.completeness_status != "COMPLETENESS_UNESTABLISHED" else "DESCRIPTIVE_ONLY"
        else:
            val_status = "DESCRIPTIVE_ONLY"

        # If empirical completeness is unestablished AND output is unverified extrapolation, keep estimated_unresolved_* conservative & flagged:
        # Expose conditional value when consistent, OR null if DESCRIPTIVE_ONLY strictly?
        # Wait: let's look closely at Task 14 & 15 & 16:
        # When validation_status == "EXPERIMENTAL_CONDITIONAL", we populate conditional estimate + explicit completeness_model_status warning;
        # When validation_status == "DESCRIPTIVE_ONLY" (completeness completely unestablished for profile/G1 fallback), keep observed stats valid while leaving
        # schema top-level unresolved density null OR explicitly flagging uncalibrated? Wait: let's check both!
        # Look at Task 16: "If a defensible unresolved population estimate cannot be established from EXP-C, demonstrate the mathematical implementation
        # separately using clearly labelled synthetic populations. Do not manufacture Apollo 17 estimates to complete the demonstration."
        # YES! Keeping schema_record's `estimated_unresolved_density_per_m2: null` and `estimated_unresolved_abundance: null` when
        # `validation_status == "DESCRIPTIVE_ONLY"` (and storing the conditional exploratory scenario curves separately inside `extrapolation`)
        # is 100% faithful to Task 15 ("Use null for unsupported values") and Task 16!!
        is_supported_conditional = val_status in ("EXPERIMENTAL_CONDITIONAL", "INDEPENDENTLY_VALIDATED") and extrap_res.output_semantics != "UNSUPPORTED_UNPHYSICAL"
        unc_interval_payload: dict[str, Any] | None = None
        if is_supported_conditional:
            unc_interval_payload = {
                "density_p05_p95_per_m2": list(unc_res.extrap_density_03_3m_per_m2_interval),
                "abundance_p05_p95_fraction": list(unc_res.extrap_abundance_03_3m_fraction_interval),
                "note": unc_res.caveat,
            }

        schema_rec = PopulationModelRecord(
            source_id=catalogue.source_id,
            model_checkpoint_sha256=catalogue.checkpoint_sha256 or None,
            inference_profile=catalogue.profile_id or None,
            survey_area_m2=round(catalogue.survey_area_m2, 3),
            diameter_definition=diameter_definition,
            observed_population_count=active_sfd.mapped_count,
            fitting_population_count=sel_fit.fitting_sample_size,
            fitting_diameter_min_m=round(sel_fit.d_min_m, 4),
            fitting_diameter_max_m=round(sel_fit.d_max_m, 4) if sel_fit.d_max_m is not None else None,
            distribution_type=sel_fit.family,
            distribution_parameters={
                "params": {k: round(float(v), 6) for k, v in sel_fit.model.params.items()},
                "n_ref_per_m2": round(sel_fit.model.n_ref_per_m2, 8),
                "ks_statistic": round(sel_fit.ks_statistic, 5) if sel_fit.ks_statistic is not None else None,
                "ks_pvalue": round(sel_fit.ks_pvalue, 4) if sel_fit.ks_pvalue is not None else None,
                "aic": round(sel_fit.aic, 4) if sel_fit.aic is not None else None,
            },
            unresolved_diameter_interval_m=[d_lo_u, d_hi_u],
            estimated_unresolved_density_per_m2=extrap_res.modelled_total_density_per_m2 if is_supported_conditional else None,
            estimated_unresolved_abundance=(extrap_res.abundance.modelled_summed_projected_area_fraction if (is_supported_conditional and extrap_res.abundance) else None),
            uncertainty_interval=unc_interval_payload,
            uncertainty_type=unc_res.interval_type if is_supported_conditional else "descriptive_sensitivity_only",
            completeness_model_status=comp.completeness_status,
            validation_status=val_status,
            assumptions=tuple(sel_fit.assumptions) + tuple(comp.limitations),
            quality_flags=tuple(q_flags),
            provenance={
                "g1_status": catalogue.g1_status,
                "gsd_m_per_px": catalogue.gsd_m_per_px,
                "eval_fingerprint_sha256": comp.eval_fingerprint_sha256,
                "spatial_support_level": spat.spatial_support_level,
                "external_validation_available": ext_val.has_validated_external_reference,
                "best_in_sample_aic_family": cmp_res.best_in_sample_aic_family,
                "fabricated_individual_coordinates": False,
            },
        )

        rt = round((time.perf_counter() - t0) * 1000.0, 3)
        return Stage03FPopulationResult(
            catalogue=catalogue,
            observed_sfd_eq=sfd_eq,
            observed_sfd_feret=sfd_fer,
            completeness=comp,
            spatial=spat,
            cutoff_sensitivity=tuple(cutoff_rows),
            model_comparison=cmp_res,
            fit_results=fit_map,
            selected_family=sel_fit.family,
            extrapolation=extrap_res,
            uncertainty=unc_res,
            encounter_estimates=tuple(enc_list),
            external_validation=ext_val,
            schema_record=schema_rec,
            runtime_ms=rt,
        )
