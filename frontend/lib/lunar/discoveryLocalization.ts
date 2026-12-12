import type {
  AnalysisSummaryItem,
  DatasetMetadataResponse,
  DatasetSummaryResponse,
  VisualizationLayerDescriptor,
} from "@/types/lunaris";

export interface SpatialRegistrationMetadata {
  crsId: string;
  projectionMode: "lunar_georeferenced";
  resolutionMPerPx: number | null;
  widthPx: number;
  heightPx: number;
  /** [westDeg, southDeg, eastDeg, northDeg] in IAU_2015:30100 */
  boundsLonLatDeg: [number, number, number, number];
  boundsProjectedM: [number, number, number, number] | null;
  orientationDeg: number;
  centerLonDeg: number;
  centerLatDeg: number;
  footprintGeoJson: {
    type: "Polygon";
    coordinates: number[][][];
  };
  source: "analysis_orthomosaic_layer" | "dataset_metadata" | "ai_localized" | "manual_control_points" | "manual_transform";
  methodLabel?: string;
  confidence?: number;
}

export interface RegisteredDiscoveryRecord {
  id: string;
  datasetId: string;
  datasetName: string;
  analysisId: string | null;
  previewUrl: string | null;
  registration: SpatialRegistrationMetadata;
  registeredAtUtc: string;
  visible: boolean;
}

export interface UnregisteredDatasetRecord {
  datasetId: string;
  name: string;
  tier: string;
  coordinateSystemMode: string;
  widthPx: number | null;
  heightPx: number | null;
  createdUtc: string;
  reason: string;
  localizationStatus:
    | "awaiting_localization"
    | "retrieving_references"
    | "matching_features"
    | "verifying_geometry"
    | "failed";
}

// ---------------------------------------------------------------------------
// Modular AI-Assisted Image Localization Interfaces (Future Pipeline Contract)
// ---------------------------------------------------------------------------

export interface ReferenceTileCandidate {
  tileId: string;
  sourceDataset: string;
  boundsLonLatDeg: [number, number, number, number];
  resolutionMPerPx: number;
  similarityScore: number;
}

export interface FeatureMatchResult {
  candidateTileId: string;
  keypointCount: number;
  inlierCount: number;
  inlierRatio: number;
  homography3x3: number[] | null;
}

export interface GeometricVerificationResult {
  verified: boolean;
  rmseMeters: number | null;
  estimatedBoundsLonLatDeg: [number, number, number, number] | null;
  estimatedOrientationDeg: number | null;
  confidence: number;
  rejectionReason: string | null;
}

export interface ReferenceImageryRetriever {
  readonly name: string;
  retrieveCandidates(params: {
    datasetId: string;
    widthPx: number;
    heightPx: number;
    topK: number;
  }): Promise<ReferenceTileCandidate[]>;
}

export interface FeatureMatcher {
  readonly name: string;
  matchFeatures(params: {
    datasetId: string;
    candidate: ReferenceTileCandidate;
  }): Promise<FeatureMatchResult>;
}

export interface GeometricVerifier {
  readonly name: string;
  verifyRegistration(params: {
    datasetId: string;
    match: FeatureMatchResult;
  }): Promise<GeometricVerificationResult>;
}

export interface AiLocalizationPipeline {
  readonly retriever: ReferenceImageryRetriever;
  readonly matcher: FeatureMatcher;
  readonly verifier: GeometricVerifier;
  localizeDataset(datasetId: string): Promise<SpatialRegistrationMetadata | null>;
}

// ---------------------------------------------------------------------------
// Deterministic Spatial Registration Extractor (Zero Fake Coordinates)
// ---------------------------------------------------------------------------

export function isValidLonLatBounds(
  raw: unknown
): raw is [number, number, number, number] {
  if (!Array.isArray(raw) || raw.length !== 4) return false;
  const [w, s, e, n] = raw.map(Number);
  if (![w, s, e, n].every((v) => Number.isFinite(v))) return false;
  if (w < -180 || e > 180 || w >= e) return false;
  if (s < -90 || n > 90 || s >= n) return false;
  return true;
}

export function isBuiltInDemoDataset(
  dataset: Pick<DatasetSummaryResponse, "dataset_id" | "is_immutable">,
  analysis?: Pick<AnalysisSummaryItem, "is_demonstration"> | null
): boolean {
  if (dataset.dataset_id === "apollo17") return true;
  if (analysis?.is_demonstration) return true;
  return false;
}

export function extractSpatialRegistration(params: {
  dataset: DatasetSummaryResponse;
  metadata?: DatasetMetadataResponse | null;
  analysis?: AnalysisSummaryItem | null;
  orthomosaicLayer?: VisualizationLayerDescriptor | null;
  apiBaseUrl: string;
}): RegisteredDiscoveryRecord | null {
  const { dataset, metadata, analysis, orthomosaicLayer, apiBaseUrl } = params;

  // Never display default/demonstration Apollo regions as user discoveries
  if (isBuiltInDemoDataset(dataset, analysis)) {
    return null;
  }

  if (dataset.coordinate_system_mode !== "lunar_georeferenced") {
    return null;
  }

  let bounds: [number, number, number, number] | null = null;
  let source: SpatialRegistrationMetadata["source"] = "dataset_metadata";

  if (orthomosaicLayer && isValidLonLatBounds(orthomosaicLayer.bounds_lonlat_deg)) {
    bounds = orthomosaicLayer.bounds_lonlat_deg;
    source = "analysis_orthomosaic_layer";
  } else {
    const metaObj = metadata?.metadata as Record<string, unknown> | undefined;
    const rawMetaBounds = metaObj?.aoi_bounds_lonlat_deg;
    if (isValidLonLatBounds(rawMetaBounds)) {
      bounds = rawMetaBounds;
      source = "dataset_metadata";
    }
  }

  if (!bounds) {
    return null;
  }

  const [w, s, e, n] = bounds;
  const centerLonDeg = Number(((w + e) / 2).toFixed(6));
  const centerLatDeg = Number(((s + n) / 2).toFixed(6));
  const base = apiBaseUrl.replace(/\/+$/, "");

  const boundsProjectedM =
    orthomosaicLayer &&
    Array.isArray(orthomosaicLayer.bounds_projected_m) &&
    orthomosaicLayer.bounds_projected_m.length === 4
      ? (orthomosaicLayer.bounds_projected_m as [number, number, number, number])
      : null;

  return {
    id: analysis ? `disc_${analysis.analysis_id}` : `disc_${dataset.dataset_id}`,
    datasetId: dataset.dataset_id,
    datasetName: dataset.name,
    analysisId: analysis?.analysis_id ?? null,
    previewUrl: analysis
      ? `${base}/v1/analyses/${encodeURIComponent(analysis.analysis_id)}/layers/orthomosaic/preview`
      : null,
    registration: {
      crsId: orthomosaicLayer?.crs_id ?? dataset.crs_id ?? "IAU_2015:30100",
      projectionMode: "lunar_georeferenced",
      resolutionMPerPx:
        orthomosaicLayer?.native_resolution_m ?? dataset.gsd_m_per_px ?? null,
      widthPx: orthomosaicLayer?.width_px ?? dataset.width_px ?? 0,
      heightPx: orthomosaicLayer?.height_px ?? dataset.height_px ?? 0,
      boundsLonLatDeg: bounds,
      boundsProjectedM,
      orientationDeg: 0,
      centerLonDeg,
      centerLatDeg,
      footprintGeoJson: {
        type: "Polygon",
        coordinates: [
          [
            [w, s],
            [e, s],
            [e, n],
            [w, n],
            [w, s],
          ],
        ],
      },
      source,
      methodLabel: source === "analysis_orthomosaic_layer" ? "geotiff_orthomosaic" : "geotiff_metadata",
      confidence: 1.0,
    },
    registeredAtUtc: analysis?.updated_utc ?? dataset.created_utc ?? new Date().toISOString(),
    visible: true,
  };
}
