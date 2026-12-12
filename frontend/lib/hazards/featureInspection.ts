import type {
  BoulderDetailResponse,
  DatasetMetadataResponse,
  PointInspectionResponse,
} from "@/types/lunaris";
import { EPISTEMIC_STATUS_META, type EpistemicStatus } from "./hazardIntelligenceModel";

export interface FeatureDimensionEntry {
  label: string;
  value: string;
  isMissing?: boolean;
  note?: string;
}

export interface FeatureInspectionBrief {
  featureId: string;
  featureKind: "boulder" | "cell";
  title: string;
  coordinatesDisplay: string;
  projectedDisplay: string;
  classification: string;
  epistemicStatus: EpistemicStatus;
  dimensions: FeatureDimensionEntry[];
  measurementMethod: string;
  confidenceAndUncertainty: string;
  supportingEvidence: string[];
  sourceData: string;
  whyItMatters: string;
  whatRemainsUnknown: string[];
  recommendedNextAction: string;
}

export function buildBoulderInspectionBrief(
  detail: BoulderDetailResponse,
  dataset: DatasetMetadataResponse | null | undefined,
  g1Passed = false
): FeatureInspectionBrief | null {
  const r = detail.record;
  if (!r) return null;
  const coordMode = dataset?.coordinate_system_mode ?? "image_local";
  const isGeoref = coordMode === "lunar_georeferenced";

  const coordsDisplay =
    isGeoref && r.lunar_lon_lat_deg && r.lunar_lon_lat_deg.length >= 2
      ? `${r.lunar_lon_lat_deg[0].toFixed(6)} deg E, ${r.lunar_lon_lat_deg[1].toFixed(6)} deg N (${r.crs?.crs_id ?? "IAU_2015:30100"})`
      : `Pixel (${r.pixel_centroid?.[0]?.toFixed(1) ?? "?"}, ${r.pixel_centroid?.[1]?.toFixed(1) ?? "?"}) [Tier B Image-Local]`;

  const projDisplay =
    isGeoref && r.projected_centroid_m && r.projected_centroid_m.length >= 2
      ? `X=${r.projected_centroid_m[0].toFixed(2)} m, Y=${r.projected_centroid_m[1].toFixed(2)} m`
      : "Unavailable (Image-local non-projected imagery)";

  const maxSpan = r.feret_max_m ?? r.equivalent_diameter_m;
  const epistemicStatus: EpistemicStatus =
    maxSpan !== null && maxSpan >= 4.0 ? "POTENTIAL_HAZARD_IDENTIFIED" : g1Passed ? "VALIDATED_MEASUREMENT" : "POTENTIAL_HAZARD_IDENTIFIED";

  const heightNull = r.height_m === null || r.height_m === undefined;
  const dimensions: FeatureDimensionEntry[] = [
    {
      label: "Max Feret Diameter",
      value: r.feret_max_m !== null && r.feret_max_m !== undefined ? `${r.feret_max_m.toFixed(2)} m` : `${r.feret_max_px.toFixed(1)} px`,
      note: "Longest planar polygon span",
    },
    {
      label: "Equivalent Circular Diameter",
      value:
        r.equivalent_diameter_m !== null && r.equivalent_diameter_m !== undefined
          ? `${r.equivalent_diameter_m.toFixed(2)} m`
          : `${r.equivalent_diameter_px.toFixed(1)} px`,
      note: "Equal-area disk equivalent",
    },
    {
      label: "Footprint Area",
      value: r.area_m2 !== null && r.area_m2 !== undefined ? `${r.area_m2.toFixed(2)} m^2` : `${r.pixel_area.toFixed(1)} px^2`,
    },
    {
      label: "Perimeter",
      value: r.perimeter_m !== null && r.perimeter_m !== undefined ? `${r.perimeter_m.toFixed(2)} m` : "Unavailable without GSD",
      isMissing: r.perimeter_m === null || r.perimeter_m === undefined,
    },
    {
      label: "Vertical Height (height_m)",
      value: heightNull ? "null (Unavailable)" : `${Number(r.height_m).toFixed(2)} m`,
      isMissing: heightNull,
      note: heightNull ? "Solar geometry & stereo absent; never fabricated" : "Conditional photometry",
    },
    {
      label: "DEM Reference Elevation",
      value: isGeoref && r.dem_elevation_m !== null && r.dem_elevation_m !== undefined ? `${r.dem_elevation_m.toFixed(1)} m` : "null (No aligned DEM)",
      isMissing: !isGeoref || r.dem_elevation_m === null || r.dem_elevation_m === undefined,
    },
    {
      label: "DEM Macro-Slope",
      value: isGeoref && r.dem_slope_deg !== null && r.dem_slope_deg !== undefined ? `${r.dem_slope_deg.toFixed(1)} deg` : "null (No aligned DEM)",
      isMissing: !isGeoref || r.dem_slope_deg === null || r.dem_slope_deg === undefined,
    },
  ];

  const unknowns: string[] = [];
  if (heightNull) unknowns.push("Vertical height (height_m = null) — cannot verify whether rock clears vehicle underbody.");
  if (!g1Passed) unknowns.push("Detector validation gate G1 is NOT_PASSED; outline reflects AI candidate, not ground truth.");
  if (!isGeoref) unknowns.push("Lunar planetary coordinates & DEM elevation unavailable in Tier B image-local mode.");
  for (const f of r.uncertainty_flags ?? []) {
    unknowns.push(`Quality flag recorded: ${f}`);
  }

  return {
    featureId: r.boulder_id,
    featureKind: "boulder",
    title: `AI Boulder Candidate ${r.boulder_id}`,
    coordinatesDisplay: coordsDisplay,
    projectedDisplay: projDisplay,
    classification:
      maxSpan !== null && maxSpan >= 4.0
        ? "Large Mapped Boulder (AI Candidate)"
        : "Mapped Boulder Candidate (AI Prediction)",
    epistemicStatus,
    dimensions,
    measurementMethod: `Polygon vector geometry from ${r.model_id} (${r.profile_id}) segmentation mask scaled by ${r.gsd_m_per_px ? `${r.gsd_m_per_px.toFixed(2)} m/px GSD` : "pixel coordinates"}.`,
    confidenceAndUncertainty: `Raw detection confidence ${r.confidence_raw !== null ? `${(r.confidence_raw * 100).toFixed(1)}%` : "N/A (human entry)"}${r.confidence_calibrated !== null ? `, calibrated ${(r.confidence_calibrated * 100).toFixed(1)}%` : ""}. Detector confidence scores match likelihood, NEVER physical landing safety.`,
    supportingEvidence: [
      `Revision: ${detail.revision_id} | Model SHA: ${r.checkpoint_sha256.slice(0, 12)}...`,
      `Coverage valid at centroid: ${r.coverage_valid === false ? "Outside valid mask" : "Observed"}`,
      r.detectability_note || "Descriptive polygon geometry without height inference.",
    ],
    sourceData: `Imagery: ${dataset?.name ?? r.source_image} (${coordMode})`,
    whyItMatters:
      maxSpan !== null && maxSpan >= 4.0
        ? `At ${maxSpan.toFixed(2)} m horizontal span, this mapped rock poses a severe touchdown footpad impact or rover navigation obstruction if confirmed on the surface.`
        : "Contributes to local boulder number density, occupied rock fraction, and minimum horizontal obstacle clearance calculations.",
    whatRemainsUnknown: unknowns.length > 0 ? unknowns : ["No additional feature-level flags recorded."],
    recommendedNextAction:
      "Verify this polygon visually against the orthomosaic in Verification Queue (Accept / Edit / Reject) and preserve horizontal exclusion buffers.",
  };
}

export function buildCellInspectionBrief(
  inspection: PointInspectionResponse,
  dataset: DatasetMetadataResponse | null | undefined,
  g1Passed = false
): FeatureInspectionBrief {
  const m = inspection.measurements;
  const coordMode = dataset?.coordinate_system_mode ?? "image_local";
  const isGeoref = coordMode === "lunar_georeferenced";

  const coordsDisplay =
    isGeoref && inspection.lunar_lon_lat_deg && inspection.lunar_lon_lat_deg.length >= 2
      ? `${inspection.lunar_lon_lat_deg[0].toFixed(6)} deg E, ${inspection.lunar_lon_lat_deg[1].toFixed(6)} deg N`
      : `Imagery px (${inspection.imagery_pixel.col}, ${inspection.imagery_pixel.row}) · Grid [${inspection.grid_cell.row}, ${inspection.grid_cell.col}]`;

  const projDisplay =
    isGeoref && inspection.projected_m && inspection.projected_m.length >= 2
      ? `X=${inspection.projected_m[0].toFixed(2)} m, Y=${inspection.projected_m[1].toFixed(2)} m`
      : "Image-local grid coordinates (non-projected)";

  let epistemicStatus: EpistemicStatus = "UNCLASSIFIED_TERRAIN";
  if (m.hazard_classification === "HIGH_MAPPED_HAZARD" || m.hazard_classification === "CAUTION") {
    epistemicStatus = "POTENTIAL_HAZARD_IDENTIFIED";
  } else if (m.hazard_classification === "LOW_MAPPED_HAZARD") {
    epistemicStatus = g1Passed ? "NO_HAZARD_DETECTED" : "NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE";
  } else {
    epistemicStatus = "UNCLASSIFIED_TERRAIN";
  }

  const dimensions: FeatureDimensionEntry[] = [
    {
      label: `Focused Layer (${inspection.layer_id})`,
      value:
        inspection.focused_value === null
          ? "null (Unavailable / NoData)"
          : Array.isArray(inspection.focused_value)
            ? inspection.focused_value.join(", ")
            : `${String(inspection.focused_value)} ${inspection.units}`.trim(),
      isMissing: inspection.focused_value === null,
    },
    {
      label: "Boulder Density",
      value: m.boulder_density_per_100m2 !== null ? `${m.boulder_density_per_100m2.toFixed(2)} / 100 m^2` : "null",
      isMissing: m.boulder_density_per_100m2 === null,
    },
    {
      label: "Max Mapped Diameter (10 m window)",
      value: m.max_mapped_diameter_m !== null ? `${m.max_mapped_diameter_m.toFixed(2)} m` : "0.00 m / none in window",
    },
    {
      label: "Mapped Rock Abundance",
      value: m.rock_abundance_fraction !== null ? `${(m.rock_abundance_fraction * 100).toFixed(2)}%` : "null",
      isMissing: m.rock_abundance_fraction === null,
    },
    {
      label: "Horizontal Obstacle Clearance",
      value: m.mapped_clearance_m !== null ? `${m.mapped_clearance_m.toFixed(2)} m` : "null",
      isMissing: m.mapped_clearance_m === null,
    },
    {
      label: "DEM Elevation",
      value: isGeoref && m.elevation_m !== null ? `${m.elevation_m.toFixed(1)} m` : "null (No aligned DEM)",
      isMissing: !isGeoref || m.elevation_m === null,
    },
    {
      label: "DEM Slope",
      value: isGeoref && m.slope_deg !== null ? `${m.slope_deg.toFixed(1)} deg` : "null (No aligned DEM)",
      isMissing: !isGeoref || m.slope_deg === null,
    },
  ];

  const unknowns: string[] = [];
  if (m.hazard_classification === "UNKNOWN") {
    unknowns.push(EPISTEMIC_STATUS_META.UNCLASSIFIED_TERRAIN.description);
  }
  for (const code of inspection.unknown_reason_flags ?? []) {
    unknowns.push(`Reason code: ${code}`);
  }
  if (!m.coverage_valid) {
    unknowns.push("Cell lies outside valid observation coverage.");
  }

  return {
    featureId: `cell_${inspection.grid_cell.row}_${inspection.grid_cell.col}`,
    featureKind: "cell",
    title: `Analysis Grid Cell [${inspection.grid_cell.row}, ${inspection.grid_cell.col}]`,
    coordinatesDisplay: coordsDisplay,
    projectedDisplay: projDisplay,
    classification: m.hazard_classification,
    epistemicStatus,
    dimensions,
    measurementMethod: `${inspection.sampling_method} sampling at ${inspection.native_resolution_m ? `${inspection.native_resolution_m.toFixed(2)} m/px` : "grid"} (${inspection.artifact_version}).`,
    confidenceAndUncertainty: inspection.caveat,
    supportingEvidence: [
      `Coverage valid: ${m.coverage_valid ? "Observed" : "Masked/Unobserved"}`,
      `Quality flags: ${inspection.quality_flags.length > 0 ? inspection.quality_flags.join(", ") : "none"}`,
      `Layer artifact: ${inspection.layer_id} (${inspection.artifact_version})`,
    ],
    sourceData: `Raster cell on ${dataset?.name ?? inspection.analysis_id} (${inspection.crs_id})`,
    whyItMatters:
      m.hazard_classification === "HIGH_MAPPED_HAZARD"
        ? "This cell exceeds high-hazard obstacle or slope thresholds and constrains landing footprints and rover traversability."
        : m.hazard_classification === "CAUTION"
          ? "Elevated boulder density, moderate slope, or near-threshold uncertainty occurs here, requiring closer evaluation."
          : "This cell carries UNKNOWN status preserving unresolved detection, resolution, or shadow limitations — never assume it is hazard-free.",
    whatRemainsUnknown: unknowns.length > 0 ? unknowns : ["Bounded by active imagery resolution and DEM posting scale."],
    recommendedNextAction:
      m.hazard_classification === "UNKNOWN"
        ? "Review the listed unknown reason codes before considering this area for mission operations."
        : "Cross-check nearby boulder polygons and terrain slope overlays in Map Explorer.",
  };
}
