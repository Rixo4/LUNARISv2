"""Scientific Hazard Assessment Report Generator (11-section traceable report)."""
from __future__ import annotations

import hashlib
import json
from typing import Any


def _fmt_num(val: Any, digits: int = 2, suffix: str = "") -> str:
    if val is None or not isinstance(val, (int, float)):
        return "null (unavailable)"
    out = f"{float(val):.{digits}f}"
    return f"{out} {suffix}".strip() if suffix else out


def _fmt_coord(rec: dict[str, Any], coord_mode: str) -> str:
    ll = rec.get("lunar_lon_lat_deg")
    px = rec.get("pixel_centroid")
    if coord_mode == "lunar_georeferenced" and isinstance(ll, (list, tuple)) and len(ll) >= 2:
        ll_str = f"{float(ll[0]):.5f} deg E, {float(ll[1]):.5f} deg N"
        if isinstance(px, (list, tuple)) and len(px) >= 2:
            return f"{ll_str} (px {float(px[0]):.1f}, {float(px[1]):.1f})"
        return ll_str
    if isinstance(px, (list, tuple)) and len(px) >= 2:
        return f"px ({float(px[0]):.1f}, {float(px[1]):.1f}) [image-local]"
    return "Coordinates unavailable"


def _unknown_code_explanation(code: str) -> str:
    mapping = {
        "MODEL_VALIDATION_PENDING": "Detector optimization gate G1 is NOT_PASSED, so low-hazard certainty cannot be asserted.",
        "DETECTION_RECALL_INSUFFICIENT": "Measured detector recall lies below the 0.85 screening target or lacks stratified coverage across size bands.",
        "UNSUPPORTED_OBJECT_SIZE": "Imagery pixel resolution does not satisfy the provisional 5 px detectability floor for the configured obstacle size.",
        "HEIGHT_ESTIMATE_UNAVAILABLE": "Individual boulder vertical heights (`height_m`) are null because solar geometry or calibrated stereo data is absent.",
        "SHADOW_SUSPECTED": "Dark reflectance patches were flagged as possible shadows without solar geometry verification.",
        "LOW_LOCAL_CONTRAST": "Local radiometric contrast is too low to confirm obstacle absence reliably.",
        "MEASUREMENT_THRESHOLD_OVERLAP": "Near-threshold measurements overlap classification boundaries within estimated spatial or sizing uncertainty.",
        "OUTSIDE_COVERAGE": "Terrain falls outside valid observation coverage or mosaic bounds.",
        "NO_DEM_ELEVATION": "No aligned Digital Elevation Model is attached, leaving terrain slope and relief undetermined.",
    }
    return mapping.get(code, f"Recorded uncertainty code `{code}` limits deterministic hazard classification.")


def build_scientific_hazard_report(
    *,
    analysis_detail: dict[str, Any],
    dataset_meta: dict[str, Any],
    hazard_summary: dict[str, Any],
    evidence_dashboard: dict[str, Any],
    terrain_meta: dict[str, Any] | None,
    layers_payload: dict[str, Any] | None,
    boulder_records: list[dict[str, Any]],
    model_detail: dict[str, Any] | None,
    capabilities_payload: dict[str, Any] | None,
    landing_latest: dict[str, Any] | None,
    rover_latest: dict[str, Any] | None,
) -> dict[str, Any]:
    """Assemble a traceable, 11-section scientific hazard assessment report."""
    aid = str(analysis_detail.get("analysis_id") or "")
    dataset_id = str(analysis_detail.get("dataset_id") or dataset_meta.get("dataset_id") or "")
    dataset_name = str(dataset_meta.get("name") or dataset_id)
    revision_id = str(hazard_summary.get("revision_id") or analysis_detail.get("active_revision_id") or "rev_0000")
    hver = int(hazard_summary.get("hazard_version") or analysis_detail.get("hazard_version") or 1)
    coord_mode = str(dataset_meta.get("coordinate_system_mode") or "image_local")
    crs_id = dataset_meta.get("crs_id") or (terrain_meta or {}).get("crs_id") or "image_local"
    gsd = dataset_meta.get("gsd_m_per_px")

    src_ev = dict(evidence_dashboard.get("source_evidence") or {})
    ai_ev = dict(evidence_dashboard.get("ai_evidence") or {})
    phys_ev = dict(evidence_dashboard.get("physical_evidence") or {})
    haz_ev = dict(evidence_dashboard.get("hazard_evidence") or {})
    adv_ev = dict(evidence_dashboard.get("advanced_scientific_evidence") or {})
    mis_ev = dict(evidence_dashboard.get("mission_evidence") or {})
    gates = dict(evidence_dashboard.get("gate_statuses") or {})

    g1_passed = bool(gates.get("g1_detector_optimization_passed", False))
    g2_passed = bool(gates.get("g2_stage03_scientific_acceptance_passed", False))
    area_stats = dict(hazard_summary.get("area_stats") or {})
    tcfg = dict(hazard_summary.get("threshold_config") or {})
    density_sum = dict(hazard_summary.get("density_summary") or {})
    clearance_sum = dict(hazard_summary.get("clearance_summary") or {})
    unknown_counts = dict(haz_ev.get("unknown_reason_counts") or {})
    layers = list((layers_payload or {}).get("layers") or [])
    caps_entries = dict(((capabilities_payload or {}).get("capabilities") or {}).get("entries") or {})

    high_stat = dict(area_stats.get("HIGH_MAPPED_HAZARD") or {})
    caut_stat = dict(area_stats.get("CAUTION") or {})
    low_stat = dict(area_stats.get("LOW_MAPPED_HAZARD") or {})
    unk_stat = dict(area_stats.get("UNKNOWN") or {})

    observed_area_m2 = src_ev.get("observed_area_m2")
    safeguard_low_ok = bool(hazard_summary.get("safeguard_low_hazard_supported", False))
    valid_height_count = int(adv_ev.get("valid_conditional_height_count") or 0)
    photometry_status = str(adv_ev.get("photometry_status") or "SOLAR_GEOMETRY_UNAVAILABLE")

    diams_feret = [
        float(r["feret_max_m"])
        for r in boulder_records
        if isinstance(r.get("feret_max_m"), (int, float))
    ]
    diams_equiv = [
        float(r["equivalent_diameter_m"])
        for r in boulder_records
        if isinstance(r.get("equivalent_diameter_m"), (int, float))
    ]
    confs_raw = [
        float(r["confidence_raw"])
        for r in boulder_records
        if isinstance(r.get("confidence_raw"), (int, float))
    ]
    top_boulders = sorted(
        boulder_records,
        key=lambda r: float(r.get("feret_max_m") or r.get("equivalent_diameter_m") or 0.0),
        reverse=True,
    )[:5]

    high_pct = float(high_stat.get("pct_of_observed") or 0.0)
    caut_pct = float(caut_stat.get("pct_of_observed") or 0.0)
    low_pct = float(low_stat.get("pct_of_observed") or 0.0)
    unk_pct = float(unk_stat.get("pct_of_observed") or 0.0)

    slope_thresh_high = float(tcfg.get("slope_high_above_deg") or 10.0)
    dem_available = bool((terrain_meta or {}).get("available", False))
    dem_max_slope = (terrain_meta or {}).get("max_slope_deg")
    dem_res = (terrain_meta or {}).get("native_dem_resolution_m")
    elev_bounds = (terrain_meta or {}).get("elevation_bounds_m")

    # Identify key findings concisely
    key_findings_list: list[str] = []
    if boulder_records:
        largest = top_boulders[0]
        key_findings_list.append(
            f"{len(boulder_records)} candidate boulder polygons were delineated by AI model predictions "
            f"(model `{analysis_detail.get('model_id')}`, profile `{analysis_detail.get('inference_profile')}`), "
            f"with the largest mapped candidate `{largest.get('boulder_id')}` measuring "
            f"{_fmt_num(largest.get('feret_max_m'), 2, 'm')} max Feret diameter at {_fmt_coord(largest, coord_mode)}."
        )
    else:
        key_findings_list.append(
            "No boulder candidates were mapped in the available evidence (`0` polygons). This absence of mapped detections "
            "does not certify obstacle-free terrain while detector recall validation (`G1`) remains incomplete."
        )

    if high_pct > 0 or caut_pct > 0:
        key_findings_list.append(
            f"Under active threshold profile `{tcfg.get('version', 'v3.1-default')}` (`mode={tcfg.get('mode', 'terrain_inclusive')}`), "
            f"{high_pct:.1f}% ({_fmt_num(high_stat.get('area_m2'), 0, 'm^2')}) of observed area is mapped as HIGH_MAPPED_HAZARD and "
            f"{caut_pct:.1f}% ({_fmt_num(caut_stat.get('area_m2'), 0, 'm^2')}) as CAUTION on `hazard_classification`."
        )
    if unk_pct > 0:
        key_findings_list.append(
            f"{unk_pct:.1f}% ({_fmt_num(unk_stat.get('area_m2'), 0, 'm^2')}) of observed area remains classified as UNKNOWN; "
            f"`LOW_MAPPED_HAZARD` is {'supported' if safeguard_low_ok else 'withheld (0.0%)'} because "
            + ("validation and resolution prerequisites passed." if safeguard_low_ok else "detector gate G1 is NOT_PASSED and/or target obstacle scale falls below the 5 px detectability floor.")
        )
    if dem_available and dem_max_slope is not None:
        key_findings_list.append(
            f"Aligned DEM terrain (`dem_elevation`, `terrain_slope` at {_fmt_num(dem_res, 1, 'm/px')}) spans elevations "
            f"{_fmt_num(elev_bounds[0] if isinstance(elev_bounds, list) and len(elev_bounds) >= 2 else None, 1, 'm')} to "
            f"{_fmt_num(elev_bounds[1] if isinstance(elev_bounds, list) and len(elev_bounds) >= 2 else None, 1, 'm')}, "
            f"with peak macro-slope reaching {float(dem_max_slope):.1f} deg against the configured high-slope threshold ({slope_thresh_high:.1f} deg)."
        )
    else:
        key_findings_list.append(
            "No aligned Digital Elevation Model is attached to this analysis, so topographic slope gradients and elevation relief remain undetermined."
        )
    if valid_height_count == 0:
        key_findings_list.append(
            "Individual boulder vertical heights (`height_m`) are null across all mapped detections because single-acquisition solar geometry "
            "and meter-scale stereo pairs are unavailable (`photometry_status=" + photometry_status + "`)."
        )

    # Spatial distribution details
    layer_ids_present = [str(l.get("layer_id")) for l in layers if l.get("availability_status") in ("AVAILABLE", "AVAILABLE_WITH_LIMITATIONS")]
    unsupported_layers = [f"{l.get('layer_id')} ({l.get('availability_status')})" for l in layers if l.get("availability_status") in ("MISSING_REQUIRED_DATA", "NOT_AVAILABLE", "INSUFFICIENT_EVIDENCE")]

    exec_summary = (
        f"This assessment evaluates analysis `{aid}` on dataset `{dataset_name}` (`{dataset_id}`, revision `{revision_id}`, hazard version `h{hver}`). "
        f"Across {_fmt_num(observed_area_m2, 0, 'm^2')} of observed surface, {len(boulder_records)} AI-predicted boulder footprints were mapped "
        f"(unioned rock area {_fmt_num(phys_ev.get('unioned_occupied_rock_area_m2') or hazard_summary.get('unioned_mapped_rock_area_m2'), 1, 'm^2')}). "
        f"{'Validation gates G1 and G2 remain NOT_PASSED; therefore, results represent conditional screening of mapped evidence rather than a certified landing-safety determination.' if not (g1_passed and g2_passed) else 'Detector and scientific validation gates are recorded as passed.'} "
        f"Unknown terrain ({unk_pct:.1f}%) explicitly preserves unresolved evidence gaps and must never be interpreted as safe."
    )

    sections = [
        {
            "id": "executive_assessment",
            "number": 1,
            "title": "Executive Assessment",
            "paragraphs": [
                exec_summary,
                f"Active mission compatibility screening (`{mis_ev.get('mission_id', 'apollo17_general_screening')}`) reports overall status `{mis_ev.get('overall_compatibility_status', 'UNSUPPORTED')}`. Combined accuracy or safety percentage is explicitly withheld (`null`) because no validated composite safety score methodology exists.",
            ],
            "bullets": list(mis_ev.get("unsupported_requirements") or []),
            "table": {
                "headers": ["Indicator", "Recorded State", "Traceable Meaning"],
                "rows": [
                    ["Detector Gate (G1)", "PASSED" if g1_passed else "NOT_PASSED", "Empirical detector recall/FROC release gate"],
                    ["Scientific Gate (G2)", "PASSED" if g2_passed else "NOT_PASSED", "Stage 03 end-to-end hazard release gate"],
                    ["LOW_MAPPED_HAZARD Safeguard", "SUPPORTED" if safeguard_low_ok else "WITHHELD", f"{low_pct:.1f}% mapped low; unknown preserved at {unk_pct:.1f}%"],
                    ["Combined Safety Score", "null", "Never fabricated; G1/G2 unpassed and no composite methodology"],
                ],
            },
        },
        {
            "id": "study_region_dataset",
            "number": 2,
            "title": "Study Region and Dataset",
            "paragraphs": [
                f"The study region `{dataset_name}` (`tier={dataset_meta.get('tier', 'unknown')}`) operates in `{coord_mode}` coordinates under CRS `{crs_id}` at nominal orthomosaic pixel scale {_fmt_num(gsd, 2, 'm/px')}. Source raster dimensions are {dataset_meta.get('width_px', 'unknown')} x {dataset_meta.get('height_px', 'unknown')} px (imagery SHA-256 `{str(dataset_meta.get('imagery_sha256') or '')[:16]}...`).",
                f"Aligned terrain elevation (`has_dem={bool(dataset_meta.get('has_dem'))}`) and valid observation coverage (`has_coverage_mask={bool(dataset_meta.get('has_coverage_mask'))}`) define the spatial domain for `observation_coverage`, `hazard_classification`, and metric sizing.",
            ],
            "bullets": [
                f"Terrain DEM native resolution: {_fmt_num(dem_res, 2, 'm/px')} (resolves macro-terrain gradients only; resolves_individual_boulders={bool((terrain_meta or {}).get('resolves_individual_boulders', False))})."
                if dem_available
                else "Terrain DEM unavailable for this dataset.",
                f"Spatial bounds (projected m): {(terrain_meta or {}).get('bounds_projected_m')}" if (terrain_meta or {}).get("bounds_projected_m") else "Projected terrain bounds unavailable.",
            ],
        },
        {
            "id": "key_findings",
            "number": 3,
            "title": "Key Findings",
            "paragraphs": [
                "Findings below distinguish between observed raster geometry, model-predicted boulder detections, and missing physical measurements."
            ],
            "bullets": key_findings_list,
        },
        {
            "id": "spatial_distribution",
            "number": 4,
            "title": "Spatial Distribution of Hazards",
            "paragraphs": [
                f"Spatial hazard cells on `hazard_classification` (`1.0 m` grid spacing, `10.0 x 10.0 m` moving window) partition observed terrain into {high_pct:.1f}% HIGH_MAPPED_HAZARD, {caut_pct:.1f}% CAUTION, {low_pct:.1f}% LOW_MAPPED_HAZARD, and {unk_pct:.1f}% UNKNOWN.",
                f"Moving-window boulder density spans 0.0 to {_fmt_num(density_sum.get('density_per_100m2_max'), 2, 'boulders/100 m^2')} (mean {_fmt_num(density_sum.get('density_per_100m2_mean'), 3)}, 95th percentile {_fmt_num(density_sum.get('density_per_100m2_p95'), 2)}). Mapped horizontal obstacle clearance (`obstacle_clearance` with {float(tcfg.get('obstacle_buffer_m') or 0.0):.2f} m buffer) yields median {_fmt_num(clearance_sum.get('median_available_clearance_m'), 2, 'm')} across mapped obstacles; `proven_obstacle_free_terrain` remains `false`.",
            ],
            "table": {
                "headers": ["Hazard Class", "Observed Area (%)", "Area (m^2)", "Cells", "Epistemic Interpretation"],
                "rows": [
                    ["HIGH_MAPPED_HAZARD", f"{high_pct:.2f}%", _fmt_num(high_stat.get("area_m2"), 1, "m^2"), str(high_stat.get("cell_count", 0)), "Potential hazard identified from mapped obstacle or steep slope exceedance"],
                    ["CAUTION", f"{caut_pct:.2f}%", _fmt_num(caut_stat.get("area_m2"), 1, "m^2"), str(caut_stat.get("cell_count", 0)), "Elevated density, moderate slope, or near-threshold uncertainty overlap"],
                    ["LOW_MAPPED_HAZARD", f"{low_pct:.2f}%", _fmt_num(low_stat.get("area_m2"), 1, "m^2"), str(low_stat.get("cell_count", 0)), "Permitted only when G1 passes and target obstacle scale satisfies resolution floor"],
                    ["UNKNOWN", f"{unk_pct:.2f}%", _fmt_num(unk_stat.get("area_m2"), 1, "m^2"), str(unk_stat.get("cell_count", 0)), "Unclassified terrain due to unvalidated recall, shadows, or missing resolution"],
                ],
            },
        },
        {
            "id": "boulder_assessment",
            "number": 5,
            "title": "Boulder Assessment",
            "paragraphs": [
                f"All {len(boulder_records)} mapped boulder polygons (`boulder_polygons` layer) are AI-predicted segmentations from checkpoint `{str((model_detail or {}).get('checkpoint_sha256') or '')[:12]}...` — not independent ground truth. Mapped Feret diameters range from {_fmt_num(min(diams_feret) if diams_feret else None, 2, 'm')} to {_fmt_num(max(diams_feret) if diams_feret else None, 2, 'm')} (equivalent circular diameters {_fmt_num(min(diams_equiv) if diams_equiv else None, 2, 'm')} to {_fmt_num(max(diams_equiv) if diams_equiv else None, 2, 'm')}).",
                f"Mean raw detection confidence is {_fmt_num((sum(confs_raw) / len(confs_raw)) * 100.0 if confs_raw else None, 1, '%')}, which reflects model match score rather than physical safety. Valid conditional boulder height count is {valid_height_count} / {len(boulder_records)}; unmeasured heights remain strictly `null`.",
            ],
            "table": {
                "headers": ["Boulder ID", "Coordinates", "Max Feret (m)", "Equiv. Diam. (m)", "Height (m)", "Raw Conf.", "DEM Slope"],
                "rows": [
                    [
                        str(r.get("boulder_id") or "—"),
                        _fmt_coord(r, coord_mode),
                        _fmt_num(r.get("feret_max_m"), 2),
                        _fmt_num(r.get("equivalent_diameter_m"), 2),
                        "null" if r.get("height_m") is None else _fmt_num(r.get("height_m"), 2),
                        f"{float(r['confidence_raw']) * 100:.1f}%" if isinstance(r.get("confidence_raw"), (int, float)) else "N/A",
                        _fmt_num(r.get("dem_slope_deg"), 1, "deg"),
                    ]
                    for r in top_boulders
                ] or [["No candidates mapped", "—", "—", "—", "null", "—", "—"]],
            },
        },
        {
            "id": "terrain_assessment",
            "number": 6,
            "title": "Terrain Assessment",
            "paragraphs": [
                (
                    f"Regional DEM elevation (`dem_elevation`) and slope (`terrain_slope`) are evaluated at native {_fmt_num(dem_res, 1, 'm/px')} spatial resolution relative to the {float((terrain_meta or {}).get('lunar_reference_radius_m') or 1737400.0):,.0f} m lunar reference sphere. Valid terrain coverage across the grid is {float((terrain_meta or {}).get('valid_terrain_fraction') or 0.0) * 100:.1f}%, with peak slope reaching {_fmt_num(dem_max_slope, 2, 'deg')}."
                    if dem_available
                    else "Terrain slope and relief layers are unavailable because no aligned DEM was supplied or verified for this analysis."
                ),
                "Sub-2 m terrain roughness and individual boulder topography cannot be resolved from a 2.0 m/px DEM. Dedicated micro-roughness and local-relief layers remain uncomputed where native sub-metre stereo elevation is absent.",
            ],
            "bullets": list((terrain_meta or {}).get("limitations") or []),
        },
        {
            "id": "supporting_evidence",
            "number": 7,
            "title": "Supporting Evidence",
            "paragraphs": [
                f"Active map layers available for inspection include: {', '.join(layer_ids_present) if layer_ids_present else 'none'}.",
                f"Unavailable or unvalidated layers/capabilities explicitly withheld from deterministic claims: {', '.join(unsupported_layers) if unsupported_layers else 'none'}.",
            ],
            "bullets": [
                f"{v.get('display_name')} (`{k}`): `{v.get('validation_status')}` — {v.get('reason')}"
                for k, v in caps_entries.items()
            ],
        },
        {
            "id": "uncertainty_limitations",
            "number": 8,
            "title": "Uncertainty and Limitations",
            "paragraphs": [
                "Uncertainty is tracked per cell via `unknown_reason_mask` and per candidate via measurement quality flags. Every active limitation below restricts what can be concluded without additional acquisition or validation evidence."
            ],
            "bullets": [
                f"`{code}` ({count:,} cells): {_unknown_code_explanation(code)}"
                for code, count in unknown_counts.items()
            ] + [str(lim) for lim in list((model_detail or {}).get("limitations") or [])[:4]],
        },
        {
            "id": "mission_implications",
            "number": 9,
            "title": "Mission Implications",
            "paragraphs": [
                "Translating mapped observations into mission constraints without inventing a SAFE or UNSAFE label:"
            ],
            "bullets": [
                "Additional terrain characterization and independent detector validation (`G1/G2`) are required before treating any sub-region as verified low hazard.",
                "Individual boulder vertical heights (`height_m = null`) cannot currently be established; 2D horizontal obstacle footprints and conservative buffers must be used instead of underbody vertical clearance.",
                f"Candidate regions near mapped large obstacles (such as `{top_boulders[0].get('boulder_id')}` at {_fmt_num(top_boulders[0].get('feret_max_m'), 2, 'm')}) or steep DEM slopes (up to {_fmt_num(dem_max_slope, 1, 'deg')}) require closer inspection before trajectory commitment."
                if top_boulders
                else "Observed slopes and unvalidated detection recall require targeted site inspection prior to trajectory selection.",
                f"Latest Landing Screening status: `{(landing_latest or {}).get('outcome_status', 'NOT_EXECUTED')}` | Latest Rover Traverse status: `{(rover_latest or {}).get('status', 'NOT_EXECUTED')}`.",
            ],
        },
        {
            "id": "recommended_actions",
            "number": 10,
            "title": "Recommended Actions",
            "paragraphs": [
                "Prioritized engineering and scientific actions to resolve the identified evidence gaps:"
            ],
            "bullets": [
                "Complete independent blind detector benchmark validation to resolve Stage 02 Gate `G1` before relying on automated low-hazard mapping.",
                "Ingest calibrated higher-resolution imagery (<0.3–0.4 m/px) or verified solar incidence/azimuth metadata and multi-view stereo DEM strips (`ASP/ISIS`) if sub-2 m obstacles or individual rock heights are mission-critical.",
                "Inspect `HIGH_MAPPED_HAZARD` clusters and unverified `SHADOW_SUSPECTED` cells in the Interactive Map Explorer and record analyst adjudication decisions to establish human-reviewed revisions.",
                "Run exploratory spacecraft landing screening and A* rover pathfinding strictly as screening diagnostics with explicit G1 provisional disclosure.",
            ],
        },
        {
            "id": "technical_appendix",
            "number": 11,
            "title": "Technical Appendix",
            "paragraphs": [
                f"Provenance trace: analysis `{aid}`, dataset `{dataset_id}`, revision `{revision_id}`, hazard version `h{hver}`, model `{analysis_detail.get('model_id')}`, profile `{analysis_detail.get('inference_profile')}`, checkpoint SHA-256 `{str((model_detail or {}).get('checkpoint_sha256') or 'unknown')}`, AI calibration `{ai_ev.get('calibration_status', 'INSUFFICIENT_EVIDENCE')}`."
            ],
            "table": {
                "headers": ["Parameter / Metric", "Value", "Source / Note"],
                "rows": [
                    ["Threshold Config Version", str(tcfg.get("version", "v3.1-default")), f"mode={tcfg.get('mode', 'terrain_inclusive')}, illustrative={bool(tcfg.get('is_illustrative_default', True))}"],
                    ["Diameter Cutoffs (Caution / High)", f"{tcfg.get('diameter_low_upper_m', '-')} m / {tcfg.get('diameter_high_above_m', '-')} m", f"metric={tcfg.get('diameter_metric', 'feret_max_m')}"],
                    ["Density Cutoffs (Caution / High)", f"{tcfg.get('density_low_upper_per_100m2', '-')} / {tcfg.get('density_high_above_per_100m2', '-')} per 100 m^2", f"window={tcfg.get('window_width_m', 10)}x{tcfg.get('window_height_m', 10)} m"],
                    ["Slope Cutoffs (Caution / High)", f"{tcfg.get('slope_low_upper_deg', '-')} deg / {tcfg.get('slope_high_above_deg', '-')} deg", "2.0 m/px DEM gradient baseline"],
                    ["Obstacle Buffer Radius", _fmt_num(tcfg.get("obstacle_buffer_m"), 2, "m"), "Applied on horizontal boulder footprints"],
                    ["Mean Density / Rock Fraction", f"{_fmt_num(density_sum.get('density_per_100m2_mean'), 4)} /100 m^2", f"Unioned rock fraction {float(hazard_summary.get('unioned_mapped_rock_fraction') or 0.0) * 100:.3f}%"],
                ],
            },
        },
    ]

    md_parts = [
        f"# LUNARIS Scientific Hazard Assessment Report — `{dataset_name}`",
        "",
        f"> **Scientific Traceability Notice:** Analysis `{aid}` · Revision `{revision_id}` · Hazard `h{hver}` · G1 `{'PASSED' if g1_passed else 'NOT_PASSED'}` · G2 `{'PASSED' if g2_passed else 'NOT_PASSED'}` · Flight Certified: `false` · Combined Safety Score: `null`",
        "",
    ]
    for sec in sections:
        md_parts.append(f"## {sec['number']}. {sec['title']}")
        md_parts.append("")
        for p in sec.get("paragraphs", []):
            md_parts.append(p)
            md_parts.append("")
        for b in sec.get("bullets", []):
            md_parts.append(f"- {b}")
        if sec.get("bullets"):
            md_parts.append("")
        tbl = sec.get("table")
        if isinstance(tbl, dict) and tbl.get("headers") and tbl.get("rows"):
            headers = tbl["headers"]
            md_parts.append("| " + " | ".join(headers) + " |")
            md_parts.append("| " + " | ".join(["---"] * len(headers)) + " |")
            for row in tbl["rows"]:
                md_parts.append("| " + " | ".join(str(c) for c in row) + " |")
            md_parts.append("")

    report_json = {
        "report_type": "LUNARIS_SCIENTIFIC_HAZARD_REPORT",
        "schema_version": "1.0",
        "is_flight_certified": False,
        "scientific_gates_passed": bool(g1_passed and g2_passed),
        "combined_safety_score": None,
        "provenance": {
            "analysis_id": aid,
            "dataset_id": dataset_id,
            "dataset_name": dataset_name,
            "revision_id": revision_id,
            "hazard_version": hver,
            "coordinate_system_mode": coord_mode,
            "crs_id": crs_id,
            "gsd_m_per_px": gsd,
            "model_id": analysis_detail.get("model_id"),
            "checkpoint_sha256": (model_detail or {}).get("checkpoint_sha256"),
            "inference_profile": analysis_detail.get("inference_profile"),
            "height_measurements_valid": valid_height_count,
            "total_boulders": len(boulder_records),
        },
        "sections": sections,
    }
    canonical = json.dumps(report_json, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    report_sha256 = hashlib.sha256(canonical).hexdigest()

    return {
        "analysis_id": aid,
        "report_sha256": report_sha256,
        "report_json": report_json,
        "report_markdown": "\n".join(md_parts),
    }
