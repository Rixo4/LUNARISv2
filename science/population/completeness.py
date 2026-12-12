"""Detection completeness integration & lower-cutoff analysis (Task 04)."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

from ml.inference.measurement import PROVISIONAL_MIN_DETECTABLE_PX
from science.population.catalogue import DiameterDefinition, PopulationCatalogue
from science.uncertainty.detectability import (
    DetectabilityRegistry,
    PROFILE_TO_BENCHMARK_METHOD,
    map_diameter_m_to_band,
    map_pixel_extent_to_band,
)


@dataclass(frozen=True)
class CompletenessBandEvidence:
    """Completeness & precision context for one size band (never fabricated when absent)."""

    band_key: str
    band_type: str
    gt_count: int
    tp: int
    empirical_recall: float | None
    empirical_precision: float | None
    wilson_recall_ci_95: tuple[float | None, float | None]
    sample_sufficient: bool
    status: str


@dataclass(frozen=True)
class CutoffCandidate:
    """Descriptive empirical diagnostic for one candidate lower diameter cutoff `d_min_m`."""

    d_min_m: float
    pixel_equivalent: float | None
    sample_count: int
    fraction_of_mapped: float
    rationale: str


@dataclass(frozen=True)
class CompletenessAssessment:
    """Integrated Stage 02 + Stage 03D detection completeness & visibility report."""

    source_id: str
    model_id: str
    checkpoint_sha256: str
    profile_id: str
    benchmark_method: str | None
    eval_fingerprint_sha256: str | None
    source_gsd_m_per_px: float | None
    provisional_5px_floor_m: float | None
    g1_passed: bool
    completeness_status: str  # "EMPIRICAL_COMPLETENESS_VERIFIED" | "INCOMPLETE_EMPIRICAL_EVIDENCE" | "COMPLETENESS_UNESTABLISHED"
    empirical_completeness_established: bool
    completeness_curve_supported: bool
    operating_confidence_threshold: float | None
    confidence_min_observed: float | None
    annotation_completeness_notes: tuple[str, ...]
    geographic_group_count: int | None
    visibility_summary: dict[str, Any]
    detection_population_taxonomy: dict[str, Any]
    pixel_band_evidence: dict[str, CompletenessBandEvidence]
    physical_band_evidence: dict[str, CompletenessBandEvidence]
    recommended_descriptive_cutoff_m: float | None
    cutoff_candidates: tuple[CutoffCandidate, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "model_id": self.model_id,
            "checkpoint_sha256": self.checkpoint_sha256,
            "profile_id": self.profile_id,
            "benchmark_method": self.benchmark_method,
            "eval_fingerprint_sha256": self.eval_fingerprint_sha256,
            "source_gsd_m_per_px": self.source_gsd_m_per_px,
            "provisional_5px_floor_m": self.provisional_5px_floor_m,
            "g1_passed": self.g1_passed,
            "completeness_status": self.completeness_status,
            "empirical_completeness_established": self.empirical_completeness_established,
            "completeness_curve_supported": self.completeness_curve_supported,
            "operating_confidence_threshold": self.operating_confidence_threshold,
            "confidence_min_observed": self.confidence_min_observed,
            "annotation_completeness_notes": list(self.annotation_completeness_notes),
            "geographic_group_count": self.geographic_group_count,
            "visibility_summary": dict(self.visibility_summary),
            "detection_population_taxonomy": dict(self.detection_population_taxonomy),
            "pixel_band_evidence": {k: asdict(v) for k, v in self.pixel_band_evidence.items()},
            "physical_band_evidence": {k: asdict(v) for k, v in self.physical_band_evidence.items()},
            "recommended_descriptive_cutoff_m": self.recommended_descriptive_cutoff_m,
            "cutoff_candidates": [asdict(c) for c in self.cutoff_candidates],
            "limitations": list(self.limitations),
        }


def assess_detection_completeness(
    catalogue: PopulationCatalogue,
    *,
    diameter_definition: DiameterDefinition = "equivalent_diameter_m",
    detectability_registry: DetectabilityRegistry | None = None,
    visibility_summary: dict[str, Any] | None = None,
    repo_root: str | Path | None = None,
    custom_completeness_verified: bool = False,
) -> CompletenessAssessment:
    """Integrate Stage 02 validation & Stage 03D detectability/visibility without fabricating curves."""
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    reg = detectability_registry or DetectabilityRegistry.from_workspace(repo_root=root)

    gsd = catalogue.gsd_m_per_px
    floor_m = round(float(PROVISIONAL_MIN_DETECTABLE_PX * gsd), 4) if (gsd is not None and gsd > 0) else None
    diams, accepted, _ = catalogue.extract_diameters(diameter_definition)

    confs = [
        (r.confidence_calibrated if r.confidence_calibrated is not None else r.confidence_raw)
        for r in accepted
    ]
    valid_confs = [float(c) for c in confs if c is not None and math.isfinite(c)]
    conf_min_obs = round(min(valid_confs), 4) if valid_confs else None

    bench_method = PROFILE_TO_BENCHMARK_METHOD.get(catalogue.profile_id)
    entry = None
    if bench_method is not None and hasattr(reg, "_entries"):
        entry = reg._entries.get((catalogue.checkpoint_sha256.lower(), str(bench_method)))

    eval_fp = entry["eval_fingerprint_sha256"] if entry else None
    geo_groups = int(entry["geographic_group_count"]) if entry else None
    op_conf = float(entry["operating_conf"]) if entry else None

    # Load benchmark precision if available for FP rate reporting
    bench_precision = None
    bench_recall_overall = None
    bench_path = root / "docs" / "stage02b" / "exp_c_validation_benchmark.json"
    if bench_method and bench_path.exists():
        try:
            bdata = json.loads(bench_path.read_text(encoding="utf-8"))
            mblock = (bdata.get("methods") or {}).get(bench_method, {}).get("mask", {}).get("best_f1_point", {})
            if mblock:
                bench_precision = mblock.get("precision")
                bench_recall_overall = mblock.get("recall")
        except Exception:
            pass

    px_evidence: dict[str, CompletenessBandEvidence] = {}
    phys_evidence: dict[str, CompletenessBandEvidence] = {}
    if entry:
        for bkey in ("1_to_3px", "gt_3_to_5px", "gt_5_to_10px", "gt_10px"):
            rec = reg._build_band_record(
                (entry.get("pixel_bands") or {}).get(bkey),
                band_key=bkey,
                band_type="pixel_size",
                geo_groups=geo_groups or 0,
                min_required_recall=0.90,
            )
            px_evidence[bkey] = CompletenessBandEvidence(
                band_key=rec.band_key,
                band_type=rec.band_type,
                gt_count=rec.gt_count,
                tp=rec.tp,
                empirical_recall=rec.empirical_recall,
                empirical_precision=bench_precision,
                wilson_recall_ci_95=rec.wilson_ci_95,
                sample_sufficient=rec.sample_sufficient,
                status=rec.status,
            )
        for bkey in ("lt_1m", "1_to_2m", "2_to_4m", "gt_4m"):
            rec = reg._build_band_record(
                (entry.get("physical_bands") or {}).get(bkey),
                band_key=bkey,
                band_type="physical_diameter_m",
                geo_groups=geo_groups or 0,
                min_required_recall=0.90,
            )
            phys_evidence[bkey] = CompletenessBandEvidence(
                band_key=rec.band_key,
                band_type=rec.band_type,
                gt_count=rec.gt_count,
                tp=rec.tp,
                empirical_recall=rec.empirical_recall,
                empirical_precision=bench_precision,
                wilson_recall_ci_95=rec.wilson_ci_95,
                sample_sufficient=rec.sample_sufficient,
                status=rec.status,
            )

    n_mapped = int(diams.size)
    n_below_floor = int(np.count_nonzero(diams < floor_m)) if (floor_m is not None and n_mapped > 0) else 0
    n_ge_floor = n_mapped - n_below_floor

    vis = dict(visibility_summary or {})
    shad_pct = vis.get("candidate_shadow_pct")
    lowc_pct = vis.get("low_contrast_pct")

    taxonomy = {
        "1_directly_mapped_detections": {
            "count": n_mapped,
            "ge_provisional_5px_floor_count": n_ge_floor,
            "lt_provisional_5px_floor_count": n_below_floor,
            "status": "OBSERVED_CANDIDATES",
        },
        "2_potential_false_positive_detections": {
            "count_estimated": None,
            "benchmark_precision_context": bench_precision,
            "note": (
                f"Benchmarked method '{bench_method}' mask precision={bench_precision} on shared_evaluation_v1/val (~{(1.0 - bench_precision) * 100:.1f}% FP context); exact per-boulder FP count on local terrain is unknown without human review."
                if bench_precision is not None
                else f"No Stage 02 validation precision record for profile '{catalogue.profile_id}'; FP rate on local terrain unquantified."
            ),
        },
        "3_missed_potentially_resolvable_objects": {
            "count_estimated": None,
            "benchmark_recall_gt_5px": (
                px_evidence["gt_5_to_10px"].empirical_recall if "gt_5_to_10px" in px_evidence else None
            ),
            "note": (
                "Even above 5 px, empirical recall on Stage 02 benchmarked methods is ~0.59-0.64 (never 1.00); "
                "5 px is ONLY a provisional screening threshold, NOT proof of completeness."
            ),
        },
        "4_objects_below_supported_detection_capability": {
            "provisional_5px_floor_m": floor_m,
            "subpixel_limit_1px_m": round(float(gsd), 4) if gsd is not None else None,
            "note": "Stage 02 validation contains 0 GT boulders in 1-3 px and lt_1m/1_to_2m physical bands; recall below capability floor is empirically unknown.",
        },
        "5_objects_hidden_by_visibility_limitations": {
            "candidate_shadow_pct_area": shad_pct,
            "low_contrast_pct_area": lowc_pct,
            "note": (
                f"Stage 03D visibility proxy identifies {shad_pct}% shadow-suspect & {lowc_pct}% low-contrast area where true boulders may be unresolvable."
                if shad_pct is not None
                else "Scene visibility proxy not supplied; occluded fraction not quantified in this call."
            ),
        },
    }

    annotation_notes = [
        "Stage 01/02 shared_evaluation_v1/val contains 44 tiles across 3 crater groups with 25 disputed evaluation tiles flagged for third-reviewer adjudication.",
        "Zero GT labels exist below ~2.0 m / 1-3 px in shared_evaluation_v1/val; empirical completeness curves cannot be fitted below ~3 px.",
        "Wilson binomial CIs in Stage 03D detectability registry do not adjust for spatial cluster correlation.",
    ]

    # Candidate cutoffs for descriptive sensitivity analysis
    cutoffs: list[CutoffCandidate] = []
    if n_mapped > 0:
        hist_counts, hist_edges = np.histogram(diams, bins="fd")
        modal_bin_idx = int(np.argmax(hist_counts))
        empirical_mode_upper = float(hist_edges[min(modal_bin_idx + 1, len(hist_edges) - 1)])
        cand_vals: list[tuple[float, str]] = []
        if floor_m is not None:
            cand_vals.append((floor_m, f"Provisional {PROVISIONAL_MIN_DETECTABLE_PX:.0f} px floor ({floor_m:.2f} m; NOT completeness proof)"))
        if gsd is not None and gsd > 0:
            cand_vals.append((round(6.0 * gsd, 4), f"6 px sensitivity cutoff ({6.0 * gsd:.2f} m)"))
            cand_vals.append((round(7.0 * gsd, 4), f"7 px conservative tail sensitivity ({7.0 * gsd:.2f} m)"))
        cand_vals.append((round(empirical_mode_upper, 4), f"Empirical histogram turnaround upper edge ({empirical_mode_upper:.2f} m)"))
        if not cand_vals or floor_m is None:
            cand_vals.append((round(float(np.quantile(diams, 0.25)), 4), "Empirical 25th percentile sensitivity cutoff"))

        seen_vals: set[float] = set()
        for cval, rationale in cand_vals:
            if cval in seen_vals or cval <= 0:
                continue
            seen_vals.add(cval)
            sc = int(np.count_nonzero(diams >= cval))
            cutoffs.append(
                CutoffCandidate(
                    d_min_m=round(cval, 4),
                    pixel_equivalent=round(cval / gsd, 3) if (gsd and gsd > 0) else None,
                    sample_count=sc,
                    fraction_of_mapped=round(sc / n_mapped, 4),
                    rationale=rationale,
                )
            )
        cutoffs.sort(key=lambda x: x.d_min_m)

    # Determine overall completeness status strictly and honestly
    limitations: list[str] = []
    if custom_completeness_verified and catalogue.scientifically_optimized:
        comp_status = "EMPIRICAL_COMPLETENESS_VERIFIED"
        emp_est = True
        curve_ok = True
    elif entry is None:
        comp_status = "COMPLETENESS_UNESTABLISHED"
        emp_est = False
        curve_ok = False
        limitations.append(
            f"Profile '{catalogue.profile_id}' has no direct benchmark record in Stage 02 validation registry "
            f"(benchmarked methods: {sorted(set(PROFILE_TO_BENCHMARK_METHOD.values()))})."
        )
    else:
        comp_status = "INCOMPLETE_EMPIRICAL_EVIDENCE"
        emp_est = False
        curve_ok = False
        limitations.append(
            f"Stage 02 overall mask recall={bench_recall_overall} / precision={bench_precision} on val benchmark; incomplete and G1 pending."
        )

    if not catalogue.scientifically_optimized:
        limitations.append(f"Detector G1 status='{catalogue.g1_status}' (scientifically_optimized=False): fallback checkpoint active.")
    limitations.append("Provisional 5 px screening threshold does NOT imply 100% completeness above 5 px.")
    if n_mapped == 0:
        limitations.append("Catalogue has 0 mapped boulders.")

    # Choose descriptive reference cutoff (prefer provisional floor or 6px/turnaround, whichever preserves >= 30 samples cleanly)
    rec_cut: float | None = None
    if cutoffs:
        viable = [c for c in cutoffs if c.sample_count >= 30]
        if viable:
            # Prefer empirical turnaround or 6 px if >= 30 samples above floor, else floor
            if floor_m is not None:
                ge_floor = [c for c in viable if c.d_min_m >= floor_m]
                rec_cut = ge_floor[0].d_min_m if ge_floor else viable[-1].d_min_m
            else:
                rec_cut = viable[0].d_min_m
        else:
            rec_cut = cutoffs[0].d_min_m

    return CompletenessAssessment(
        source_id=catalogue.source_id,
        model_id=catalogue.model_id,
        checkpoint_sha256=catalogue.checkpoint_sha256,
        profile_id=catalogue.profile_id,
        benchmark_method=bench_method,
        eval_fingerprint_sha256=eval_fp,
        source_gsd_m_per_px=gsd,
        provisional_5px_floor_m=floor_m,
        g1_passed=catalogue.scientifically_optimized,
        completeness_status=comp_status,
        empirical_completeness_established=emp_est,
        completeness_curve_supported=curve_ok,
        operating_confidence_threshold=op_conf,
        confidence_min_observed=conf_min_obs,
        annotation_completeness_notes=tuple(annotation_notes),
        geographic_group_count=geo_groups,
        visibility_summary=vis,
        detection_population_taxonomy=taxonomy,
        pixel_band_evidence=px_evidence,
        physical_band_evidence=phys_evidence,
        recommended_descriptive_cutoff_m=rec_cut,
        cutoff_candidates=tuple(cutoffs),
        limitations=tuple(limitations),
    )
