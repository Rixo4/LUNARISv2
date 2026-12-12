"""Stage 06F Advanced Capability Discovery across photometry, height, multi-illum, stereo & population."""
from __future__ import annotations

from typing import Any

from science.reconstruction.contracts import AdvancedCapabilityStatus
from science.reconstruction.stereo.adapter import detect_stereo_stack


def discover_advanced_capabilities(
    *,
    solar_geometry_available: bool = False,
    individual_heights_available: bool = False,
    height_uncertainty_available: bool = False,
    repeated_observations_available: bool = False,
    repeated_observations_count: int = 0,
    multi_illumination_fused: bool = False,
    stereo_observations_available: bool = False,
    population_validation_status: str | None = None,
    dem_available: bool = True,
) -> dict[str, Any]:
    """Build deterministic machine-readable Stage 06F capability matrix without faking operational status."""
    stereo_stack = detect_stereo_stack()
    entries: dict[str, AdvancedCapabilityStatus] = {}

    entries["shadow_photometry"] = AdvancedCapabilityStatus(
        capability_id="shadow_photometry",
        display_name="Solar Shadow Photometry",
        implementation_status="IMPLEMENTED_STAGE03E",
        validation_status="AVAILABLE_WITH_LIMITATIONS" if solar_geometry_available else "MISSING_REQUIRED_DATA",
        required_inputs=(
            "Single-acquisition calibrated LROC NAC image",
            "Verified solar incidence & azimuth metadata",
            "Registered DEM for local terrain slope correction",
        ),
        available_inputs=("DEM terrain & Stages 03D/03E visibility geometry",) if dem_available else ("Image intensity & local contrast proxy",),
        missing_inputs=() if solar_geometry_available else ("Acquisition-specific solar incidence/azimuth backplanes (blended NAC mosaic detected)",),
        supported_operations=(
            ("shadow_candidate_extraction", "conditional_height_inversion")
            if solar_geometry_available
            else ("shadow_proxy_mask_only",)
        ),
        scientific_limitations=(
            "Apollo 17 orthomosaic blends 6 NAC strips with distinct lighting; SOLAR_GEOMETRY_UNAVAILABLE prevents height inversion.",
        )
        if not solar_geometry_available
        else ("Photometric heights remain conditional shadow-length inversions, not physical contact measurements.",),
        reason=(
            "Single-acquisition illumination geometry available."
            if solar_geometry_available
            else "SOLAR_GEOMETRY_UNAVAILABLE: single-acquisition solar geometry absent; dark patches flagged as visibility proxy only."
        ),
        is_operational_for_apollo17=solar_geometry_available,
    )

    entries["height_aware_clearance"] = AdvancedCapabilityStatus(
        capability_id="height_aware_clearance",
        display_name="Height-Aware Underbody Clearance",
        implementation_status="IMPLEMENTED_STAGE06F",
        validation_status=(
            "AVAILABLE_WITH_LIMITATIONS"
            if (individual_heights_available and height_uncertainty_available and dem_available)
            else "MISSING_REQUIRED_DATA"
        ),
        required_inputs=(
            "Validated individual boulder heights (height_m != null)",
            "Height uncertainty bounds (height_lower_m, height_upper_m)",
            "Verified solar or stereo vertical reference",
            "Spacecraft underbody vertical clearance margin",
        ),
        available_inputs=("Conservative 2D horizontal exclusion geometry", "Synthetic fixture validation suite"),
        missing_inputs=() if individual_heights_available else ("Validated individual boulder height estimates (`height_m = null`)",),
        supported_operations=(
            ("optional_underbody_vertical_screening", "strict_foot_horizontal_preservation")
            if individual_heights_available
            else ("HEIGHT_EVIDENCE_UNAVAILABLE abstention", "conservative_2d_exclusion_only")
        ),
        scientific_limitations=(
            "Authoritative Stage 06 baseline enforces strict 2D horizontal exclusion regardless of height; never claims 3D safe touchdown without verified leg/terrain dynamics.",
        ),
        reason=(
            "Optional vertical underbody clearance assessment active alongside strict 2D exclusion."
            if individual_heights_available
            else "HEIGHT_EVIDENCE_UNAVAILABLE: individual boulder heights are null; conservative 2D horizontal exclusion retained."
        ),
        is_operational_for_apollo17=individual_heights_available,
    )

    entries["repeated_observation_registration"] = AdvancedCapabilityStatus(
        capability_id="repeated_observation_registration",
        display_name="Repeated Observation Registration",
        implementation_status="IMPLEMENTED_STAGE06F",
        validation_status=(
            "AVAILABLE_WITH_LIMITATIONS"
            if repeated_observations_available and repeated_observations_count >= 2
            else "MISSING_REQUIRED_DATA"
        ),
        required_inputs=(
            "Two or more non-mosaic single-orbit source observations",
            "Lunar CRS & transform metadata",
            "Control points or verified registration residuals",
        ),
        available_inputs=("Versioned RepeatedObservationRecord contract", "Cross-layer geospatial residual checker", "Synthetic offset fixtures"),
        missing_inputs=() if repeated_observations_available and repeated_observations_count >= 2 else ("Multiple non-mosaic LROC CDR/RDR source acquisitions for this AOI",),
        supported_operations=(
            ("crs_compatibility_check", "tie_point_residual_audit", "overlap_validation")
            if repeated_observations_available
            else ("contract_validation", "synthetic_fixture_testing")
        ),
        scientific_limitations=(
            "Blended NAC mosaics cannot substitute for repeated independent observations; registration refuses silent resolution upsampling.",
        ),
        reason=(
            f"Registered {repeated_observations_count} compatible source observations."
            if repeated_observations_available and repeated_observations_count >= 2
            else "Single blended orthomosaic only on Apollo 17; repeated independent source acquisitions not ingested."
        ),
        is_operational_for_apollo17=repeated_observations_available and repeated_observations_count >= 2,
    )

    entries["multi_illumination_fusion"] = AdvancedCapabilityStatus(
        capability_id="multi_illumination_fusion",
        display_name="Visibility-Aware Multi-Illumination Fusion",
        implementation_status="IMPLEMENTED_STAGE06F",
        validation_status="AVAILABLE_WITH_LIMITATIONS" if multi_illumination_fused else "MISSING_REQUIRED_DATA",
        required_inputs=(
            "Registered repeated observations (>= 2)",
            "Per-observation native AI detections with model/checkpoint provenance",
            "Per-observation shadow/visibility masks",
        ),
        available_inputs=("Visibility-aware detection association & conflict flagger", "Synthetic repeated-observation fixtures"),
        missing_inputs=() if multi_illumination_fused else ("Independent multi-illumination source strips & per-strip native detections",),
        supported_operations=("matched_unique_ambiguous_conflict_state_audit",),
        scientific_limitations=(
            "Never averages detector confidences into a probability and never treats obscured-region non-detections as boulder disappearance.",
        ),
        reason=(
            "Conditional multi-illumination association executed with explicit conflict provenance."
            if multi_illumination_fused
            else "Requires >= 2 independently processed observations; synthetic validation active while real Apollo 17 strips remain pending."
        ),
        is_operational_for_apollo17=multi_illumination_fused,
    )

    stereo_ready = bool(stereo_stack.get("ready") and stereo_observations_available)
    entries["stereo_reconstruction"] = AdvancedCapabilityStatus(
        capability_id="stereo_reconstruction",
        display_name="Calibrated Stereo DEM Reconstruction (ASP / ISIS)",
        implementation_status="IMPLEMENTED_CAPABILITY_AND_CONTRACTS",
        validation_status="UNSUPPORTED_PREREQUISITES" if not stereo_stack.get("ready") else ("MISSING_REQUIRED_DATA" if not stereo_observations_available else "AVAILABLE_WITH_LIMITATIONS"),
        required_inputs=(
            "NASA Ames Stereo Pipeline (stereo)",
            "USGS ISIS & calibrated EDR/CDR + SPICE kernels",
            "Isolated Linux processing worker",
            "Distinct-orbit compatible stereo pair (convergence 5-45 deg)",
        ),
        available_inputs=("StereoPairInput contract", "StereoDEMContract verifier", "Runtime dependency probe"),
        missing_inputs=(
            *([] if stereo_stack.get("asp_available") else ["NASA Ames Stereo Pipeline (`stereo` CLI)"]),
            *([] if stereo_stack.get("isis_available") else ["USGS ISIS (`ISISROOT`)"]),
            *([] if stereo_stack.get("spice_available") else ["SPICE kernels / `spiceypy`"]),
            *([] if stereo_observations_available else ["Calibrated multi-orbit raw stereo observation pair"]),
        ),
        supported_operations=("dependency_probe", "stereo_pair_eligibility_check", "output_dem_contract_validation"),
        scientific_limitations=(
            "Same-observation NAC Left/Right strips are NOT treated as stereo pairs; existing Apollo 17 DTM is an upstream LROC product, not a LUNARIS ASP reconstruction.",
        ),
        reason="ASP / ISIS / SPICE stereo processing stack unavailable on Windows local host; reported honestly without fabrication.",
        is_operational_for_apollo17=stereo_ready,
    )

    pop_validated = population_validation_status == "INDEPENDENTLY_VALIDATED"
    entries["residual_population_estimation"] = AdvancedCapabilityStatus(
        capability_id="residual_population_estimation",
        display_name="Residual Unresolved Population Exposure",
        implementation_status="IMPLEMENTED_STAGE03F_06F",
        validation_status="AVAILABLE" if pop_validated else "INSUFFICIENT_EVIDENCE",
        required_inputs=(
            "Empirically established size-dependent detection completeness",
            "Co-located high-resolution (<0.3 m/px) independent validation",
            "Geologically justified fragmentation model",
        ),
        available_inputs=("Observed equivalent/Feret SFDs", "Descriptive experimental Poisson encounter scenarios"),
        missing_inputs=() if pop_validated else ("Empirically validated detection completeness", "Co-located independent external boulder truth"),
        supported_operations=(
            ("official_unresolved_exposure_integration",)
            if pop_validated
            else ("official_null_abstention", "isolated_experimental_encounter_reference")
        ),
        scientific_limitations=(
            "Official unresolved estimates remain null on Apollo 17; never injects synthetic boulder coordinates or modifies authoritative hazard masks.",
        ),
        reason=(
            "Independently validated completeness & population fit integrated."
            if pop_validated
            else "INSUFFICIENT_EVIDENCE: completeness unestablished & external validation missing; official unresolved estimate preserved null."
        ),
        is_operational_for_apollo17=pop_validated,
    )

    return {
        "stage": "06F-06G",
        "stereo_stack_probe": stereo_stack,
        "operational_count": sum(1 for v in entries.values() if v.is_operational_for_apollo17),
        "total_count": len(entries),
        "entries": {k: v.to_dict() for k, v in entries.items()},
    }
