"""Mission compatibility gate & scientific abstention policy (Tasks 04 & 13)."""
from __future__ import annotations

from science.mission.contracts import LandingGateAssessment, LandingScreeningMode
from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import RoverProfile, SpacecraftProfile


def assess_landing_mission_gate(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    *,
    screening_mode: LandingScreeningMode = "strict_scientific",
) -> LandingGateAssessment:
    """Evaluate scientific supportability strictly BEFORE returning any landing site candidates."""
    gsd = evidence.grid.native_imagery_gsd_m
    nominal_px = (profile.min_hazardous_obstacle_m / gsd) if (gsd is not None and gsd > 0) else None

    blocking: list[str] = []
    limitations: list[str] = []
    actions: list[str] = []

    if nominal_px is not None and nominal_px < 3.0:
        blocking.append(
            f"MISSION_REQUIREMENTS_UNSUPPORTED: min_hazardous_obstacle_m={profile.min_hazardous_obstacle_m:.2f} m spans "
            f"only {nominal_px:.2f} px at GSD={gsd:.2f} m/px (< 3.0 px physical resolution boundary)."
        )
        actions.append("Supply higher-resolution imagery (GSD <= 0.30 m/px for sub-metre obstacles) or raise min_hazardous_obstacle_m.")
    elif nominal_px is not None and nominal_px < 5.0:
        limitations.append(
            f"PROVISIONAL_SUB_5PX_BAND: min_hazardous_obstacle_m={profile.min_hazardous_obstacle_m:.2f} m spans "
            f"{nominal_px:.2f} px at GSD={gsd:.2f} m/px (< 5.0 px provisional screening band in TECHNICAL_LOCK Section 3; "
            "neither 3 px nor 5 px constitutes empirically validated detectability)."
        )

    if not evidence.g1_validated:
        msg = (
            f"DETECTABILITY_INSUFFICIENT: Active model '{evidence.model_id}' has G1=NOT_PASSED fallback status; "
            "empirical recall is unvalidated across unseen lunar conditions."
        )
        limitations.append(msg)
        if profile.require_g1_validated_detector:
            blocking.append(msg)
            actions.append("Complete Stage 02 GPU training/adjudication for G1 passage, or select exploratory mapped-only screening.")

    if profile.require_vertical_clearance_evidence and not evidence.height_available:
        msg = (
            "HEIGHT_EVIDENCE_UNAVAILABLE: Individual boulder vertical heights are unavailable (solar acquisition geometry missing); "
            "2D V1 footprint checks cannot verify underbody vertical clearance."
        )
        limitations.append(msg)
        blocking.append(msg)
        actions.append("Provide calibrated solar incidence/azimuth metadata or relax vertical clearance requirement for 2D screening.")
    elif not evidence.height_available:
        limitations.append("Individual boulder heights unavailable (solar geometry missing); V1 verifies 2D horizontal exclusion only.")

    if profile.require_terrain_evidence and not evidence.terrain_available:
        msg = (
            "REQUIRED_TERRAIN_UNAVAILABLE: Matched DEM/slope terrain layers are missing (e.g., Tier B image-local dataset)."
        )
        limitations.append(msg)
        blocking.append(msg)
        actions.append("Supply a georeferenced lunar DEM matching the imagery CRS, or disable require_terrain_evidence for obstacle-only screening.")
    elif evidence.terrain_available and evidence.grid.native_dem_gsd_m is not None:
        limitations.append(
            f"Terrain slope/roughness sampled from native {evidence.grid.native_dem_gsd_m:.1f} m/px DEM; "
            "sub-2 m leg-level micro-topography is unresolved."
        )

    if evidence.observed_coverage_fraction < profile.min_observation_coverage_fraction:
        blocking.append(
            f"OUTSIDE_OBSERVED_REGION: Scene coverage {evidence.observed_coverage_fraction*100:.1f}% < required "
            f"{profile.min_observation_coverage_fraction*100:.1f}%."
        )

    exploratory_permitted = not (
        (nominal_px is not None and nominal_px < 2.0)
        or (profile.require_vertical_clearance_evidence and not evidence.height_available)
    )

    sub_5px = bool(nominal_px is not None and nominal_px < 5.0)
    if any("MISSION_REQUIREMENTS_UNSUPPORTED" in b for b in blocking):
        return LandingGateAssessment(
            outcome_status="UNSUPPORTED",
            full_suitability_supported=False,
            exploratory_screening_permitted=False,
            blocking_reasons=tuple(blocking),
            scientific_limitations=tuple(limitations),
            recommended_actions=tuple(actions),
            nominal_obstacle_px=round(nominal_px, 3) if nominal_px is not None else None,
            applicable_empirical_recall=evidence.applicable_empirical_recall,
            g1_validated=evidence.g1_validated,
            height_evidence_available=evidence.height_available,
            terrain_evidence_available=evidence.terrain_available,
            provisional_five_px_band_warning=sub_5px,
        )

    if blocking:
        status = "LIMITED_SCREENING_ONLY" if (screening_mode == "exploratory_mapped_only" and exploratory_permitted) else "INSUFFICIENT_EVIDENCE"
        return LandingGateAssessment(
            outcome_status=status,
            full_suitability_supported=False,
            exploratory_screening_permitted=exploratory_permitted,
            blocking_reasons=tuple(blocking),
            scientific_limitations=tuple(limitations),
            recommended_actions=tuple(actions),
            nominal_obstacle_px=round(nominal_px, 3) if nominal_px is not None else None,
            applicable_empirical_recall=evidence.applicable_empirical_recall,
            g1_validated=evidence.g1_validated,
            height_evidence_available=evidence.height_available,
            terrain_evidence_available=evidence.terrain_available,
            provisional_five_px_band_warning=sub_5px,
        )

    return LandingGateAssessment(
        outcome_status="SUPPORTED",
        full_suitability_supported=True,
        exploratory_screening_permitted=True,
        blocking_reasons=(),
        scientific_limitations=tuple(limitations),
        recommended_actions=(),
        nominal_obstacle_px=round(nominal_px, 3) if nominal_px is not None else None,
        applicable_empirical_recall=evidence.applicable_empirical_recall,
        g1_validated=evidence.g1_validated,
        height_evidence_available=evidence.height_available,
        terrain_evidence_available=evidence.terrain_available,
        provisional_five_px_band_warning=sub_5px,
    )


def assess_rover_mission_gate(
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    *,
    allow_exploratory_mapped_only: bool = False,
) -> tuple[bool, tuple[str, ...], tuple[str, ...]]:
    """Evaluate whether mapped obstacles, GSD, and terrain justify rover traversability planning."""
    gsd = evidence.grid.native_imagery_gsd_m
    blocking: list[str] = []
    limitations: list[str] = []

    if gsd is not None and (profile.min_hazardous_obstacle_m / gsd) < 3.0:
        blocking.append(
            f"MISSION_REQUIREMENTS_UNSUPPORTED: Rover obstacle floor {profile.min_hazardous_obstacle_m:.2f} m "
            f"is {profile.min_hazardous_obstacle_m / gsd:.2f} px at GSD={gsd:.2f} m/px (< 3.0 px physical resolution boundary)."
        )
    elif gsd is not None and (profile.min_hazardous_obstacle_m / gsd) < 5.0:
        limitations.append(
            f"PROVISIONAL_SUB_5PX_BAND: Rover obstacle floor {profile.min_hazardous_obstacle_m:.2f} m spans "
            f"{profile.min_hazardous_obstacle_m / gsd:.2f} px (< 5.0 px provisional screening band; not empirically validated)."
        )

    if profile.require_terrain_evidence and not evidence.terrain_available:
        msg = (
            "EXPLORATORY_MAPPED_ONLY_NO_DEM: Matched DEM/slope grid unavailable; "
            "conditional routing uses mapped obstacle geometry only (slope/roughness unverified)."
            if allow_exploratory_mapped_only
            else "REQUIRED_TERRAIN_UNAVAILABLE: Matched DEM/slope grid missing for slope-constrained routing."
        )
        limitations.append(msg)
        if not allow_exploratory_mapped_only:
            blocking.append(msg)
    else:
        limitations.append("DEM slope reflects >= 2.0 m/px baseline; wheel-scale (< 1 m) hazards remain unresolved.")

    if not evidence.g1_validated:
        msg = f"DETECTABILITY_INSUFFICIENT: Model '{evidence.model_id}' is provisional fallback (G1=NOT_PASSED)."
        limitations.append(msg)
        if profile.require_g1_validated_detector and not allow_exploratory_mapped_only:
            blocking.append(msg)

    return (len(blocking) == 0), tuple(blocking), tuple(limitations)
