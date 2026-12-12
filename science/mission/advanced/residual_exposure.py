"""Conditional integration of Stage 03F residual population modeling into Stage 06 (Task 10)."""
from __future__ import annotations

from typing import Any


def build_residual_population_exposure_summary(
    population_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    Preserve strict separation between observed/unknown exposure and experimental population extrapolation.

    Official unresolved estimates MUST remain `None` unless completeness & external validation are established.
    """
    if not population_summary:
        return {
            "status": "NOT_EXECUTED",
            "completeness_established": False,
            "external_validation_status": "UNAVAILABLE",
            "official_unresolved_exposure": None,
            "official_unresolved_density_per_m2": None,
            "experimental_poisson_scenarios": [],
            "modifies_authoritative_hazard_masks": False,
            "generates_synthetic_boulder_coordinates": False,
            "combined_with_monte_carlo_exposure": False,
            "scientific_limitations": [
                "Stage 03F population modeling was not executed for this session.",
            ],
        }

    schema_rec = population_summary.get("schema_record") or {}
    comp = population_summary.get("completeness") or {}
    ext = population_summary.get("external_validation") or {}
    val_status = str(schema_rec.get("validation_status") or "INSUFFICIENT_EVIDENCE")
    is_indep_valid = val_status == "INDEPENDENTLY_VALIDATED" and bool(comp.get("completeness_established", False))

    encounters = population_summary.get("encounter_estimates") or []
    extrap = population_summary.get("extrapolation")

    official_density = None
    if is_indep_valid and isinstance(extrap, dict):
        official_density = extrap.get("estimated_unresolved_number_density_m2")

    return {
        "status": "AVAILABLE_VALIDATED" if is_indep_valid else val_status,
        "completeness_established": bool(comp.get("completeness_established", False)),
        "external_validation_status": str(ext.get("status") or "UNAVAILABLE"),
        "observed_catalogue_count": int(schema_rec.get("observed_boulder_count", 0)),
        "official_unresolved_exposure": official_density if is_indep_valid else None,
        "official_unresolved_density_per_m2": official_density if is_indep_valid else None,
        "experimental_poisson_scenarios": [
            {
                "footprint_id": e.get("footprint_id"),
                "min_hazardous_diameter_m": e.get("min_hazardous_diameter_m"),
                "expected_count": e.get("expected_count"),
                "poisson_ge_1_probability": e.get("poisson_ge_1_probability"),
                "status_label": e.get("status_label", "HYPOTHETICAL_DESCRIPTIVE_POISSON_SCENARIO"),
            }
            for e in encounters
        ],
        "modifies_authoritative_hazard_masks": False,
        "generates_synthetic_boulder_coordinates": False,
        "combined_with_monte_carlo_exposure": False,
        "scientific_limitations": [
            "Observed mapped hazard & unknown terrain exposure are strictly distinct from experimental unresolved population scenarios.",
            "Apollo 17 unresolved population estimates remain null without co-located <0.3 m/px completeness validation.",
            "Statistical Poisson encounter estimates NEVER generate synthetic obstacle coordinates or combine via unverified independence with Monte Carlo hits.",
        ],
    }
