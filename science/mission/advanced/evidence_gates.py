"""Stage 06G Gate Audit (G3-G6), Dependency Staleness & Unified Deterministic Explanations (Tasks 14-15, 23)."""
from __future__ import annotations

from typing import Any


def evaluate_mission_staleness(
    result_meta: dict[str, Any],
    *,
    current_revision_id: str,
    current_hazard_version: int,
    current_checkpoint_sha256: str | None = None,
) -> dict[str, Any]:
    """Detect whether underlying revision, hazard version, or model checkpoint changed since calculation."""
    reasons: list[str] = []
    if str(result_meta.get("revision_id") or "") != str(current_revision_id):
        reasons.append(
            f"REVISION_CHANGED: Result computed under '{result_meta.get('revision_id')}', active revision is '{current_revision_id}'."
        )
    res_h = result_meta.get("hazard_version")
    if res_h is not None and int(res_h) != int(current_hazard_version):
        reasons.append(
            f"HAZARD_VERSION_CHANGED: Result computed under h{res_h}, active hazard version is h{current_hazard_version}."
        )
    if current_checkpoint_sha256 and result_meta.get("checkpoint_sha256"):
        if str(result_meta["checkpoint_sha256"]) != str(current_checkpoint_sha256):
            reasons.append("CHECKPOINT_CHANGED: Active model checkpoint differs from historical result provenance.")

    return {
        "stale": len(reasons) > 0,
        "reasons": reasons,
        "result_revision_id": result_meta.get("revision_id"),
        "active_revision_id": current_revision_id,
        "result_hazard_version": res_h,
        "active_hazard_version": int(current_hazard_version),
        "recomputation_required_for_currency": len(reasons) > 0,
    }


def build_unified_mission_explanation(
    *,
    result_kind: str,
    mission_payload: dict[str, Any],
    capabilities: dict[str, Any],
    staleness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic explanation synthesizer consolidating constraints, exposures, gates & unavailable Stage 06F items."""
    outcome = str(mission_payload.get("outcome_status") or mission_payload.get("route_status") or "UNKNOWN")
    gate = mission_payload.get("gate_assessment") or {}
    lims = list(mission_payload.get("scientific_limitations") or [])

    entries = capabilities.get("entries") or {}
    avail_adv = [k for k, v in entries.items() if v.get("is_operational_for_apollo17") or v.get("validation_status") in ("AVAILABLE", "AVAILABLE_WITH_LIMITATIONS")]
    unavail_adv = {
        k: v.get("reason")
        for k, v in entries.items()
        if k not in avail_adv
    }

    exposure_summary = None
    cands = mission_payload.get("candidates") or mission_payload.get("exploratory_candidates") or []
    if cands and isinstance(cands[0], dict) and "exposure" in cands[0]:
        exp = cands[0]["exposure"]
        exposure_summary = {
            "p_h": exp.get("p_h"),
            "p_u": exp.get("p_u"),
            "p_h_or_u": exp.get("p_h_or_u"),
            "p_h_and_u": exp.get("p_h_and_u"),
            "p_h_given_u": exp.get("p_h_given_u"),
            "intervals_applicable": exp.get("intervals_applicable"),
            "intervals": exp.get("intervals"),
            "median_clearance_m": (exp.get("clearance_quantiles") or {}).get("median_m"),
        }

    return {
        "result_kind": result_kind,
        "outcome_status": outcome,
        "compatibility": gate,
        "exposure_summary": exposure_summary,
        "stale_status": staleness,
        "available_advanced_capabilities": avail_adv,
        "unavailable_advanced_capabilities": unavail_adv,
        "scientific_limitations": lims,
        "universal_score_omitted": True,
        "llm_generated": False,
        "is_flight_certified": False,
    }


def audit_g3_to_g6_gates(
    *,
    g1_passed: bool = False,
    g2_passed: bool = False,
    independent_held_out_terrain_evaluated: bool = False,
    stereo_available: bool = False,
    multi_illum_real_validated: bool = False,
) -> dict[str, Any]:
    """Produce honest Stage 06 G3-G6 engineering vs formal release gate audit."""
    return {
        "upstream_blockers": {
            "G1_detector": "PASSED" if g1_passed else "NOT_PASSED (EXP-C provisional fallback active)",
            "G2_stage03_science": "PASSED" if g2_passed else "NOT_PASSED (solar geometry null heights & held-out limits)",
        },
        "gates": {
            "G3_end_to_end": {
                "formal_status": "NOT_PASSED" if not (g1_passed and g2_passed) else "PASSED",
                "engineering_verification": "VERIFIED_OFFLINE (uploads, workers, 2D/3D globe, edits, invalidation, geotiff/georef guards)",
                "blocker": None if (g1_passed and g2_passed) else "Blocked by upstream G1/G2 & cloud live verification in Stage 07.",
            },
            "G4_landing": {
                "formal_status": "NOT_PASSED" if not g1_passed else "PASSED",
                "engineering_verification": "VERIFIED_OFFLINE (analytic half-plane Phi(-1.0) & zero-error fixtures, exact SE(2), seeded MC & Sobol, Wilson/scramble, mission-only recalc, strict abstention)",
                "blocker": "G1 pending; Apollo 17 height_m=null causes strict abstention as designed.",
            },
            "G5_comparative_science": {
                "formal_status": "NOT_PASSED" if not independent_held_out_terrain_evaluated else "PASSED",
                "engineering_verification": "VERIFIED_ON_APOLLO17_DEMO (shared-domain & shared-draw Baseline A abstention, Baseline B 2756 false acceptances vs LUNARIS Exact 0)",
                "blocker": "Independent held-out reviewed terrain evaluation pending (cannot pass G5 using Apollo 17 demo terrain alone).",
            },
            "G6_advanced": {
                "formal_status": "NOT_PASSED" if not (stereo_available and multi_illum_real_validated) else "PASSED",
                "engineering_verification": "PARTIAL_VERIFIED_OFFLINE (DEM slope/roughness alignment, conservative A* segment check & blocked UNKNOWN verified; synthetic height & multi-illum fixtures verified; ASP/ISIS/SPICE unavailable locally)",
                "blocker": "Real multi-illumination LROC strips & NASA ASP/ISIS/SPICE stereo worker unavailable locally.",
            },
        },
    }
