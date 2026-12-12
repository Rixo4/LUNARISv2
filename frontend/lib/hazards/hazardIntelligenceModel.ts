import type {
  AnalysisDetailResponse,
  DatasetMetadataResponse,
  EvidenceDashboardResponse,
  HazardAreaStat,
  HazardSummaryResponse,
  LandingOptimizationResult,
  MissionCapabilitiesResponse,
  ModelDetailResponse,
  ModelSummaryResponse,
  RoverRouteResult,
  SpatialBoulderFeature,
  TerrainMetadataResponse,
  VisualizationLayerDescriptor,
} from "@/types/lunaris";

export type EpistemicStatus =
  | "NO_HAZARD_DETECTED"
  | "NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE"
  | "INSUFFICIENT_EVIDENCE"
  | "UNCLASSIFIED_TERRAIN"
  | "POTENTIAL_HAZARD_IDENTIFIED"
  | "VALIDATED_MEASUREMENT";

export const EPISTEMIC_STATUS_META: Record<
  EpistemicStatus,
  { label: string; shortLabel: string; description: string; tone: "green" | "amber" | "red" | "neutral" | "blue" }
> = {
  NO_HAZARD_DETECTED: {
    label: "No Hazard Detected (Verified)",
    shortLabel: "Verified Clear",
    description:
      "Only applicable when detector recall gates pass, imagery meets physical resolution targets, and terrain is observed without exceeding thresholds.",
    tone: "green",
  },
  NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE: {
    label: "No Hazard Observed in Available Evidence",
    shortLabel: "None Observed (Limited)",
    description:
      "No mapped obstacle or slope exceedance appeared in current outputs, but unvalidated recall or resolution gaps prevent ruling out unseen hazards.",
    tone: "amber",
  },
  INSUFFICIENT_EVIDENCE: {
    label: "Insufficient Evidence",
    shortLabel: "Insufficient Evidence",
    description:
      "Missing sensor geometry, unaligned DEM, sub-floor pixel scale, or unpassed validation gates prevent forming a reliable scientific conclusion.",
    tone: "amber",
  },
  UNCLASSIFIED_TERRAIN: {
    label: "Unclassified Terrain (Unknown)",
    shortLabel: "Unclassified",
    description:
      "Cells marked UNKNOWN due to coverage gaps, dark shadows, low contrast, resolution limits, or unpassed G1 gate — never interpreted as safe.",
    tone: "neutral",
  },
  POTENTIAL_HAZARD_IDENTIFIED: {
    label: "Potential Hazard Identified",
    shortLabel: "Potential Hazard",
    description:
      "Model-predicted obstacles, dense boulder clusters, or steep DEM gradients exceed configured screening thresholds and require review.",
    tone: "red",
  },
  VALIDATED_MEASUREMENT: {
    label: "Validated Measurement",
    shortLabel: "Validated Measurement",
    description:
      "Geometrically verified raster/DEM measurement traceable to registered planetary metadata without extrapolated claims.",
    tone: "blue",
  },
};

export type ScenarioType =
  | "LARGE_OBSTACLE_DETECTED"
  | "BOULDER_DENSITY_CONCENTRATION"
  | "POTENTIAL_LANDING_OBSTRUCTION"
  | "STEEP_TERRAIN"
  | "HIGH_TERRAIN_ROUGHNESS"
  | "UNCLASSIFIED_TERRAIN"
  | "INSUFFICIENT_IMAGERY_RESOLUTION"
  | "MISSING_BOULDER_HEIGHT_EVIDENCE"
  | "MISSING_SOLAR_GEOMETRY"
  | "CONFLICTING_EVIDENCE"
  | "DETECTOR_VALIDATION_NOT_PASSED"
  | "NO_HAZARDS_DETECTED_IN_EVIDENCE"
  | "INSUFFICIENT_EVIDENCE_FOR_LANDING_ASSESSMENT";

export interface ScenarioExplanationCard {
  id: string;
  scenarioType: ScenarioType;
  title: string;
  severity: "high" | "moderate" | "limitation" | "info";
  category: "obstacle" | "terrain" | "evidence" | "validation";
  epistemicStatus: EpistemicStatus;
  finding: string;
  location: string;
  scientificSignificance: string;
  supportingEvidence: string;
  confidenceAndLimitations: string;
  recommendedAction: string;
  relatedLayerIds: string[];
  relatedFeatureIds: string[];
}

export type MapLayerGroupId =
  | "terrain"
  | "boulders"
  | "hazards"
  | "evidence"
  | "mission";

export interface OrganizedMapLayer {
  layerId: string;
  title: string;
  groupId: MapLayerGroupId;
  groupLabel: string;
  kind: "backend_raster" | "backend_vector" | "mission_overlay" | "unavailable_product";
  source: string;
  resolutionText: string;
  units: string;
  legendSummary: string;
  limitations: string[];
  available: boolean;
  availabilityReason: string;
  descriptor?: VisualizationLayerDescriptor;
}

export interface OrganizedLayerGroup {
  id: MapLayerGroupId;
  label: string;
  description: string;
  layers: OrganizedMapLayer[];
}

export interface EvidenceBucketItem {
  id: string;
  title: string;
  statusLabel: string;
  summary: string;
  provenance: string;
}

export interface MissionImplicationItem {
  id: string;
  title: string;
  severity: "critical_gap" | "caution" | "operational";
  implication: string;
  scientificBasis: string;
  missingOrRequiredEvidence: string;
  recommendedTargetRoute?: { label: string; href: string };
}

export interface HazardIntelligenceInput {
  analysis?: AnalysisDetailResponse | null;
  dataset?: DatasetMetadataResponse | null;
  hazardSummary?: HazardSummaryResponse | null;
  evidenceSummary?: EvidenceDashboardResponse | null;
  terrainMeta?: TerrainMetadataResponse | null;
  layers?: VisualizationLayerDescriptor[];
  boulders?: SpatialBoulderFeature[];
  modelDetail?: ModelDetailResponse | null;
  modelsList?: ModelSummaryResponse[];
  capabilities?: MissionCapabilitiesResponse | null;
  landingLatest?: LandingOptimizationResult | null;
  roverLatest?: RoverRouteResult | null;
  missionCriticalDiameterM?: number;
}

export interface HazardIntelligenceSynthesis {
  datasetName: string;
  coordMode: string;
  epistemicStatus: EpistemicStatus;
  overview: {
    examinedSummary: string;
    detectedHazardsSummary: string;
    regionsNeedingAttention: string[];
    unclassifiedSummary: string;
    availableEvidence: string[];
    missingEvidence: string[];
    limitationsMeaning: string;
    nextActions: string[];
  };
  stats: {
    observedAreaM2: number | null;
    boulderCount: number;
    highPct: number;
    cautionPct: number;
    lowPct: number;
    unknownPct: number;
    safeguardLowSupported: boolean;
    g1Passed: boolean;
    g2Passed: boolean;
    validHeightCount: number;
    maxSlopeDeg: number | null;
    gsdMPerPx: number | null;
    demResolutionM: number | null;
    maxFeretM: number | null;
    maxDensityPer100m2: number | null;
  };
  scenarios: ScenarioExplanationCard[];
  evidence: {
    available: EvidenceBucketItem[];
    limited: EvidenceBucketItem[];
    missing: EvidenceBucketItem[];
    pendingValidation: EvidenceBucketItem[];
    unsupported: EvidenceBucketItem[];
    unknownReasons: Array<{ code: string; count: number; meaning: string }>;
  };
  implications: MissionImplicationItem[];
  layerGroups: OrganizedLayerGroup[];
}

export function formatFeatureCoord(feat: SpatialBoulderFeature, coordMode: string): string {
  let ll: [number, number] | null =
    feat.properties.lunar_lon_lat_deg && feat.properties.lunar_lon_lat_deg.length >= 2
      ? [Number(feat.properties.lunar_lon_lat_deg[0]), Number(feat.properties.lunar_lon_lat_deg[1])]
      : null;

  if (!ll && coordMode === "lunar_georeferenced" && feat.geometry) {
    if (
      feat.geometry.type === "Point" &&
      Array.isArray(feat.geometry.coordinates) &&
      feat.geometry.coordinates.length >= 2
    ) {
      ll = [Number(feat.geometry.coordinates[0]), Number(feat.geometry.coordinates[1])];
    } else if (
      feat.geometry.type === "Polygon" &&
      Array.isArray(feat.geometry.coordinates) &&
      Array.isArray(feat.geometry.coordinates[0]) &&
      feat.geometry.coordinates[0].length >= 3
    ) {
      const ring = feat.geometry.coordinates[0] as number[][];
      let sumLon = 0;
      let sumLat = 0;
      let n = 0;
      for (const pt of ring) {
        if (Array.isArray(pt) && pt.length >= 2 && Number.isFinite(pt[0]) && Number.isFinite(pt[1])) {
          sumLon += Number(pt[0]);
          sumLat += Number(pt[1]);
          n += 1;
        }
      }
      if (n > 0) {
        ll = [sumLon / n, sumLat / n];
      }
    }
  }

  const px = feat.properties.pixel_centroid;
  if (coordMode === "lunar_georeferenced" && ll && Number.isFinite(ll[0]) && Number.isFinite(ll[1])) {
    return `${ll[0].toFixed(5)} deg E, ${ll[1].toFixed(5)} deg N${px && px.length >= 2 ? ` (px ${px[0].toFixed(0)}, ${px[1].toFixed(0)})` : ""}`;
  }
  if (px && px.length >= 2) {
    return `px (${px[0].toFixed(0)}, ${px[1].toFixed(0)}) [image-local]`;
  }
  return "Coordinates unavailable";
}

function explainUnknownCode(code: string): string {
  switch (code) {
    case "MODEL_VALIDATION_PENDING":
      return "Stage 02 detector optimization gate G1 has not passed, preventing low-hazard certification.";
    case "DETECTION_RECALL_INSUFFICIENT":
      return "Empirical detector recall falls below the 0.85 screening threshold or lacks coverage across size bands.";
    case "UNSUPPORTED_OBJECT_SIZE":
      return "Configured obstacle target size spans fewer than 5 pixels at current imagery GSD.";
    case "HEIGHT_ESTIMATE_UNAVAILABLE":
      return "Boulder height measurements (height_m) remain null without verified solar geometry or meter-scale stereo.";
    case "SHADOW_SUSPECTED":
      return "Dark reflectance patches could mask obstacles beneath unmodeled lunar shadows.";
    case "LOW_LOCAL_CONTRAST":
      return "Local image contrast is too weak to distinguish smooth regolith from small obstacles.";
    case "MEASUREMENT_THRESHOLD_OVERLAP":
      return "Measured obstacle or slope values lie near threshold boundaries within localization/sizing uncertainty.";
    case "NO_DEM_ELEVATION":
      return "No aligned DEM is present to characterize terrain slope or elevation relief.";
    default:
      return "Spatial or epistemic uncertainty prevents deterministic classification.";
  }
}

export function synthesizeHazardIntelligence(input: HazardIntelligenceInput): HazardIntelligenceSynthesis {
  const analysis = input.analysis ?? null;
  const dataset = input.dataset ?? null;
  const hazard = input.hazardSummary ?? null;
  const evidence = input.evidenceSummary ?? null;
  const terrain = input.terrainMeta ?? null;
  const layers = input.layers ?? [];
  const boulders = input.boulders ?? [];
  const modelDetail = input.modelDetail ?? null;
  const capsEntries = input.capabilities?.capabilities?.entries ?? {};

  const srcEv = (evidence?.source_evidence ?? {}) as Record<string, unknown>;
  const aiEv = (evidence?.ai_evidence ?? {}) as Record<string, unknown>;
  const hazEv = (evidence?.hazard_evidence ?? {}) as Record<string, unknown>;
  const advEv = (evidence?.advanced_scientific_evidence ?? {}) as Record<string, unknown>;
  const misEv = (evidence?.mission_evidence ?? {}) as Record<string, unknown>;
  const gates = (evidence?.gate_statuses ?? {}) as Record<string, unknown>;

  const datasetName = dataset?.name ?? analysis?.dataset_id ?? "Active Lunar Dataset";
  const coordMode = dataset?.coordinate_system_mode ?? (terrain?.coordinate_system_mode ?? "image_local");
  const gsd = dataset?.gsd_m_per_px ?? null;
  const observedAreaM2 =
    typeof srcEv.observed_area_m2 === "number" ? srcEv.observed_area_m2 : null;

  const statsMap = hazard?.area_stats ?? {};
  const highStat = statsMap.HIGH_MAPPED_HAZARD as HazardAreaStat | undefined;
  const cautStat = statsMap.CAUTION as HazardAreaStat | undefined;
  const lowStat = statsMap.LOW_MAPPED_HAZARD as HazardAreaStat | undefined;
  const unkStat = statsMap.UNKNOWN as HazardAreaStat | undefined;

  const highPct = Number(highStat?.pct_of_observed ?? 0);
  const cautionPct = Number(cautStat?.pct_of_observed ?? 0);
  const lowPct = Number(lowStat?.pct_of_observed ?? 0);
  const unknownPct = Number(unkStat?.pct_of_observed ?? 0);
  const safeguardLowSupported = Boolean(hazard?.safeguard_low_hazard_supported ?? false);

  const g1Passed = Boolean(gates.g1_detector_optimization_passed ?? false);
  const g2Passed = Boolean(gates.g2_stage03_scientific_acceptance_passed ?? false);
  const validHeightCount = Number(advEv.valid_conditional_height_count ?? 0);
  const photometryStatus = String(advEv.photometry_status ?? "SOLAR_GEOMETRY_UNAVAILABLE");

  const tcfg = (hazard?.threshold_config ?? {}) as Record<string, unknown>;
  const densitySum = (hazard?.density_summary ?? {}) as Record<string, unknown>;
  const maxDensityPer100m2 =
    typeof densitySum.density_per_100m2_max === "number" ? densitySum.density_per_100m2_max : null;
  const maxSlopeDeg = typeof terrain?.max_slope_deg === "number" ? terrain.max_slope_deg : null;
  const demResolutionM = terrain?.native_dem_resolution_m ?? null;

  const slopeHighThresh = typeof tcfg.slope_high_above_deg === "number" ? tcfg.slope_high_above_deg : 10.0;
  const slopeCautionThresh = typeof tcfg.slope_low_upper_deg === "number" ? tcfg.slope_low_upper_deg : 5.0;
  const diamHighThresh = typeof tcfg.diameter_high_above_m === "number" ? tcfg.diameter_high_above_m : 4.0;
  const densCautionThresh = typeof tcfg.density_low_upper_per_100m2 === "number" ? tcfg.density_low_upper_per_100m2 : 2.0;
  const densHighThresh = typeof tcfg.density_high_above_per_100m2 === "number" ? tcfg.density_high_above_per_100m2 : 5.0;
  const missionTargetDiam = input.missionCriticalDiameterM ?? (typeof tcfg.mission_critical_diameter_m === "number" ? tcfg.mission_critical_diameter_m : 2.0);

  const unknownReasonCountsRaw = (hazEv.unknown_reason_counts ?? {}) as Record<string, number>;
  const unknownReasons = Object.entries(unknownReasonCountsRaw)
    .filter(([, cnt]) => cnt > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([code, count]) => ({ code, count, meaning: explainUnknownCode(code) }));

  const sortedByFeret = [...boulders].sort(
    (a, b) =>
      (b.properties.feret_max_m ?? b.properties.equivalent_diameter_m ?? 0) -
      (a.properties.feret_max_m ?? a.properties.equivalent_diameter_m ?? 0)
  );
  const largestBoulder = sortedByFeret[0] ?? null;
  const maxFeretM = largestBoulder
    ? largestBoulder.properties.feret_max_m ?? largestBoulder.properties.equivalent_diameter_m ?? null
    : null;

  // Determine overall headline epistemic status honestly
  let epistemicStatus: EpistemicStatus = "INSUFFICIENT_EVIDENCE";
  if (highPct > 0 || (maxFeretM !== null && maxFeretM >= diamHighThresh)) {
    epistemicStatus = "POTENTIAL_HAZARD_IDENTIFIED";
  } else if (unknownPct >= 99.9) {
    epistemicStatus = "UNCLASSIFIED_TERRAIN";
  } else if (boulders.length === 0 && !g1Passed) {
    epistemicStatus = "NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE";
  } else if (g1Passed && g2Passed && safeguardLowSupported && highPct === 0 && unknownPct < 10) {
    epistemicStatus = "NO_HAZARD_DETECTED";
  }

  // Build Scenario Intelligence cards strictly from real findings & reason codes
  const scenarios: ScenarioExplanationCard[] = [];

  const largeBoulders = sortedByFeret.filter(
    (b) => (b.properties.feret_max_m ?? b.properties.equivalent_diameter_m ?? 0) >= diamHighThresh
  );
  if (largeBoulders.length > 0 && largestBoulder) {
    const topIds = largeBoulders.slice(0, 3).map((b) => b.properties.boulder_id);
    scenarios.push({
      id: "scn_large_obstacle",
      scenarioType: "LARGE_OBSTACLE_DETECTED",
      title: `Large Obstacles Detected (${largeBoulders.length} >= ${diamHighThresh.toFixed(1)} m)`,
      severity: "high",
      category: "obstacle",
      epistemicStatus: "POTENTIAL_HAZARD_IDENTIFIED",
      finding: `AI instance segmentation mapped ${largeBoulders.length} boulder candidate(s) meeting or exceeding the ${diamHighThresh.toFixed(1)} m High Hazard diameter cutoff, led by ${largestBoulder.properties.boulder_id} at ${(maxFeretM ?? 0).toFixed(2)} m max Feret span.`,
      location: `Primary peak obstacle ${largestBoulder.properties.boulder_id} located at ${formatFeatureCoord(largestBoulder, coordMode)}.`,
      scientificSignificance:
        "Meter-scale boulders above vehicle footprint limits represent direct mechanical impact or hang-up hazards even where regional DEM macro-slopes look benign.",
      supportingEvidence: `Delinated on boulder_polygons and physical_diameter (${boulders.length} total mapped detections; ${largeBoulders.length} >= ${diamHighThresh.toFixed(1)} m).`,
      confidenceAndLimitations:
        "Detection outlines are AI model predictions (EXP-C fallback; G1 NOT_PASSED) with null vertical height measurements; footprint width is measured while vertical protrusion remains unverified.",
      recommendedAction:
        "Inspect the flagged polygons in Interactive Map Explorer and enforce horizontal exclusion buffers in Mission Planner.",
      relatedLayerIds: ["boulder_polygons", "physical_diameter", "obstacle_clearance", "hazard_classification"],
      relatedFeatureIds: topIds,
    });
  }

  if (maxDensityPer100m2 !== null && maxDensityPer100m2 >= densCautionThresh) {
    const isHigh = maxDensityPer100m2 >= densHighThresh;
    scenarios.push({
      id: "scn_boulder_density",
      scenarioType: "BOULDER_DENSITY_CONCENTRATION",
      title: isHigh ? "Dense Boulder Field Concentration" : "Elevated Localized Boulder Density",
      severity: isHigh ? "high" : "moderate",
      category: "obstacle",
      epistemicStatus: "POTENTIAL_HAZARD_IDENTIFIED",
      finding: `Moving-window obstacle density (10 x 10 m analysis window) peaks at ${maxDensityPer100m2.toFixed(2)} boulders/100 m^2, exceeding the ${isHigh ? "High" : "Caution"} threshold (${(isHigh ? densHighThresh : densCautionThresh).toFixed(1)}/100 m^2).`,
      location: "Concentrated in rocky ejecta patches visible on the boulder_density and rock_abundance rasters.",
      scientificSignificance:
        "Clustered boulder fields reduce unobstructed touchdown clearance windows and force tight multi-turn rover detours.",
      supportingEvidence: `boulder_density & rock_abundance rasters (mean ${Number(densitySum.density_per_100m2_mean ?? 0).toFixed(3)}/100 m^2, max ${maxDensityPer100m2.toFixed(2)}/100 m^2).`,
      confidenceAndLimitations:
        "Density reflects mapped >=5 px candidates only; unresolved smaller rocks (<3 m at 0.6 m/px) can increase true obstacle crowding.",
      recommendedAction:
        "Avoid landing footprints centered over elevated density cells and apply obstacle clearance overlays during rover route planning.",
      relatedLayerIds: ["boulder_density", "rock_abundance", "hazard_classification"],
      relatedFeatureIds: [],
    });
  }

  if (highPct > 0 || cautionPct > 0) {
    scenarios.push({
      id: "scn_landing_obstruction",
      scenarioType: "POTENTIAL_LANDING_OBSTRUCTION",
      title: "Potential Touchdown Footprint Obstruction",
      severity: highPct > 0 ? "high" : "moderate",
      category: "obstacle",
      epistemicStatus: "POTENTIAL_HAZARD_IDENTIFIED",
      finding: `${highPct.toFixed(1)}% of observed terrain is classified HIGH_MAPPED_HAZARD and ${cautionPct.toFixed(1)}% CAUTION across the classified hazard surface.`,
      location: "Highlighted across red/amber zones in hazard_classification and buffered footprints on obstacle_clearance.",
      scientificSignificance:
        "Spacecraft touchdown pads and underbodies cannot safely straddle unverified rock fields or steep local slopes inside mapped obstruction zones.",
      supportingEvidence: `hazard_classification (h${hazard?.hazard_version ?? 1}) & obstacle_clearance (median clearance ${Number((hazard?.clearance_summary as Record<string, unknown>)?.median_available_clearance_m ?? 0).toFixed(1)} m).`,
      confidenceAndLimitations:
        "Classification applies configured screening thresholds to currently mapped features only; absence of red cells elsewhere does not verify obstacle-free terrain.",
      recommendedAction:
        "Exclude HIGH_MAPPED_HAZARD cells from touchdown site screening and evaluate SE(2) lander geometry explicitly in Mission Planner.",
      relatedLayerIds: ["hazard_classification", "obstacle_clearance", "obstacle_occupancy"],
      relatedFeatureIds: [],
    });
  }

  if (terrain?.available && maxSlopeDeg !== null && maxSlopeDeg >= slopeCautionThresh) {
    const steepHigh = maxSlopeDeg >= slopeHighThresh;
    scenarios.push({
      id: "scn_steep_terrain",
      scenarioType: "STEEP_TERRAIN",
      title: steepHigh ? `Steep Macro-Terrain Slopes (Up to ${maxSlopeDeg.toFixed(1)} deg)` : `Moderate Terrain Slopes (${maxSlopeDeg.toFixed(1)} deg peak)`,
      severity: steepHigh ? "high" : "moderate",
      category: "terrain",
      epistemicStatus: "POTENTIAL_HAZARD_IDENTIFIED",
      finding: `Aligned ${demResolutionM ?? 2.0} m/px DEM slope analysis measures local terrain gradients up to ${maxSlopeDeg.toFixed(1)} deg, exceeding the ${steepHigh ? slopeHighThresh.toFixed(1) : slopeCautionThresh.toFixed(1)} deg ${steepHigh ? "High Hazard" : "Caution"} cutoff.`,
      location: "Crater walls and topographic scarps visible on terrain_slope and dem_elevation.",
      scientificSignificance:
        "Excessive surface tilt threatens spacecraft landing stability, induces wheel slip, and limits rover traverse energy margins.",
      supportingEvidence: `dem_elevation & terrain_slope (${demResolutionM ?? 2.0} m/px native scale, elevation range ${terrain.elevation_bounds_m ? `${terrain.elevation_bounds_m[0]?.toFixed(1)} m to ${terrain.elevation_bounds_m[1]?.toFixed(1)} m` : "registered"}).`,
      confidenceAndLimitations:
        "2.0 m/px DEM captures macro-scale gradients reliably within source metadata, but smooths over metre-scale micro-slopes and crater rims.",
      recommendedAction:
        "Overlay terrain_slope in Map Explorer and restrict rover A* pathfinding max-slope limits accordingly.",
      relatedLayerIds: ["terrain_slope", "dem_elevation", "hazard_classification"],
      relatedFeatureIds: [],
    });
  }

  // Terrain roughness / local relief limitation or Tier B missing DEM
  scenarios.push({
    id: "scn_roughness_unresolved",
    scenarioType: "HIGH_TERRAIN_ROUGHNESS",
    title: terrain?.available ? "Sub-2 m Terrain Roughness Unresolved at DEM Scale" : "Terrain Slope & Roughness Unmeasured (Missing DEM)",
    severity: "limitation",
    category: "terrain",
    epistemicStatus: "INSUFFICIENT_EVIDENCE",
    finding: terrain?.available
      ? `No dedicated surface roughness or micro-relief product is supported because the ${demResolutionM ?? 2.0} m/px DEM resolves broad gradients only (resolves_individual_boulders=false).`
      : "No aligned Digital Elevation Model is registered for this dataset, so slope, elevation relief, and roughness cannot be evaluated.",
    location: terrain?.available ? "Applies across the entire 2.0 m/px DEM footprint." : "Entire study area.",
    scientificSignificance:
      "Centimetre-to-decimetre surface roughness and micro-craters below DEM posting spacing strongly affect lander footpad loads and rover chassis clearance.",
    supportingEvidence: `terrain/metadata limitations (${terrain?.limitations?.[0] ?? "DEM missing or 2.0 m/px macro scale"}).`,
    confidenceAndLimitations:
      "True roughness layers are intentionally marked unavailable rather than approximated from coarse elevation gradients.",
    recommendedAction:
      "Do not infer smooth micro-topography from benign 2 m DEM cells; acquire higher-resolution stereo or lidar products for final certification.",
    relatedLayerIds: ["dem_elevation", "terrain_slope"],
    relatedFeatureIds: [],
  });

  if (unknownPct > 0 || unknownReasons.length > 0) {
    scenarios.push({
      id: "scn_unclassified_terrain",
      scenarioType: "UNCLASSIFIED_TERRAIN",
      title: `Unclassified Terrain Preserved (${unknownPct.toFixed(1)}% UNKNOWN)`,
      severity: "limitation",
      category: "evidence",
      epistemicStatus: "UNCLASSIFIED_TERRAIN",
      finding: `${unknownPct.toFixed(1)}% of observed terrain carries UNKNOWN hazard status${unknownReasons.length > 0 ? `, driven by ${unknownReasons.slice(0, 3).map((u) => u.code).join(", ")}` : ""}.`,
      location: "Gray hatched regions on hazard_classification and encoded bitflags in unknown_reason_mask.",
      scientificSignificance:
        "Treating unclassified pixels as safe terrain would silently hide detection blind spots, shadowed obstacles, and unvalidated model recall.",
      supportingEvidence: `unknown_reason_mask (${unknownReasons.map((u) => `${u.code}: ${u.count}`).join("; ") || "active uncertainty bitflags"}).`,
      confidenceAndLimitations:
        "UNKNOWN is an epistemic boundary, not a physical hazard measurement; it prevents LOW_MAPPED_HAZARD claims until underlying gaps close.",
      recommendedAction:
        "Click gray UNKNOWN cells in Map Explorer to view cell-level reason codes and prioritize evidence collection.",
      relatedLayerIds: ["unknown_reason_mask", "hazard_classification", "visibility_proxy"],
      relatedFeatureIds: [],
    });
  }

  const belowResolutionFloor =
    (gsd !== null && gsd > 0 && missionTargetDiam / gsd < 5.0) ||
    Boolean(unknownReasonCountsRaw.UNSUPPORTED_OBJECT_SIZE);
  if (belowResolutionFloor || gsd === null) {
    const pxSpan = gsd && gsd > 0 ? missionTargetDiam / gsd : null;
    scenarios.push({
      id: "scn_insufficient_resolution",
      scenarioType: "INSUFFICIENT_IMAGERY_RESOLUTION",
      title: gsd === null ? "Missing Pixel Scale (GSD Unverified)" : `Imagery Resolution Insufficient for ${missionTargetDiam.toFixed(1)} m Obstacles`,
      severity: "limitation",
      category: "evidence",
      epistemicStatus: "INSUFFICIENT_EVIDENCE",
      finding:
        gsd !== null && pxSpan !== null
          ? `A ${missionTargetDiam.toFixed(1)} m mission-critical obstacle spans only ${pxSpan.toFixed(2)} px at native ${gsd.toFixed(2)} m/px imagery scale, falling below the 5.0 px detectability floor (${(gsd * 5).toFixed(2)} m).`
          : "No calibrated metres-per-pixel Ground Sample Distance (GSD) is available to translate pixel polygons into physical metres.",
      location: "Applies uniformly across the imagery swath (detectability_status layer).",
      scientificSignificance:
        "Obstacles smaller than ~5 pixels cannot be reliably separated from sensor noise or regolith texture, creating blind spots for smaller hazardous rocks.",
      supportingEvidence: `detectability_status & mission_evidence (${(misEv.unsupported_requirements as string[] | undefined)?.[0] ?? "below 5 px floor"}).`,
      confidenceAndLimitations:
        "Increasing GSD or acquiring sub-0.4 m/px orbital imagery is necessary before certifying clearance of <=2 m obstacles.",
      recommendedAction:
        "Treat current obstacle counts as lower bounds for >=5 px rocks and request finer-resolution NAC/lander imagery where <2 m rocks matter.",
      relatedLayerIds: ["detectability_status", "mission_compatibility", "orthomosaic"],
      relatedFeatureIds: [],
    });
  }

  if (validHeightCount === 0 && boulders.length > 0) {
    scenarios.push({
      id: "scn_missing_heights",
      scenarioType: "MISSING_BOULDER_HEIGHT_EVIDENCE",
      title: "Individual Boulder Heights Unavailable (height_m = null)",
      severity: "limitation",
      category: "evidence",
      epistemicStatus: "INSUFFICIENT_EVIDENCE",
      finding: `Valid vertical boulder heights exist for 0 of ${boulders.length} mapped boulders; all individual height_m fields remain strictly null.`,
      location: "Applies to every polygon feature across boulder_polygons.",
      scientificSignificance:
        "Without rock height measurements, rover underbody clearance and lander skirt impact margins cannot be resolved vertically from height data alone.",
      supportingEvidence: `physical_evidence / height_aware_clearance (${capsEntries.height_aware_clearance?.reason ?? "HEIGHT_EVIDENCE_UNAVAILABLE"}).`,
      confidenceAndLimitations:
        "LUNARIS preserves height_m = null and refuses to fabricate 3D obstacle heights from 2D polygons or smooth DEM elevation.",
      recommendedAction:
        "Rely on conservative 2D horizontal obstacle exclusion zones rather than assuming boulders fit beneath vehicle clearance.",
      relatedLayerIds: ["boulder_polygons", "obstacle_clearance"],
      relatedFeatureIds: [],
    });
  }

  const shadowCap = capsEntries.shadow_photometry;
  if (
    photometryStatus === "SOLAR_GEOMETRY_UNAVAILABLE" ||
    photometryStatus === "NOT_REQUESTED" ||
    shadowCap?.validation_status === "MISSING_REQUIRED_DATA" ||
    Number(unknownReasonCountsRaw.SHADOW_SUSPECTED ?? 0) > 0
  ) {
    scenarios.push({
      id: "scn_missing_solar",
      scenarioType: "MISSING_SOLAR_GEOMETRY",
      title: "Missing Solar Illumination Geometry",
      severity: "limitation",
      category: "evidence",
      epistemicStatus: "INSUFFICIENT_EVIDENCE",
      finding: `Single-acquisition imagery lacks verified solar incidence and azimuth angles (${photometryStatus}); ${Number(unknownReasonCountsRaw.SHADOW_SUSPECTED ?? 0).toLocaleString()} dark cells are flagged only as unverified shadow proxies.`,
      location: "Dark reflectance zones highlighted in visibility_proxy and shadow_photometry (unavailable).",
      scientificSignificance:
        "Solar geometry is essential both for shadow-length height estimation and for ruling out hidden obstacles concealed inside deep shadows.",
      supportingEvidence: `visibility_proxy & shadow_photometry (${shadowCap?.reason ?? "SOLAR_GEOMETRY_UNAVAILABLE"}).`,
      confidenceAndLimitations:
        "Dark patches in visibility_proxy indicate radiometric darkness, not confirmed boulder shadows; synthetic photometry cannot replace true orbital metadata.",
      recommendedAction:
        "Ingest calibrated PDS/ISIS solar geometry metadata or secondary opposite-illumination acquisitions to resolve dark zones.",
      relatedLayerIds: ["visibility_proxy", "shadow_photometry", "unknown_reason_mask"],
      relatedFeatureIds: [],
    });
  }

  if (Number(unknownReasonCountsRaw.MEASUREMENT_THRESHOLD_OVERLAP ?? 0) > 0) {
    scenarios.push({
      id: "scn_conflicting_evidence",
      scenarioType: "CONFLICTING_EVIDENCE",
      title: `Near-Threshold Boundary & Shadow Overlap (${Number(unknownReasonCountsRaw.MEASUREMENT_THRESHOLD_OVERLAP).toLocaleString()} cells)`,
      severity: "moderate",
      category: "evidence",
      epistemicStatus: "INSUFFICIENT_EVIDENCE",
      finding: `${Number(unknownReasonCountsRaw.MEASUREMENT_THRESHOLD_OVERLAP).toLocaleString()} grid cells lie within spatial or sizing uncertainty margins across active Caution/High hazard cutoffs.`,
      location: "Boundary transition halos around boulders and slope contours (unknown_reason_mask).",
      scientificSignificance:
        "Small segmentation boundary shifts or ±1 px sizing jitter can flip marginal cells across deterministic threshold lines.",
      supportingEvidence: `unknown_reason_mask -> MEASUREMENT_THRESHOLD_OVERLAP (${unknownReasonCountsRaw.MEASUREMENT_THRESHOLD_OVERLAP} cells).`,
      confidenceAndLimitations:
        "Near-threshold uncertainty reflects honest geometric error bounds rather than crisp binary boundaries.",
      recommendedAction:
        "Inspect near-threshold transition cells manually or tighten Analysis Settings margins if engineering tolerances are strict.",
      relatedLayerIds: ["unknown_reason_mask", "hazard_classification", "obstacle_clearance"],
      relatedFeatureIds: [],
    });
  }

  if (!g1Passed) {
    scenarios.push({
      id: "scn_g1_not_passed",
      scenarioType: "DETECTOR_VALIDATION_NOT_PASSED",
      title: "Detector Validation Gate (G1) Not Passed",
      severity: "limitation",
      category: "validation",
      epistemicStatus: "INSUFFICIENT_EVIDENCE",
      finding: `Active perception model (${analysis?.model_id ?? "EXP-C fallback"}) has G1 = NOT_PASSED${modelDetail?.limitations?.[0] ? ` (${modelDetail.limitations[0]})` : ""}, and Stage 03 G2 remains NOT_PASSED.`,
      location: "Applies globally across all AI-derived boulder, density, and hazard products.",
      scientificSignificance:
        "Empirical recall (e.g. 0.4527 at default screening evaluation) means a substantial fraction of real rocks can go undetected in imagery.",
      supportingEvidence: `gate_statuses (g1=false, g2=false) & mission_evidence (${(misEv.unsupported_requirements as string[] | undefined)?.join(" | ") ?? "G1 pending"}).`,
      confidenceAndLimitations:
        "Human review improves catalogue quality locally (HUMAN_VERIFIED_NOT_GROUND_TRUTH), but cannot substitute for blind independent recall calibration.",
      recommendedAction:
        "Restrict outputs to exploratory screening and research diagnostics until an independently benchmarked detector passes G1.",
      relatedLayerIds: ["detectability_status", "hazard_classification"],
      relatedFeatureIds: [],
    });
  }

  if (boulders.length === 0 && highPct === 0 && cautionPct === 0) {
    scenarios.push({
      id: "scn_no_hazards_observed",
      scenarioType: "NO_HAZARDS_DETECTED_IN_EVIDENCE",
      title: "No Mapped Hazards Observed in Available Evidence",
      severity: "info",
      category: "validation",
      epistemicStatus: g1Passed && g2Passed && safeguardLowSupported ? "NO_HAZARD_DETECTED" : "NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE",
      finding:
        "Zero boulder polygons and zero slope/density exceedances were observed under the current analysis run.",
      location: "Entire observed region.",
      scientificSignificance:
        g1Passed && g2Passed
          ? "With validated detector recall and complete terrain coverage, low hazard is directly supported."
          : "Because detector validation (G1) or terrain prerequisites remain incomplete, absence of mapped hazards does NOT prove safe terrain.",
      supportingEvidence: "0 mapped boulders in catalogue; hazard_classification reflects threshold outcomes under active safeguard.",
      confidenceAndLimitations:
        "Distinguish 'no hazard observed in available evidence' from verified hazard absence.",
      recommendedAction:
        "Verify dataset GSD, DEM coverage, and detector G1 validation before relying on negative detections.",
      relatedLayerIds: ["orthomosaic", "hazard_classification", "observation_coverage"],
      relatedFeatureIds: [],
    });
  }

  if (!g1Passed || !g2Passed || !safeguardLowSupported || !terrain?.available) {
    scenarios.push({
      id: "scn_insufficient_landing",
      scenarioType: "INSUFFICIENT_EVIDENCE_FOR_LANDING_ASSESSMENT",
      title: "Insufficient Evidence for Validated Landing Assessment",
      severity: "limitation",
      category: "validation",
      epistemicStatus: "INSUFFICIENT_EVIDENCE",
      finding: `Overall mission compatibility is ${String(misEv.overall_compatibility_status ?? "UNSUPPORTED")}; available evidence supports provisional screening only, not a flight-certified landing-safety verdict.`,
      location: "Applies across all candidate zones within the region.",
      scientificSignificance:
        "Incomplete detector recall, missing rock heights, 2 m macro-DEM scale, and unavailable stereo/multi-illumination products prevent certifying any landing point as safe.",
      supportingEvidence: `mission_evidence (${String(misEv.overall_compatibility_status ?? "UNSUPPORTED")}), landing screening outcome=${input.landingLatest?.outcome_status ?? "NOT_EXECUTED"}.`,
      confidenceAndLimitations:
        "Strict scientific landing screening correctly abstains (`INSUFFICIENT_EVIDENCE`); exploratory screening may only rank mapped geometric clearances provisionally.",
      recommendedAction:
        "Use Mission Planner in Exploratory mode strictly for relative candidate comparison while logging required follow-up observations.",
      relatedLayerIds: ["mission_compatibility", "hazard_classification"],
      relatedFeatureIds: [],
    });
  }

  // Overview narrative
  const regionsAttention: string[] = [];
  if (highPct > 0) {
    regionsAttention.push(
      `${highPct.toFixed(1)}% of observed terrain flagged as HIGH_MAPPED_HAZARD (large mapped obstacles or slope >= ${slopeHighThresh.toFixed(1)} deg).`
    );
  }
  if (cautionPct > 0) {
    regionsAttention.push(
      `${cautionPct.toFixed(1)}% flagged as CAUTION due to moderate slope, elevated boulder concentration, or near-threshold uncertainty.`
    );
  }
  if (largestBoulder) {
    regionsAttention.push(
      `Largest mapped rock candidate ${largestBoulder.properties.boulder_id} (${(maxFeretM ?? 0).toFixed(2)} m max Feret) at ${formatFeatureCoord(largestBoulder, coordMode)}.`
    );
  }
  if (terrain?.available && maxSlopeDeg !== null && maxSlopeDeg >= slopeHighThresh) {
    regionsAttention.push(
      `Peak DEM macro-slopes reach ${maxSlopeDeg.toFixed(1)} deg across topographic scarps/crater rims.`
    );
  }
  if (regionsAttention.length === 0) {
    regionsAttention.push("No localized high-hazard exceedances were mapped within the currently available evidence.");
  }

  const availableEvidenceList: string[] = [
    `${boulders.length} AI-predicted boulder segmentation footprints (${coordMode === "lunar_georeferenced" ? "IAU_2015 lunar coordinates & pixel centroids" : "image-local pixel coordinates"})`,
    gsd ? `Orthomosaic imagery calibrated at ${gsd.toFixed(2)} m/px nominal pixel scale` : "Source imagery loaded without calibrated GSD",
    terrain?.available
      ? `Aligned ${demResolutionM ?? 2.0} m/px DEM elevation & slope (${terrain.elevation_bounds_m?.[0]?.toFixed(1) ?? "?"} to ${terrain.elevation_bounds_m?.[1]?.toFixed(1) ?? "?"} m; max slope ${maxSlopeDeg?.toFixed(1) ?? "?"} deg)`
      : "No aligned DEM elevation grid attached",
  ];

  const missingEvidenceList: string[] = [];
  if (validHeightCount === 0) missingEvidenceList.push("Individual boulder vertical heights (height_m = null)");
  if (photometryStatus !== "AVAILABLE") missingEvidenceList.push("Acquisition solar incidence & azimuth geometry (photometry unavailable)");
  if (!g1Passed) missingEvidenceList.push("Validated Stage 02 G1 detector recall benchmark (EXP-C fallback active)");
  if (!terrain?.available) missingEvidenceList.push("Aligned Digital Elevation Model & surface slope products");
  else missingEvidenceList.push("Sub-2 m terrain micro-roughness & stereo ASP/ISIS height products");

  const overview = {
    examinedSummary: `LUNARIS examined ${datasetName}${observedAreaM2 ? ` (${(observedAreaM2 / 1e4).toFixed(2)} hectares / ${observedAreaM2.toLocaleString(undefined, { maximumFractionDigits: 0 })} m^2 observed)` : ""} using AI boulder segmentation (${analysis?.model_id ?? "EXP-C"}, profile ${analysis?.inference_profile ?? "regional_scan"}), ${terrain?.available ? `an aligned ${demResolutionM ?? 2.0} m/px DEM` : "no aligned DEM"}, and 10 x 10 m spatial hazard windows.`,
    detectedHazardsSummary:
      boulders.length > 0 || highPct > 0 || cautionPct > 0
        ? `Model predictions delineated ${boulders.length} candidate boulder(s)${maxFeretM ? ` up to ${maxFeretM.toFixed(2)} m Feret span` : ""}. Combined hazard screening flags ${highPct.toFixed(1)}% as High Mapped Hazard and ${cautionPct.toFixed(1)}% as Caution across mapped terrain.`
        : "No boulder obstacles or terrain slope hazards exceeded active screening cutoffs in available observations.",
    regionsNeedingAttention: regionsAttention,
    unclassifiedSummary: `${unknownPct.toFixed(1)}% of observed terrain remains UNKNOWN (unclassified)${!safeguardLowSupported ? ", with LOW_MAPPED_HAZARD explicitly withheld (0%)" : ""}. UNKNOWN denotes unresolved detector recall, 5 px size-floor blind spots, or unverified dark shadows — never safe landing terrain.`,
    availableEvidence: availableEvidenceList,
    missingEvidence: missingEvidenceList,
    limitationsMeaning: !g1Passed
      ? "Because G1 detector validation is NOT_PASSED and boulder heights are null, these findings are conditional screening aids for what was observed — not proof that unmarked ground is hazard-free or flight-safe."
      : "Findings remain bounded by pixel resolution, DEM posting scale, and sensor coverage limits.",
    nextActions: [
      "Inspect high-hazard clusters and UNKNOWN cells on the Interactive Map Explorer to understand local reason codes.",
      "Review Scenario Intelligence cards to separate mapped obstacles from resolution and photometry blind spots.",
      "Use Mission Planner (Exploratory) or Verification to adjudicate key candidates before exporting the 11-section Scientific Hazard Report.",
    ],
  };

  // Evidence 5 buckets
  const evidenceBuckets = {
    available: [
      {
        id: "ev_ortho",
        title: "Orthomosaic Source Imagery",
        statusLabel: gsd ? `${gsd.toFixed(2)} m/px` : "Image-Local",
        summary: `${dataset?.width_px ?? "?"} x ${dataset?.height_px ?? "?"} px raster registered in ${coordMode} (${dataset?.crs_id ?? "image_local"}).`,
        provenance: `Layer: orthomosaic | SHA ${dataset?.imagery_sha256?.slice(0, 12) ?? "—"}`,
      },
      {
        id: "ev_coverage",
        title: "Valid Observation Coverage Mask",
        statusLabel: "Observed",
        summary: observedAreaM2
          ? `Separates ${observedAreaM2.toLocaleString(undefined, { maximumFractionDigits: 0 })} m^2 of valid image coverage from unobserved mosaic margins.`
          : "Coverage mask tracks observed vs nodata pixels.",
        provenance: "Layer: observation_coverage",
      },
    ] as EvidenceBucketItem[],
    limited: [
      ...(terrain?.available
        ? [
            {
              id: "ev_dem",
              title: "DEM Elevation & Macro-Slope",
              statusLabel: `${demResolutionM ?? 2.0} m/px`,
              summary: `Valid fraction ${(Number(terrain.valid_terrain_fraction ?? 1) * 100).toFixed(0)}%, max slope ${maxSlopeDeg?.toFixed(1) ?? "?"} deg; resolves broad terrain gradients only (cannot resolve sub-2 m boulders).`,
              provenance: "Layers: dem_elevation, terrain_slope",
            },
          ]
        : []),
      {
        id: "ev_boulders",
        title: "AI Boulder Polygons & Horizontal Sizing",
        statusLabel: `${boulders.length} predictions`,
        summary: "Planar Feret diameter, equivalent diameter, and unioned footprint area are computed in metres; vertical heights remain null.",
        provenance: `Model: ${analysis?.model_id ?? "EXP-C"} (${String(aiEv.calibration_status ?? "INSUFFICIENT_EVIDENCE")})`,
      },
    ] as EvidenceBucketItem[],
    missing: [
      ...(validHeightCount === 0
        ? [
            {
              id: "ev_heights",
              title: "Individual Boulder Heights (height_m)",
              statusLabel: "null",
              summary: "No valid individual rock height estimates exist because solar incidence/azimuth and stereo products are missing.",
              provenance: "Flag: HEIGHT_ESTIMATE_UNAVAILABLE",
            },
          ]
        : []),
      ...(!terrain?.available
        ? [
            {
              id: "ev_dem_missing",
              title: "Aligned Digital Elevation Model",
              statusLabel: "Missing",
              summary: "No verified DEM is attached to this analysis; slope and elevation relief remain unknown.",
              provenance: "Flag: NO_DEM_ELEVATION",
            },
          ]
        : []),
      {
        id: "ev_solar",
        title: "Solar Incidence & Azimuth Metadata",
        statusLabel: photometryStatus,
        summary: "Dark reflectance patches are tracked as unverified visibility proxies without solar illumination angles.",
        provenance: `Photometry status: ${photometryStatus}`,
      },
    ] as EvidenceBucketItem[],
    pendingValidation: [
      {
        id: "ev_g1",
        title: "Stage 02 Detector Validation Gate (G1)",
        statusLabel: g1Passed ? "PASSED" : "NOT_PASSED",
        summary: g1Passed
          ? "Detector optimization gate verified."
          : "Fallback EXP-C weights active; independent blind recall benchmark has not cleared the G1 release threshold.",
        provenance: `Model SHA: ${modelDetail?.checkpoint_sha256?.slice(0, 12) ?? "fallback"}`,
      },
      {
        id: "ev_g2",
        title: "Stage 03 Scientific Release Gate (G2)",
        statusLabel: g2Passed ? "PASSED" : "NOT_PASSED",
        summary: g2Passed
          ? "End-to-end scientific release checks verified."
          : "Provisional screening outputs only; independent ground-truth validation remains pending.",
        provenance: "Gate status registry",
      },
    ] as EvidenceBucketItem[],
    unsupported: Object.values(capsEntries)
      .filter((c) => c.validation_status !== "AVAILABLE" && c.validation_status !== "VALIDATED")
      .map((c) => ({
        id: `cap_${c.capability_id}`,
        title: c.display_name,
        statusLabel: c.validation_status,
        summary: c.reason,
        provenance: c.missing_inputs.length > 0 ? `Requires: ${c.missing_inputs.join("; ")}` : "Capability registry",
      })),
  };

  // Mission Implications (NO SAFE/UNSAFE verdicts or composite scores!)
  const implications: MissionImplicationItem[] = [
    {
      id: "imp_characterization",
      title: "Additional terrain characterization required before site certification",
      severity: "critical_gap",
      implication:
        "Available imagery and 2 m/px elevation characterize macro-slopes and larger (>3 m) mapped rocks, leaving smaller metre-scale hazards and micro-roughness unresolved.",
      scientificBasis: `${unknownPct.toFixed(1)}% terrain classified UNKNOWN; G1=${g1Passed ? "PASSED" : "NOT_PASSED"}.`,
      missingOrRequiredEvidence: "Blind-validated detector recall (G1) and higher-resolution (<0.35 m/px) optical/stereo imagery.",
      recommendedTargetRoute: { label: "Inspect Unknown Regions on Map", href: "/hazards?view=map" },
    },
    {
      id: "imp_heights",
      title: "Individual boulder heights cannot currently be established",
      severity: "caution",
      implication:
        "All vehicle routing and touchdown footpad assessments must treat mapped rocks as 2D horizontal exclusion obstacles rather than assuming underbody straddle clearance.",
      scientificBasis: `${validHeightCount} of ${boulders.length} boulders have valid heights; height_m remains strictly null.`,
      missingOrRequiredEvidence: "Verified solar illumination geometry or ASP/ISIS stereo height reconstruction.",
      recommendedTargetRoute: { label: "Open Mission Simulator (2D Obstacle Avoidance)", href: "/simulation" },
    },
    ...(largestBoulder || (maxSlopeDeg !== null && maxSlopeDeg >= slopeHighThresh)
      ? [
          {
            id: "imp_inspection",
            title: "Candidate hazard zones require closer inspection",
            severity: "caution" as const,
            implication: `Mapped high-hazard pockets (${highPct.toFixed(1)}%), large obstacles${largestBoulder ? ` such as ${largestBoulder.properties.boulder_id} (${(maxFeretM ?? 0).toFixed(2)} m)` : ""}, and steep macro-slopes${maxSlopeDeg !== null ? ` (up to ${maxSlopeDeg.toFixed(1)} deg)` : ""} impose exclusion constraints on landing footprints and rover paths.`,
            scientificBasis: `High Mapped Hazard ${highPct.toFixed(1)}%, Caution ${cautionPct.toFixed(1)}%.`,
            missingOrRequiredEvidence: "Analyst verification review and Mission Planner SE(2) footprint clearance evaluation.",
            recommendedTargetRoute: { label: "Screen Touchdown Sites", href: "/mission" },
          },
        ]
      : []),
    {
      id: "imp_landing_withheld",
      title: "Available evidence does not support a landing-safety conclusion",
      severity: "critical_gap",
      implication:
        "LUNARIS outputs provide conditional scientific screening and comparative hazard context only; strict landing safety approval cannot be asserted from this dataset state.",
      scientificBasis: `Mission compatibility=${String(misEv.overall_compatibility_status ?? "UNSUPPORTED")}; combined_safety_score=null.`,
      missingOrRequiredEvidence: "Completion of G1/G2 gates plus height/roughness evidence matching target vehicle requirements.",
      recommendedTargetRoute: { label: "View Full 11-Section Report", href: "/hazards?view=reports" },
    },
  ];

  // Organize 5 Logical Map Layer Groups (every layer displays source, resolution, units, legend, limitations)
  const byId = new Map(layers.map((l) => [l.layer_id, l]));

  const buildFromBackend = (
    layerId: string,
    groupId: MapLayerGroupId,
    groupLabel: string,
    fallbackTitle: string,
    sourceText: string,
    unavailableTitleReason?: string
  ): OrganizedMapLayer => {
    const desc = byId.get(layerId);
    if (!desc) {
      return {
        layerId,
        title: fallbackTitle,
        groupId,
        groupLabel,
        kind: "unavailable_product",
        source: sourceText,
        resolutionText: "Unavailable",
        units: "N/A",
        legendSummary: "Product not generated or unsupported on current source data.",
        limitations: [unavailableTitleReason ?? "Required source evidence is absent."],
        available: false,
        availabilityReason: unavailableTitleReason ?? "MISSING_REQUIRED_DATA",
      };
    }
    const isMissing =
      desc.availability_status === "MISSING_REQUIRED_DATA" ||
      desc.availability_status === "NOT_AVAILABLE" ||
      desc.availability_status === "INSUFFICIENT_EVIDENCE";
    const entries = desc.legend?.entries ?? [];
    const legendSummary =
      entries.length > 0
        ? entries.map((e) => e.label).join(" · ")
        : desc.legend?.vmin !== undefined && desc.legend?.vmax !== undefined
          ? `Continuous [${Number(desc.legend.vmin).toFixed(2)} to ${Number(desc.legend.vmax).toFixed(2)}] ${desc.units}`
          : desc.units;

    return {
      layerId: desc.layer_id,
      title: desc.title,
      groupId,
      groupLabel,
      kind: desc.layer_type === "vector" ? "backend_vector" : "backend_raster",
      source: sourceText,
      resolutionText:
        desc.native_resolution_m !== null && desc.native_resolution_m !== undefined
          ? `${desc.native_resolution_m.toFixed(2)} m/px${desc.visualization_resolution_m ? ` (grid ${desc.visualization_resolution_m.toFixed(2)} m)` : ""}`
          : coordMode === "image_local"
            ? "Image-local px"
            : "Native grid",
      units: desc.units,
      legendSummary,
      limitations: desc.limitations.length > 0 ? desc.limitations : ["Subject to source raster resolution and coverage."],
      available: !isMissing,
      availabilityReason: desc.availability_status,
      descriptor: desc,
    };
  };

  const baseGsdText = gsd ? `${gsd.toFixed(2)} m/px` : "Image-local";
  const demResText = demResolutionM ? `${demResolutionM.toFixed(2)} m/px DEM` : "Requires aligned DEM";

  const layerGroups: OrganizedLayerGroup[] = [
    {
      id: "terrain",
      label: "Terrain",
      description: "Elevation, surface tilt, and physical relief availability",
      layers: [
        buildFromBackend(
          "orthomosaic",
          "terrain",
          "Terrain",
          "Lunar Orthomosaic Imagery",
          `${datasetName} (${baseGsdText})`
        ),
        buildFromBackend(
          "dem_elevation",
          "terrain",
          "Terrain",
          "Digital Elevation Model (Elevation)",
          `Aligned DEM (${demResText})`,
          "No aligned DEM attached to this dataset."
        ),
        buildFromBackend(
          "terrain_slope",
          "terrain",
          "Terrain",
          "Terrain Slope Gradient",
          `Derived from aligned DEM (${demResText})`,
          "Slope unavailable without aligned DEM."
        ),
        {
          layerId: "terrain_roughness",
          title: "Terrain Roughness (Sub-DEM Scale)",
          groupId: "terrain",
          groupLabel: "Terrain",
          kind: "unavailable_product",
          source: "Requires <0.5 m stereo or lidar elevation",
          resolutionText: "Unavailable",
          units: "m RMS",
          legendSummary: "Withheld — cannot be computed honestly from a 2.0 m/px DEM.",
          limitations: [
            terrain?.available
              ? `Native ${demResolutionM ?? 2.0} m/px DEM only supports macro-slope, not sub-2 m roughness.`
              : "No DEM available.",
          ],
          available: false,
          availabilityReason: "NOT_AVAILABLE",
        },
        {
          layerId: "local_relief",
          title: "Micro-Scale Local Relief",
          groupId: "terrain",
          groupLabel: "Terrain",
          kind: "unavailable_product",
          source: "Requires multi-view stereo ASP/ISIS",
          resolutionText: "Unavailable",
          units: "metres",
          legendSummary: "Withheld — local relief below 2.0 m posting spacing is unresolved.",
          limitations: ["ASP/ISIS stereo elevation stack unavailable on local host."],
          available: false,
          availabilityReason: "UNSUPPORTED_PREREQUISITES",
        },
      ],
    },
    {
      id: "boulders",
      label: "Boulder Intelligence",
      description: "Mapped rock outlines, spatial density, sizing, and height status",
      layers: [
        buildFromBackend(
          "boulder_polygons",
          "boulders",
          "Boulder Intelligence",
          "Boulder Detections (Polygons)",
          `AI Perception (${analysis?.model_id ?? "EXP-C"})`
        ),
        buildFromBackend(
          "boulder_density",
          "boulders",
          "Boulder Intelligence",
          "Boulder Density Heatmap",
          "10 x 10 m moving window over mapped polygons"
        ),
        buildFromBackend(
          "physical_diameter",
          "boulders",
          "Boulder Intelligence",
          "Boulder Size Distribution (Max Feret)",
          "Metric polygon span in local 10 m window"
        ),
        {
          layerId: "boulder_height_product",
          title: "Boulder Height (Photometry / Stereo)",
          groupId: "boulders",
          groupLabel: "Boulder Intelligence",
          kind: "unavailable_product",
          source: "Requires solar geometry or ASP/ISIS stereo",
          resolutionText: "Unavailable",
          units: "metres (height_m)",
          legendSummary: `All ${boulders.length} boulder height_m values remain null.`,
          limitations: [
            "Single-acquisition imagery lacks solar incidence/azimuth; vertical heights are never fabricated.",
          ],
          available: validHeightCount > 0,
          availabilityReason: validHeightCount > 0 ? "AVAILABLE" : "MISSING_REQUIRED_DATA",
        },
      ],
    },
    {
      id: "hazards",
      label: "Hazard Intelligence",
      description: "Classified hazard zones, rock area severity, and obstacle clearance buffers",
      layers: [
        buildFromBackend(
          "hazard_classification",
          "hazards",
          "Hazard Intelligence",
          "Hazard Classification",
          `Stage 03 Engine (h${hazard?.hazard_version ?? 1})`
        ),
        buildFromBackend(
          "rock_abundance",
          "hazards",
          "Hazard Intelligence",
          "Rock Abundance / Hazard Density Fraction",
          "Unioned boulder polygon area fraction (10 m window)"
        ),
        buildFromBackend(
          "obstacle_occupancy",
          "hazards",
          "Hazard Intelligence",
          "Hazard Severity / Obstacle Occupancy",
          "Mapped obstacle footprint mask"
        ),
        buildFromBackend(
          "obstacle_clearance",
          "hazards",
          "Hazard Intelligence",
          "Obstacle Buffers & Clearance",
          `Euclidean distance + ${Number(tcfg.obstacle_buffer_m ?? 0).toFixed(2)} m buffer`
        ),
      ],
    },
    {
      id: "evidence",
      label: "Evidence & Uncertainty",
      description: "Observation coverage, unknown masks, resolution bounds, and shadow proxies",
      layers: [
        buildFromBackend(
          "detectability_status",
          "evidence",
          "Evidence & Uncertainty",
          "Detection Confidence / Detectability Floor",
          "5 px detectability floor vs GSD"
        ),
        buildFromBackend(
          "observation_coverage",
          "evidence",
          "Evidence & Uncertainty",
          "Evidence Coverage Mask",
          "Valid raster & coverage footprint"
        ),
        buildFromBackend(
          "unknown_reason_mask",
          "evidence",
          "Evidence & Uncertainty",
          "Unknown Regions & Reason Bitmask",
          "Per-cell epistemic unknown flags"
        ),
        buildFromBackend(
          "visibility_proxy",
          "evidence",
          "Evidence & Uncertainty",
          "Shadow Evidence (Visibility Proxy)",
          "Provisional radiometric contrast proxy"
        ),
        buildFromBackend(
          "shadow_photometry",
          "evidence",
          "Evidence & Uncertainty",
          "Calibrated Shadow Height Photometry",
          "Conditional solar shadow model",
          "Missing solar incidence and azimuth angles."
        ),
      ],
    },
    {
      id: "mission",
      label: "Mission Planning",
      description: "Landing footprints, exclusion zones, traversability, and rover corridors",
      layers: [
        {
          layerId: "candidate_landing_zones",
          title: "Candidate Landing Zones (SE(2))",
          groupId: "mission",
          groupLabel: "Mission Planning",
          kind: "mission_overlay",
          source: input.landingLatest
            ? `Mission Planner (${input.landingLatest.screening_mode})`
            : "Not yet computed",
          resolutionText: baseGsdText,
          units: "clearance (m)",
          legendSummary: input.landingLatest
            ? `${(input.landingLatest.candidates.length || input.landingLatest.exploratory_candidates.length)} ranked candidate(s) available to overlay.`
            : "Run screening in Mission Planner to project SE(2) lander footprints.",
          limitations: [
            "Exploratory candidates ignore G1 validation limits and serve comparative screening only.",
          ],
          available: Boolean(
            input.landingLatest &&
              (input.landingLatest.candidates.length > 0 || input.landingLatest.exploratory_candidates.length > 0)
          ),
          availabilityReason: input.landingLatest ? input.landingLatest.outcome_status : "NOT_EXECUTED",
        },
        buildFromBackend(
          "mission_compatibility",
          "mission",
          "Mission Planning",
          "Mission Compatibility / Exclusion Zones",
          `Profile: ${String(misEv.mission_id ?? "apollo17_general_screening")}`
        ),
        {
          layerId: "traversability",
          title: "Rover Traversability Status",
          groupId: "mission",
          groupLabel: "Mission Planning",
          kind: "mission_overlay",
          source: input.roverLatest ? `Pathfinder (${input.roverLatest.status})` : "Stage 06C Pathfinder",
          resolutionText: demResText,
          units: "traversable cost",
          legendSummary: input.roverLatest
            ? `Feasible: ${input.roverLatest.feasible ? "Yes" : "No"} | Guaranteed: ${input.roverLatest.is_traversability_guaranteed ? "Yes" : "No (Exploratory)"}`
            : "Evaluate route feasibility in Mission Simulator.",
          limitations: ["Exploratory traversability does not certify absence of sub-pixel obstacles."],
          available: Boolean(input.roverLatest),
          availabilityReason: input.roverLatest ? input.roverLatest.status : "NOT_EXECUTED",
        },
        {
          layerId: "rover_route_corridors",
          title: "Rover Route Corridors (A* Path)",
          groupId: "mission",
          groupLabel: "Mission Planning",
          kind: "mission_overlay",
          source: input.roverLatest ? `Stage 06C A* (${input.roverLatest.result_id})` : "Not yet computed",
          resolutionText: baseGsdText,
          units: "metres polyline",
          legendSummary: input.roverLatest?.feasible
            ? `${input.roverLatest.route_length_m?.toFixed(1) ?? "?"} m traverse route overlaid on map.`
            : "Compute a feasible route in Mission Simulator to visualize corridor overlay.",
          limitations: ["Uses 2D obstacle inflation; rover clearance assumes flat ground clearance check."],
          available: Boolean(input.roverLatest?.feasible),
          availabilityReason: input.roverLatest ? input.roverLatest.status : "NOT_EXECUTED",
        },
      ],
    },
  ];

  return {
    datasetName,
    coordMode,
    epistemicStatus,
    overview,
    stats: {
      observedAreaM2,
      boulderCount: boulders.length,
      highPct,
      cautionPct,
      lowPct,
      unknownPct,
      safeguardLowSupported,
      g1Passed,
      g2Passed,
      validHeightCount,
      maxSlopeDeg,
      gsdMPerPx: gsd,
      demResolutionM,
      maxFeretM,
      maxDensityPer100m2,
    },
    scenarios,
    evidence: {
      ...evidenceBuckets,
      unknownReasons,
    },
    implications,
    layerGroups,
  };
}
