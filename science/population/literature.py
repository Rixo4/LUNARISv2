"""Verified scientific literature registry & transfer-assumption guards (Task 02)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class LiteratureReference:
    """Structured provenance record for a verified lunar rock-population study."""

    ref_id: str
    citation: str
    doi: str
    publication_year: int
    model_families_used: tuple[str, ...]
    physical_processes: str
    mathematical_assumptions: tuple[str, ...]
    applicable_geological_conditions: str
    observation_resolution: str
    supported_size_range_m: str
    limitations: tuple[str, ...]
    external_validation_methods: tuple[str, ...]
    safe_transfer_notes: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


VERIFIED_LUNAR_POPULATION_LITERATURE: dict[str, LiteratureReference] = {
    "watkins_2019": LiteratureReference(
        ref_id="watkins_2019",
        citation=(
            "Watkins, R. N., Jolliff, B. L., Mistick, K., Fogerty, C., "
            "Lawrence, S. J., Singer, K. N., & Ghent, R. R. (2019). "
            "Boulder Distributions Around Young, Small Lunar Impact Craters and Implications "
            "for Regolith Production Rates and Landing Site Safety. JGR: Planets, 124(11), 2754-2771."
        ),
        doi="10.1029/2019JE005963",
        publication_year=2019,
        model_families_used=("power_law", "truncated_or_steepened_power_law"),
        physical_processes=(
            "Impact excavation/fragmentation producing power-law boulder size-frequency distributions (BSFDs) "
            "that degrade via micrometeorite gardening over ~40-80 Ma boulder half-life timescales."
        ),
        mathematical_assumptions=(
            "Piecewise/interval power-law scaling N(>=D) = K * D^(-b) above image completeness cutoff.",
            "Boulder diameter definitions measured manually from orbital NAC orthophotos/frames.",
            "Spatial radial dependence with distance from crater rim (BRFD).",
        ),
        applicable_geological_conditions=(
            "Young (<200 Ma), small (<1 km diameter) lunar impact crater ejecta blankets "
            "(Surveyor, Cone, North Ray, South Ray, Camelot, Zi Wei)."
        ),
        observation_resolution="LROC NAC ~0.5-2.0 m/px manual boulder mapping (~2-3 px visual interpretability).",
        supported_size_range_m="Meter-scale (~1.5-2.0 m minimum complete mapping up to tens of metres).",
        limitations=(
            "Parameters measured on young crater ejecta rims do NOT transfer directly to intercrater mare/regolith.",
            "Slope/exponent depends strongly on target rock vs regolith thickness and crater age.",
            "Below optical resolution cutoff (~3-5 px for automated models), manual and automated completeness diverge.",
        ),
        external_validation_methods=(
            "Manual human crater-rim boulder counts across multiple illumination geometries.",
            "Comparison against historical landing-site boulder surveys (Surveyor, Apollo 14/16).",
        ),
        safe_transfer_notes=(
            "NEVER import Watkins et al. (2019) ejecta power-law slopes to uncratered inter-rim regions without "
            "documenting geological transfer assumptions and resolution mismatch."
        ),
    ),
    "bandfield_2011": LiteratureReference(
        ref_id="bandfield_2011",
        citation=(
            "Bandfield, J. L., Ghent, R. R., Vasavada, A. R., Paige, D. A., "
            "Lawrence, S. J., & Robinson, M. S. (2011). "
            "Lunar surface rock abundance and regolith fines temperatures derived from "
            "LRO Diviner Radiometer data. JGR: Planets, 116(E12)."
        ),
        doi="10.1029/2011JE003866",
        publication_year=2011,
        model_families_used=("thermal_two_component_areal_fraction", "exponential_literature_reference"),
        physical_processes=(
            "Differential nighttime radiative cooling between high-thermal-inertia competent rocks "
            "(typically >~0.5-1 m thermal skin scale) and fine low-inertia regolith."
        ),
        mathematical_assumptions=(
            "Sub-pixel two-component anisothermal blackbody radiative mixing within ~200-500 m Diviner footprints.",
            "Rocks modeled with assumed vesicular basalt thermal inertia and planar exposed areal fraction RA.",
        ),
        applicable_geological_conditions=(
            "Global lunar mare and highlands between +/-80 deg latitude across nighttime thermal orbits."
        ),
        observation_resolution="LRO Diviner spatial binning ~128-256 px/deg (~120-240 m/px at equator).",
        supported_size_range_m="Thermal model responds broadly to exposed decimeter-to-meter+ rocks (>~0.3-1.0 m scale).",
        limitations=(
            "Outputs sub-pixel areal rock fraction (RA), NOT individual boulder counts, sizes, or locations.",
            "Cannot be treated as individual rock ground truth for detector recall/precision validation.",
            "Compacted regolith/high-inertia fines or steep unresolved slopes bias apparent RA.",
        ),
        external_validation_methods=(
            "Cross-comparison with LROC NAC crater-rim rock counts (e.g. Surveyor, Apollo) aggregated over footprints.",
        ),
        safe_transfer_notes=(
            "ONLY valid as coarse footprint-averaged areal rock-abundance consistency bound; "
            "strictly forbidden as individual object ground truth."
        ),
    ),
    "wang_wu_2018": LiteratureReference(
        ref_id="wang_wu_2018",
        citation=(
            "Wang, J., Wu, B., et al. (2018) / Di et al. (2018) — "
            "Analysis of Rock Abundance on Lunar Surface From Orbital and Descent Images "
            "Using Automatic Rock Detection. JGR: Planets, 2018."
        ),
        doi="10.1029/2017JE005496",
        publication_year=2018,
        model_families_used=("exponential", "fractional_area_exponential"),
        physical_processes=(
            "Mature lunar regolith rock populations shaped by multi-scale comminution and optical shadow-gradient "
            "manifestation across descent (~0.02-0.17 m/px) and LROC NAC (~0.3-1.5 m/px) scales."
        ),
        mathematical_assumptions=(
            "Exponential cumulative fractional-area parameterization F(>=D) = k * exp(-q * D) inspired by "
            "Golombek & Rapp / Surveyor-scale exponential rock abundance conventions (note fractional area != number density!).",
            "Automatic detection based on illumination-direction gradient differences.",
        ),
        applicable_geological_conditions=(
            "Landing sites and maria surveyed jointly by descent & orbital imagery (Chang'e-3, Luna 17/23, Procellarum)."
        ),
        observation_resolution="Chang'e-3 descent (0.02-0.17 m/px), LROC NAC frames (0.3-1.1 m/px) & mosaics (1.5 m/px).",
        supported_size_range_m="Decimeter-scale (descent imagery) to meter-scale (LROC NAC).",
        limitations=(
            "Cumulative fractional area F(>=D) and cumulative number density N(>=D) have different units and shapes; "
            "parameters are NOT directly interchangeable.",
            "Gradient-based detection accuracy varies strongly with solar incidence angle and illumination SNR.",
        ),
        external_validation_methods=(
            "Chang'e-3 rover surface & descent imagery ground-truth checks.",
            "Comparison against LRO Diviner thermal rock abundance products.",
        ),
        safe_transfer_notes=(
            "Always keep cumulative fractional area F(>=D) distinct from cumulative number density N(>=D); "
            "require empirical calibration before claiming sub-meter descent-scale agreement from orbital imagery alone."
        ),
    ),
    "fragmentation_mechanics": LiteratureReference(
        ref_id="fragmentation_mechanics",
        citation=(
            "Shoemaker, E. M. (1969), Melosh, H. J. (1989) Impact Cratering, & Bart, G. D. / Melosh, H. J. (2010) "
            "— Brittle Impact Fragmentation and Lunar Block Survival Physics."
        ),
        doi="10.1016/j.icarus.2010.03.007",
        publication_year=2010,
        model_families_used=("power_law", "truncated_power_law", "weibull"),
        physical_processes=(
            "Single-event hypervelocity shock fragmentation tends toward scale-invariant fractal/power-law fragments "
            "up to a maximum excavation block size D_max; prolonged regolith gardening & fatigue steepens or truncates tails."
        ),
        mathematical_assumptions=(
            "Scale invariance holds only over bounded intermediate diameter intervals [D_min, D_max].",
            "Infinite extrapolation as D -> 0 violates physical mass/area bounds (divergent integral when b >= 2).",
        ),
        applicable_geological_conditions=(
            "Freshly excavated crater ejecta through evolved regolith terrains over Gyr exposure histories."
        ),
        observation_resolution="Multi-scale (in situ Apollo/Surveyor decimeter counts to 0.5-2 m orbital NAC).",
        supported_size_range_m="Physically bounded above regolith grain scale and below finite target bedrock layer thickness.",
        limitations=(
            "A good power-law fit over [3 m, 13 m] does NOT prove the same slope continues to 0.3 m (regime change / break in slope).",
        ),
        external_validation_methods=(
            "Co-located orbital NAC + surface/descent rock counts (Surveyor I/III/V/VI/VII, Apollo 11-17 traverses).",
        ),
        safe_transfer_notes=(
            "Enforce finite integration intervals [D_low, D_high] and check surface-area divergence guards (b >= 2 as D -> 0)."
        ),
    ),
}


def list_literature_references() -> list[dict[str, Any]]:
    """Return structured list of all verified planetary science literature references."""
    return [ref.to_dict() for ref in VERIFIED_LUNAR_POPULATION_LITERATURE.values()]


def check_parameter_transfer_validity(
    *,
    target_region_id: str,
    target_gsd_m_per_px: float | None,
    reference_id: str,
    has_overlapping_footprint: bool = False,
) -> dict[str, Any]:
    """Audit whether a literature model parameter transfer would be physically justified or speculative."""
    ref = VERIFIED_LUNAR_POPULATION_LITERATURE.get(reference_id)
    if ref is None:
        return {
            "reference_id": reference_id,
            "known_reference": False,
            "transfer_allowed_without_local_fit": False,
            "warning": f"Unverified literature reference '{reference_id}' rejected.",
        }
    return {
        "reference_id": reference_id,
        "doi": ref.doi,
        "target_region_id": target_region_id,
        "target_gsd_m_per_px": target_gsd_m_per_px,
        "has_overlapping_footprint": bool(has_overlapping_footprint),
        "transfer_allowed_without_local_fit": False,
        "status": "TRANSFER_REQUIRES_LOCAL_VALIDATION",
        "warning": ref.safe_transfer_notes,
    }
