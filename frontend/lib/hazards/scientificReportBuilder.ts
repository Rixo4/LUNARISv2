import type {
  HazardReportBundle,
  HazardReportSection,
} from "@/types/lunaris";
import {
  formatFeatureCoord,
  type HazardIntelligenceInput,
  type HazardIntelligenceSynthesis,
} from "./hazardIntelligenceModel";

export function buildClientScientificHazardReport(
  input: HazardIntelligenceInput,
  synthesis: HazardIntelligenceSynthesis
): HazardReportBundle {
  const analysis = input.analysis;
  const dataset = input.dataset;
  const hazard = input.hazardSummary;
  const terrain = input.terrainMeta;
  const boulders = input.boulders ?? [];
  const model = input.modelDetail;
  const tcfg = (hazard?.threshold_config ?? {}) as Record<string, unknown>;
  const densitySum = (hazard?.density_summary ?? {}) as Record<string, unknown>;

  const topBoulders = [...boulders]
    .sort(
      (a, b) =>
        (b.properties.feret_max_m ?? b.properties.equivalent_diameter_m ?? 0) -
        (a.properties.feret_max_m ?? a.properties.equivalent_diameter_m ?? 0)
    )
    .slice(0, 5);

  const aid = analysis?.analysis_id ?? hazard?.analysis_id ?? "unknown_analysis";
  const dsId = dataset?.dataset_id ?? analysis?.dataset_id ?? "unknown_dataset";
  const revId = hazard?.revision_id ?? analysis?.active_revision_id ?? "rev_0000";
  const hver = hazard?.hazard_version ?? analysis?.hazard_version ?? 1;
  const { stats } = synthesis;

  const availableLayerIds = synthesis.layerGroups
    .flatMap((g) => g.layers)
    .filter((l) => l.available)
    .map((l) => l.layerId);
  const unavailableLayers = synthesis.layerGroups
    .flatMap((g) => g.layers)
    .filter((l) => !l.available)
    .map((l) => `${l.title} (${l.availabilityReason})`);

  const sections: HazardReportSection[] = [
    {
      id: "executive_assessment",
      number: 1,
      title: "Executive Assessment",
      paragraphs: [
        synthesis.overview.examinedSummary,
        synthesis.overview.detectedHazardsSummary,
        synthesis.overview.unclassifiedSummary,
        synthesis.overview.limitationsMeaning,
      ],
      bullets: synthesis.implications.map((imp) => `${imp.title} — ${imp.implication}`),
      table: {
        headers: ["Governance Check", "Recorded Status", "Interpretation"],
        rows: [
          ["Detector Validation Gate (G1)", stats.g1Passed ? "PASSED" : "NOT_PASSED", "Required for automated low-hazard claims"],
          ["Scientific Release Gate (G2)", stats.g2Passed ? "PASSED" : "NOT_PASSED", "Required for end-to-end landing safety claims"],
          ["LOW_MAPPED_HAZARD Safeguard", stats.safeguardLowSupported ? "SUPPORTED" : "WITHHELD", `${stats.lowPct.toFixed(1)}% mapped low; ${stats.unknownPct.toFixed(1)}% UNKNOWN preserved`],
          ["Combined Safety Score", "null", "Never fabricated without validated methodology"],
        ],
      },
    },
    {
      id: "study_region_dataset",
      number: 2,
      title: "Study Region and Dataset",
      paragraphs: [
        `Dataset '${synthesis.datasetName}' (${dsId}) uses ${synthesis.coordMode} coordinates under CRS '${dataset?.crs_id ?? "image_local"}' at ${stats.gsdMPerPx ? `${stats.gsdMPerPx.toFixed(2)} m/px` : "uncalibrated pixel"} imagery resolution (${dataset?.width_px ?? "?"} x ${dataset?.height_px ?? "?"} px).`,
        terrain?.available
          ? `Aligned DEM elevation ('dem_elevation') covers ${stats.demResolutionM?.toFixed(1) ?? "2.0"} m/px posting spacing across ${(Number(terrain.valid_terrain_fraction ?? 1) * 100).toFixed(1)}% valid terrain, with elevations from ${terrain.elevation_bounds_m?.[0]?.toFixed(1) ?? "?"} m to ${terrain.elevation_bounds_m?.[1]?.toFixed(1) ?? "?"} m.`
          : "No aligned Digital Elevation Model is attached to this analysis; topographic slope and elevation relief remain unmeasured.",
      ],
      bullets: synthesis.overview.availableEvidence,
    },
    {
      id: "key_findings",
      number: 3,
      title: "Key Findings",
      paragraphs: [
        "Every structured finding below reflects backend observations, model predictions, or explicit evidence limitations:",
      ],
      bullets: synthesis.scenarios.map((s) => `${s.title}: ${s.finding} (${s.location})`),
    },
    {
      id: "spatial_distribution",
      number: 4,
      title: "Spatial Distribution of Hazards",
      paragraphs: [
        `On layer 'hazard_classification' (h${hver}), ${stats.highPct.toFixed(1)}% of observed terrain falls in HIGH_MAPPED_HAZARD, ${stats.cautionPct.toFixed(1)}% in CAUTION, ${stats.lowPct.toFixed(1)}% in LOW_MAPPED_HAZARD, and ${stats.unknownPct.toFixed(1)}% in UNKNOWN.`,
        `Moving-window density ('boulder_density', 10 x 10 m) reaches ${stats.maxDensityPer100m2 !== null ? `${stats.maxDensityPer100m2.toFixed(2)} boulders/100 m^2` : "0.00 / 100 m^2"} peak concentration.`,
      ],
      table: {
        headers: ["Class", "Observed Share", "Meaning"],
        rows: [
          ["HIGH_MAPPED_HAZARD", `${stats.highPct.toFixed(1)}%`, "Potential hazard identified from mapped obstacle or steep slope"],
          ["CAUTION", `${stats.cautionPct.toFixed(1)}%`, "Elevated cluster density, moderate slope, or near-threshold uncertainty"],
          ["LOW_MAPPED_HAZARD", `${stats.lowPct.toFixed(1)}%`, "Permitted only when G1 passes and 5 px scale condition holds"],
          ["UNKNOWN", `${stats.unknownPct.toFixed(1)}%`, "Unclassified terrain preserving coverage, shadow, or validation gaps"],
        ],
      },
    },
    {
      id: "boulder_assessment",
      number: 5,
      title: "Boulder Assessment",
      paragraphs: [
        `${stats.boulderCount} boulder polygons were mapped on 'boulder_polygons' as AI model predictions from '${analysis?.model_id ?? "EXP-C"}'. Valid vertical height count is ${stats.validHeightCount} / ${stats.boulderCount}; unmeasured heights remain strictly null.`,
      ],
      table: {
        headers: ["Boulder ID", "Coordinates", "Feret Max (m)", "Equiv. Diam (m)", "Height (m)", "Raw Conf."],
        rows:
          topBoulders.length > 0
            ? topBoulders.map((b) => [
                b.properties.boulder_id,
                formatFeatureCoord(b, synthesis.coordMode),
                b.properties.feret_max_m !== null && b.properties.feret_max_m !== undefined ? `${b.properties.feret_max_m.toFixed(2)} m` : "null",
                b.properties.equivalent_diameter_m !== null && b.properties.equivalent_diameter_m !== undefined ? `${b.properties.equivalent_diameter_m.toFixed(2)} m` : "null",
                b.properties.height_m === null || b.properties.height_m === undefined ? "null" : `${b.properties.height_m.toFixed(2)} m`,
                b.properties.confidence_raw !== null && b.properties.confidence_raw !== undefined ? `${(b.properties.confidence_raw * 100).toFixed(1)}%` : "N/A",
              ])
            : [["None mapped", "—", "—", "—", "null", "—"]],
      },
    },
    {
      id: "terrain_assessment",
      number: 6,
      title: "Terrain Assessment",
      paragraphs: [
        terrain?.available
          ? `DEM slope ('terrain_slope', ${stats.demResolutionM?.toFixed(1) ?? "2.0"} m/px) reaches ${stats.maxSlopeDeg?.toFixed(1) ?? "?"} deg peak gradient. Sub-2 m terrain roughness and local relief products remain unavailable because 2.0 m/px DEM resolves broad macro-slopes only.`
          : "DEM elevation and slope products are absent; surface inclination and relief are unverified.",
      ],
      bullets: terrain?.limitations ?? ["Terrain elevation unavailable for this analysis."],
    },
    {
      id: "supporting_evidence",
      number: 7,
      title: "Supporting Evidence",
      paragraphs: [
        `Active map layers supporting inspection: ${availableLayerIds.join(", ") || "none"}.`,
        `Unavailable or restricted products intentionally withheld: ${unavailableLayers.join(", ") || "none"}.`,
      ],
      bullets: [
        ...synthesis.evidence.available.map((e) => `[Available] ${e.title} (${e.statusLabel}): ${e.summary}`),
        ...synthesis.evidence.limited.map((e) => `[Limited] ${e.title} (${e.statusLabel}): ${e.summary}`),
      ],
    },
    {
      id: "uncertainty_limitations",
      number: 8,
      title: "Uncertainty and Limitations",
      paragraphs: [
        "Every gap recorded below constrains deterministic site conclusions and cannot be overridden without additional evidence:"
      ],
      bullets: [
        ...synthesis.evidence.unknownReasons.map((u) => `${u.code} (${u.count.toLocaleString()} cells): ${u.meaning}`),
        ...synthesis.evidence.missing.map((m) => `${m.title} (${m.statusLabel}): ${m.summary}`),
      ],
    },
    {
      id: "mission_implications",
      number: 9,
      title: "Mission Implications",
      paragraphs: [
        "Operational implications without fabricating SAFE/UNSAFE site verdicts:"
      ],
      bullets: synthesis.implications.map(
        (imp) => `${imp.title}: ${imp.implication} [Basis: ${imp.scientificBasis}]`
      ),
    },
    {
      id: "recommended_actions",
      number: 10,
      title: "Recommended Actions",
      paragraphs: ["Next engineering and scientific steps derived from current gaps:"],
      bullets: synthesis.overview.nextActions,
    },
    {
      id: "technical_appendix",
      number: 11,
      title: "Technical Appendix",
      paragraphs: [
        `Analysis '${aid}', dataset '${dsId}', revision '${revId}', hazard 'h${hver}', model '${analysis?.model_id ?? "—"}', checkpoint SHA '${model?.checkpoint_sha256 ?? "—"}'.`
      ],
      table: {
        headers: ["Parameter", "Configured Value"],
        rows: [
          ["Analysis Mode", String(tcfg.mode ?? "terrain_inclusive")],
          ["Diameter Metric", String(tcfg.diameter_metric ?? "feret_max_m")],
          ["Diameter Cutoffs (Caution / High)", `${String(tcfg.diameter_low_upper_m ?? 2.0)} m / ${String(tcfg.diameter_high_above_m ?? 4.0)} m`],
          ["Density Cutoffs (Caution / High)", `${String(tcfg.density_low_upper_per_100m2 ?? 2.0)} / ${String(tcfg.density_high_above_per_100m2 ?? 5.0)} per 100 m^2`],
          ["Slope Cutoffs (Caution / High)", `${String(tcfg.slope_low_upper_deg ?? 5.0)} deg / ${String(tcfg.slope_high_above_deg ?? 10.0)} deg`],
          ["Obstacle Buffer Radius", `${String(tcfg.obstacle_buffer_m ?? 0.0)} m`],
          ["Mean Mapped Density", `${Number(densitySum.density_per_100m2_mean ?? 0).toFixed(4)} / 100 m^2`],
        ],
      },
    },
  ];

  const mdParts = [
    `# LUNARIS Scientific Hazard Assessment Report — ${synthesis.datasetName}`,
    "",
    `> **Traceability:** Analysis \`${aid}\` · Revision \`${revId}\` · Hazard \`h${hver}\` · G1 \`${stats.g1Passed ? "PASSED" : "NOT_PASSED"}\` · G2 \`${stats.g2Passed ? "PASSED" : "NOT_PASSED"}\` · Combined Safety Score: \`null\``,
    "",
  ];
  for (const s of sections) {
    mdParts.push(`## ${s.number}. ${s.title}`, "");
    for (const p of s.paragraphs) mdParts.push(p, "");
    if (s.bullets?.length) {
      for (const b of s.bullets) mdParts.push(`- ${b}`);
      mdParts.push("");
    }
    if (s.table) {
      mdParts.push(`| ${s.table.headers.join(" | ")} |`);
      mdParts.push(`| ${s.table.headers.map(() => "---").join(" | ")} |`);
      for (const r of s.table.rows) mdParts.push(`| ${r.join(" | ")} |`);
      mdParts.push("");
    }
  }

  return {
    analysis_id: aid,
    report_sha256: null,
    report_json: {
      report_type: "LUNARIS_SCIENTIFIC_HAZARD_REPORT",
      schema_version: "1.0",
      is_flight_certified: false,
      scientific_gates_passed: stats.g1Passed && stats.g2Passed,
      combined_safety_score: null,
      provenance: {
        analysis_id: aid,
        dataset_id: dsId,
        dataset_name: synthesis.datasetName,
        revision_id: revId,
        hazard_version: hver,
        coordinate_system_mode: synthesis.coordMode,
        crs_id: dataset?.crs_id ?? null,
        gsd_m_per_px: stats.gsdMPerPx,
        model_id: analysis?.model_id ?? null,
        checkpoint_sha256: model?.checkpoint_sha256 ?? null,
        inference_profile: analysis?.inference_profile ?? null,
        height_measurements_valid: stats.validHeightCount,
        total_boulders: stats.boulderCount,
      },
      sections,
    },
    report_markdown: mdParts.join("\n"),
  };
}
