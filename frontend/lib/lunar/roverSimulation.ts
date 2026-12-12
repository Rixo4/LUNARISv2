import type {
  DatasetMetadataResponse,
  LandingCandidateRecord,
  LandingOptimizationResult,
  PointInspectionResponse,
  RoverRouteResult,
} from "@/types/lunaris";

/**
 * Documented nominal surface rover traverse speed used ONLY for illustrative
 * travel-time estimation along validated A* routes (0.15 m/s ≈ 540 m/hr).
 * This is a kinematic planning assumption, NOT flight-certified dynamics
 * and NOT spacecraft descent physics.
 */
export const DEFAULT_ROVER_NOMINAL_SPEED_MPS = 0.15;

export interface DestinationValidationResult {
  valid: boolean;
  blockingReasons: string[];
  warnings: string[];
  crsId: string;
  coordinateSystemMode: string;
  px: [number, number];
  projectedM: [number, number] | null;
  lunarLonLatDeg: [number, number] | null;
  coverageValid: boolean | null;
  terrainAvailable: boolean;
  elevationM: number | null;
  slopeDeg: number | null;
  hazardClassification: string | null;
  obstacleOccupancy: boolean | null;
}

export interface RoverRouteTimeline {
  valid: boolean;
  validationFailureReason: string | null;
  waypointsPx: Array<[number, number]>;
  waypointsProjectedM: Array<[number, number]>;
  waypointsLonLatDeg: Array<[number, number]> | null;
  elevationProfileM: Array<number | null>;
  cumulativeDistancesM: number[];
  segmentLengthsM: number[];
  totalDistanceM: number;
  estimatedTravelTimeSec: number;
  nominalSpeedMps: number;
  maxSlopeDeg: number | null;
  minClearanceM: number | null;
  elevationNetChangeM: number | null;
  elevationGainM: number | null;
  elevationLossM: number | null;
  elevationAvailable: boolean;
}

export interface RoverTelemetryFrame {
  progress: number;
  distanceTraveledM: number;
  remainingDistanceM: number;
  elapsedTimeSec: number;
  remainingTimeSec: number;
  positionPx: [number, number];
  positionProjectedM: [number, number] | null;
  positionLonLatDeg: [number, number] | null;
  headingRad: number;
  currentSegmentIndex: number;
  waypointsCompleted: number;
  totalWaypoints: number;
  currentElevationM: number | null;
  currentSegmentMaxSlopeDeg: number | null;
  completed: boolean;
}

/** Verify that a landing optimization result belongs to the active analysis, revision, and hazard version. */
export function isLandingCandidateCurrent(
  landing: LandingOptimizationResult | null | undefined,
  activeAnalysis:
    | {
        analysis_id: string;
        active_revision_id: string;
        hazard_version: number;
      }
    | null
    | undefined
): boolean {
  if (!landing || !activeAnalysis) return false;
  if (landing.stale) return false;
  if (landing.analysis_id !== activeAnalysis.analysis_id) return false;
  if (landing.revision_id !== activeAnalysis.active_revision_id) return false;
  if (landing.hazard_version !== activeAnalysis.hazard_version) return false;
  return true;
}

/** Resolve the selected landing candidate from official or exploratory candidates. */
export function resolveSelectedLandingCandidate(
  landing: LandingOptimizationResult | null | undefined,
  selectedCandidateId: string | null | undefined
): LandingCandidateRecord | null {
  if (!landing) return null;
  const list =
    landing.candidates.length > 0 ? landing.candidates : landing.exploratory_candidates;
  if (!list.length) return null;
  if (selectedCandidateId) {
    const exact = list.find((c) => c.candidate_id === selectedCandidateId);
    if (exact) return exact;
  }
  return list[0] ?? null;
}

/** Validate that a rover route is current, feasible, has >= 2 waypoints, and passes all segment checks. */
export function isRoverRouteCurrentAndValid(
  route: RoverRouteResult | null | undefined,
  activeAnalysis:
    | {
        analysis_id: string;
        active_revision_id: string;
        hazard_version: number;
      }
    | null
    | undefined
): { valid: boolean; reason: string | null } {
  if (!route) return { valid: false, reason: "No rover route computed." };
  if (route.stale) {
    return {
      valid: false,
      reason: `Route ${route.result_id} is stale (${route.revision_id}); recompute for current revision.`,
    };
  }
  if (activeAnalysis) {
    if (route.analysis_id && route.analysis_id !== activeAnalysis.analysis_id) {
      return { valid: false, reason: "Route belongs to a different analysis session." };
    }
    if (route.revision_id !== activeAnalysis.active_revision_id) {
      return {
        valid: false,
        reason: `Route revision (${route.revision_id}) does not match active revision (${activeAnalysis.active_revision_id}).`,
      };
    }
    if (route.hazard_version !== activeAnalysis.hazard_version) {
      return {
        valid: false,
        reason: `Route hazard version (h${route.hazard_version}) does not match active hazard version (h${activeAnalysis.hazard_version}).`,
      };
    }
  }
  if (!route.feasible) {
    return {
      valid: false,
      reason: route.explanation || `Route unavailable (${route.status}).`,
    };
  }
  if (!route.waypoints_px || route.waypoints_px.length < 2) {
    return { valid: false, reason: "Route has fewer than two waypoints." };
  }
  const failedSegments = (route.segment_checks ?? []).filter((sc) => !sc.valid);
  if (failedSegments.length > 0) {
    const codes = Array.from(new Set(failedSegments.flatMap((s) => s.reason_codes))).join(", ");
    return {
      valid: false,
      reason: `Route failed segment validation (${codes || "INVALID_SEGMENT"}).`,
    };
  }
  return { valid: true, reason: null };
}

/** Validate user-selected destination against dataset bounds, CRS, coverage, obstacles, and DEM terrain. */
export function validateDestinationSelection(params: {
  px: [number, number];
  dataset: DatasetMetadataResponse | null | undefined;
  inspection: PointInspectionResponse | null | undefined;
  requireTerrainEvidence: boolean;
  unknownTerrainPolicy: "BLOCKED" | "PENALIZED_EXPLORATORY";
}): DestinationValidationResult {
  const { px, dataset, inspection, requireTerrainEvidence, unknownTerrainPolicy } = params;
  const blockingReasons: string[] = [];
  const warnings: string[] = [];

  const finitePx = Number.isFinite(px[0]) && Number.isFinite(px[1]);
  if (!finitePx) {
    blockingReasons.push("Destination pixel coordinates are non-finite.");
  }
  if (!dataset) {
    blockingReasons.push("Dataset metadata unavailable; cannot validate spatial extent.");
  } else if (
    finitePx &&
    (px[0] < 0 || px[0] >= dataset.width_px || px[1] < 0 || px[1] >= dataset.height_px)
  ) {
    blockingReasons.push(
      `Destination (${Math.round(px[0])}, ${Math.round(px[1])} px) lies outside dataset bounds (${dataset.width_px}x${dataset.height_px} px).`
    );
  }

  const crsId = inspection?.crs_id ?? dataset?.crs_id ?? "image_local";
  const coordMode = dataset?.coordinate_system_mode ?? "image_local";
  if (coordMode === "image_local") {
    warnings.push("Dataset is Tier B image-local (no Lunar CRS); coordinates are pixel/local metric only.");
  }

  const coverageValid = inspection ? inspection.measurements.coverage_valid : null;
  const elevationM = inspection?.measurements.elevation_m ?? null;
  const slopeDeg = inspection?.measurements.slope_deg ?? null;
  const hazardClass = inspection?.measurements.hazard_classification ?? null;
  const obstacleOcc = inspection?.measurements.obstacle_occupancy ?? null;
  const terrainAvailable = Boolean(dataset?.has_dem) && elevationM !== null && slopeDeg !== null;

  if (inspection) {
    if (!inspection.measurements.coverage_valid) {
      blockingReasons.push("Destination falls outside observed imagery coverage.");
    }
    if (inspection.measurements.obstacle_occupancy === true) {
      blockingReasons.push("Destination intersects a mapped obstacle footprint.");
    }
    if (requireTerrainEvidence && !terrainAvailable) {
      blockingReasons.push("Required DEM terrain evidence (elevation/slope) is unavailable at this destination.");
    } else if (!terrainAvailable) {
      warnings.push("DEM elevation/slope unavailable at destination; terrain profile will remain null.");
    }
    if (hazardClass === "UNKNOWN" && unknownTerrainPolicy === "BLOCKED") {
      warnings.push(
        "Destination cell has UNKNOWN hazard classification; A* with BLOCKED unknown policy may abstain unless policy or exploratory screening permits traversal."
      );
    } else if (hazardClass === "HIGH_MAPPED_HAZARD") {
      warnings.push("Destination cell lies in HIGH_MAPPED_HAZARD terrain.");
    }
  } else if (dataset && requireTerrainEvidence && !dataset.has_dem) {
    blockingReasons.push("Dataset has no registered DEM while terrain evidence is required.");
  }

  return {
    valid: blockingReasons.length === 0,
    blockingReasons,
    warnings,
    crsId,
    coordinateSystemMode: coordMode,
    px,
    projectedM: inspection?.projected_m ?? null,
    lunarLonLatDeg: coordMode === "lunar_georeferenced" ? inspection?.lunar_lon_lat_deg ?? null : null,
    coverageValid,
    terrainAvailable,
    elevationM,
    slopeDeg,
    hazardClassification: hazardClass,
    obstacleOccupancy: obstacleOcc,
  };
}

/** Build a deterministic traverse timeline from a validated rover route without fabricating missing DEM elevations. */
export function buildRoverRouteTimeline(
  route: RoverRouteResult | null | undefined,
  activeAnalysis:
    | {
        analysis_id: string;
        active_revision_id: string;
        hazard_version: number;
      }
    | null
    | undefined,
  nominalSpeedMps: number = DEFAULT_ROVER_NOMINAL_SPEED_MPS
): RoverRouteTimeline | null {
  const check = isRoverRouteCurrentAndValid(route, activeAnalysis);
  if (!route || !check.valid) return null;

  const safeSpeed =
    Number.isFinite(nominalSpeedMps) && nominalSpeedMps > 0
      ? nominalSpeedMps
      : DEFAULT_ROVER_NOMINAL_SPEED_MPS;
  const wpsPx = route.waypoints_px;
  const wpsM = route.waypoints_projected_m ?? [];
  const segChecks = route.segment_checks ?? [];
  const segLengths: number[] = [];
  const cumDist: number[] = [0];

  for (let i = 0; i < wpsPx.length - 1; i++) {
    let segLen: number;
    if (segChecks[i] && Number.isFinite(segChecks[i].length_m) && segChecks[i].length_m >= 0) {
      segLen = segChecks[i].length_m;
    } else if (wpsM[i] && wpsM[i + 1]) {
      segLen = Math.hypot(wpsM[i + 1][0] - wpsM[i][0], wpsM[i + 1][1] - wpsM[i][1]);
    } else {
      segLen = Math.hypot(wpsPx[i + 1][0] - wpsPx[i][0], wpsPx[i + 1][1] - wpsPx[i][1]);
    }
    segLengths.push(segLen);
    cumDist.push(cumDist[cumDist.length - 1] + segLen);
  }

  const computedSum = cumDist[cumDist.length - 1];
  const totalDistanceM =
    route.route_length_m !== null &&
    Number.isFinite(route.route_length_m) &&
    route.route_length_m > 0
      ? route.route_length_m
      : computedSum;

  const elevProfile = route.elevation_profile_m ?? [];
  const finiteElevs = elevProfile.filter(
    (v): v is number => typeof v === "number" && Number.isFinite(v)
  );
  const elevationAvailable = finiteElevs.length >= 2;
  let elevationNetChangeM: number | null = null;
  let elevationGainM: number | null = null;
  let elevationLossM: number | null = null;

  if (elevationAvailable) {
    const firstValid = elevProfile.find(
      (v): v is number => typeof v === "number" && Number.isFinite(v)
    )!;
    let lastValid = firstValid;
    for (let i = elevProfile.length - 1; i >= 0; i--) {
      const v = elevProfile[i];
      if (typeof v === "number" && Number.isFinite(v)) {
        lastValid = v;
        break;
      }
    }
    elevationNetChangeM = Number((lastValid - firstValid).toFixed(3));
    let gain = 0;
    let loss = 0;
    let prev: number | null = null;
    for (const v of elevProfile) {
      if (typeof v === "number" && Number.isFinite(v)) {
        if (prev !== null) {
          const d = v - prev;
          if (d > 0) gain += d;
          else if (d < 0) loss += Math.abs(d);
        }
        prev = v;
      }
    }
    elevationGainM = Number(gain.toFixed(3));
    elevationLossM = Number(loss.toFixed(3));
  }

  return {
    valid: true,
    validationFailureReason: null,
    waypointsPx: wpsPx,
    waypointsProjectedM: wpsM,
    waypointsLonLatDeg:
      route.coordinate_system_mode === "lunar_georeferenced" ? route.waypoints_lon_lat_deg : null,
    elevationProfileM: elevProfile,
    cumulativeDistancesM: cumDist,
    segmentLengthsM: segLengths,
    totalDistanceM,
    estimatedTravelTimeSec: totalDistanceM / safeSpeed,
    nominalSpeedMps: safeSpeed,
    maxSlopeDeg: route.slope_max_deg,
    minClearanceM: route.min_mapped_obstacle_clearance_m,
    elevationNetChangeM,
    elevationGainM,
    elevationLossM,
    elevationAvailable,
  };
}

/** Sample interpolated rover pose and telemetry at normalized progress [0..1]. */
export function sampleRoverTelemetry(
  timeline: RoverRouteTimeline,
  route: RoverRouteResult,
  rawProgress: number
): RoverTelemetryFrame {
  const progress = Math.max(0, Math.min(1, Number.isFinite(rawProgress) ? rawProgress : 0));
  const totalCum = timeline.cumulativeDistancesM[timeline.cumulativeDistancesM.length - 1] || 0;
  const targetCum = progress * totalCum;
  const nWps = timeline.waypointsPx.length;

  let segIdx = 0;
  for (let i = 0; i < nWps - 1; i++) {
    if (targetCum >= timeline.cumulativeDistancesM[i + 1] && i < nWps - 2) {
      segIdx = i + 1;
    } else {
      segIdx = i;
      break;
    }
  }
  if (progress >= 1) segIdx = Math.max(0, nWps - 2);

  const d0 = timeline.cumulativeDistancesM[segIdx] ?? 0;
  const d1 = timeline.cumulativeDistancesM[segIdx + 1] ?? d0;
  const localT =
    d1 > d0 ? Math.max(0, Math.min(1, (targetCum - d0) / (d1 - d0))) : progress >= 1 ? 1 : 0;

  const p0 = timeline.waypointsPx[segIdx];
  const p1 = timeline.waypointsPx[Math.min(segIdx + 1, nWps - 1)];
  const posPx: [number, number] = [
    p0[0] + (p1[0] - p0[0]) * localT,
    p0[1] + (p1[1] - p0[1]) * localT,
  ];
  const headingRad = Math.atan2(p1[1] - p0[1], p1[0] - p0[0]);

  let posM: [number, number] | null = null;
  if (timeline.waypointsProjectedM[segIdx] && timeline.waypointsProjectedM[segIdx + 1]) {
    const m0 = timeline.waypointsProjectedM[segIdx];
    const m1 = timeline.waypointsProjectedM[segIdx + 1];
    posM = [m0[0] + (m1[0] - m0[0]) * localT, m0[1] + (m1[1] - m0[1]) * localT];
  }

  let posLL: [number, number] | null = null;
  if (
    timeline.waypointsLonLatDeg &&
    timeline.waypointsLonLatDeg[segIdx] &&
    timeline.waypointsLonLatDeg[segIdx + 1]
  ) {
    const l0 = timeline.waypointsLonLatDeg[segIdx];
    const l1 = timeline.waypointsLonLatDeg[segIdx + 1];
    posLL = [l0[0] + (l1[0] - l0[0]) * localT, l0[1] + (l1[1] - l0[1]) * localT];
  }

  const e0 = timeline.elevationProfileM[segIdx];
  const e1 = timeline.elevationProfileM[segIdx + 1];
  const currentElevationM =
    typeof e0 === "number" &&
    Number.isFinite(e0) &&
    typeof e1 === "number" &&
    Number.isFinite(e1)
      ? Number((e0 + (e1 - e0) * localT).toFixed(2))
      : typeof e0 === "number" && Number.isFinite(e0)
      ? Number(e0.toFixed(2))
      : null;

  let waypointsCompleted = 1;
  if (progress >= 1) {
    waypointsCompleted = nWps;
  } else {
    for (let i = 1; i < nWps; i++) {
      if (targetCum >= timeline.cumulativeDistancesM[i] - 1e-6) {
        waypointsCompleted = i + 1;
      }
    }
  }

  const distTraveled = progress * timeline.totalDistanceM;
  const remDist = Math.max(0, timeline.totalDistanceM - distTraveled);
  const elapsedSec = distTraveled / timeline.nominalSpeedMps;
  const remSec = remDist / timeline.nominalSpeedMps;
  const segCheck = route.segment_checks?.[segIdx];

  return {
    progress,
    distanceTraveledM: distTraveled,
    remainingDistanceM: remDist,
    elapsedTimeSec: elapsedSec,
    remainingTimeSec: remSec,
    positionPx: posPx,
    positionProjectedM: posM,
    positionLonLatDeg: posLL,
    headingRad,
    currentSegmentIndex: segIdx,
    waypointsCompleted,
    totalWaypoints: nWps,
    currentElevationM,
    currentSegmentMaxSlopeDeg: segCheck?.max_slope_deg ?? null,
    completed: progress >= 1,
  };
}

/** Format a duration in seconds as human-readable text. */
export function formatDurationSeconds(sec: number | null | undefined): string {
  if (sec === null || sec === undefined || !Number.isFinite(sec) || sec < 0) return "—";
  const rounded = Math.round(sec);
  const mins = Math.floor(rounded / 60);
  const remS = rounded % 60;
  if (mins >= 60) {
    const hrs = Math.floor(mins / 60);
    const remM = mins % 60;
    return `${hrs}h ${remM}m ${remS}s`;
  }
  if (mins > 0) return `${mins}m ${remS}s`;
  return `${remS}s`;
}
