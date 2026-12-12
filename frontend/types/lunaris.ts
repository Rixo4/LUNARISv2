/**
 * Frozen Stage 04A-04F API & Scientific Data Transfer Types
 * Derived directly from docs/stage04/types.ts & docs/stage04/openapi.json.
 * NOTE: Stage 02 G1 & Stage 03 G2 gates remain NOT_PASSED.
 */

export type LunarCrsId = "IAU_2015:30100" | string;
export type CoordinateSystemMode = "lunar_georeferenced" | "image_local";
export type LayerType = "scientific_raster" | "rendered_overlay" | "vector" | "terrain_elevation" | "diagnostic";
export type AvailabilityStatus =
  | "AVAILABLE"
  | "AVAILABLE_WITH_LIMITATIONS"
  | "MISSING_REQUIRED_DATA"
  | "NOT_AVAILABLE"
  | "EXPERIMENTAL"
  | "INSUFFICIENT_EVIDENCE";
export type HazardClass = "LOW_MAPPED_HAZARD" | "CAUTION" | "HIGH_MAPPED_HAZARD" | "UNKNOWN";

export interface SubsystemReadiness {
  available: boolean;
  detail: string;
}

export interface ReadinessCacheMeta {
  cache_hit: boolean;
  checked_at_utc: string;
  cache_age_sec: number;
  ttl_sec: number;
  stale: boolean;
  last_probe_duration_ms: number;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  stage: string;
  g1_detector_passed?: boolean;
  g2_scientific_release_passed?: boolean;
}

export interface RootInfoResponse {
  service: string;
  version: string;
  stage: string;
  environment: string;
  docs_url: string;
  redoc_url: string;
  openapi_url: string;
  scientific_release_approved?: boolean;
}

export interface ReadinessResponse {
  ready: boolean;
  api_service: SubsystemReadiness;
  science_worker: SubsystemReadiness;
  geo_bridge: SubsystemReadiness;
  model_artifacts: SubsystemReadiness;
  scientific_data: SubsystemReadiness;
  persistence_and_storage: SubsystemReadiness;
  optional_redis_queue: SubsystemReadiness;
  g1_detector_passed?: boolean;
  g2_scientific_release_passed?: boolean;
  readiness_cache?: ReadinessCacheMeta | null;
  note?: string;
}

export interface ModelSummaryResponse {
  model_id: string;
  architecture: string;
  checkpoint_available: boolean;
  checkpoint_sha256: string | null;
  g1_status: string;
  scientifically_optimized: boolean;
  is_fallback: boolean;
  status_label: string;
  supported_inference_profiles: string[];
}

export interface ModelDetailResponse extends ModelSummaryResponse {
  validation_metrics: Record<string, unknown>;
  validation_methodology: string;
  calibration_available_profiles: string[];
  detectability_available_profiles: string[];
  limitations: string[];
}

export interface DatasetSummaryResponse {
  dataset_id: string;
  name: string;
  tier: string;
  coordinate_system_mode: CoordinateSystemMode | string;
  crs_id: string | null;
  width_px: number;
  height_px: number;
  gsd_m_per_px: number | null;
  imagery_sha256: string;
  has_dem: boolean;
  has_coverage_mask: boolean;
  is_immutable: boolean;
  created_utc: string;
}

export interface DatasetMetadataResponse extends DatasetSummaryResponse {
  planetary_body?: string;
  lunar_radius_m?: number;
  metadata: Record<string, unknown>;
  preview_available: boolean;
}

export interface DatasetUploadResponse {
  dataset: DatasetSummaryResponse;
  deduplicated: boolean;
  warnings: string[];
}

export interface HazardConfigurationInput {
  config_version?: string;
  mode?: "terrain_inclusive" | "boulder_only";
  cell_size_m?: number;
  window_width_m?: number;
  window_height_m?: number;
  min_valid_coverage_fraction?: number;
  diameter_metric?: "feret_max_m" | "equivalent_diameter_m";
  diameter_low_upper_m?: number;
  diameter_high_above_m?: number;
  density_low_upper_per_100m2?: number;
  density_high_above_per_100m2?: number;
  slope_low_upper_deg?: number;
  slope_high_above_deg?: number;
  clearance_min_low_m?: number | null;
  clearance_hard_high_m?: number | null;
  obstacle_buffer_m?: number;
  min_boulder_diameter_m?: number | null;
  min_confidence?: number | null;
  include_below_detectability_floor?: boolean;
  near_threshold_use_uncertainty?: boolean;
  mission_critical_diameter_m?: number;
  min_detectable_px?: number;
  require_g1_validated_detector?: boolean;
  async_if_rebuild_required?: boolean;
}

export interface MissionRequirementsInput {
  mission_id?: string;
  display_name?: string;
  min_hazardous_diameter_m?: number;
  max_acceptable_slope_deg?: number;
  min_observation_coverage_fraction?: number;
  require_clear_visibility?: boolean;
  min_required_recall?: number;
  require_terrain_products?: boolean;
  require_obstacle_height?: boolean;
  max_allowable_height_m?: number | null;
  required_vertical_clearance_m?: number | null;
  max_height_uncertainty_m?: number | null;
  max_acceptable_diameter_uncertainty_m?: number | null;
  require_g1_validated_detector?: boolean;
  is_illustrative_profile?: boolean;
}

export interface AnalysisCreateRequest {
  dataset_id?: string;
  model_id?: string;
  inference_profile?: "quick_scan" | "regional_scan" | "precision_scan";
  execution_mode?: "essential" | "scientific" | "research";
  reuse_cached_detections?: boolean;
  confidence_threshold?: number | null;
  hazard_configuration?: HazardConfigurationInput;
  mission_requirements?: MissionRequirementsInput;
  idempotency_key?: string | null;
  is_demonstration?: boolean;
}

export interface AnalysisAcceptedResponse {
  analysis_id: string;
  job_id: string;
  status: string;
  execution_mode: string;
  reuse_cached_detections: boolean;
  deduplicated?: boolean;
  status_url: string;
  job_url: string;
}

export interface AnalysisSummaryItem {
  analysis_id: string;
  dataset_id: string;
  model_id: string;
  inference_profile: string;
  execution_mode: string;
  execution_state: string;
  active_revision_id: string;
  hazard_version: number;
  latest_job_id: string | null;
  is_demonstration: boolean;
  created_utc: string;
  updated_utc: string;
}

export interface AnalysisDetailResponse extends AnalysisSummaryItem {
  manifest: Record<string, unknown> | null;
}

export interface AnalysisStatusResponse {
  analysis_id: string;
  execution_state: string;
  active_revision_id: string;
  hazard_version: number;
  latest_job_id: string | null;
  job_status: string | null;
  job_phase: string | null;
  progress_fraction: number | null;
  error: string | null;
}

export interface HazardAreaStat {
  cell_count: number;
  area_m2: number;
  pct_of_observed: number;
  pct_of_grid?: number;
}

export interface HazardSummaryResponse {
  analysis_id: string;
  revision_id: string;
  hazard_version: number;
  threshold_config: Record<string, unknown>;
  area_stats: Record<string, HazardAreaStat | number | unknown>;
  density_summary: Record<string, unknown>;
  unioned_mapped_rock_area_m2: number;
  unioned_mapped_rock_fraction: number;
  clearance_summary: Record<string, unknown>;
  safeguard_low_hazard_supported: boolean;
  preserved_classes?: string[];
  cache_hit?: boolean;
  ai_inference_reexecuted?: boolean;
  processing_duration_ms?: number;
  updated_layers?: Array<Record<string, unknown>>;
}

export interface HazardRecalculateResponse {
  mode: "synchronous_cached" | "async_evidence_rebuild";
  analysis_id: string;
  hazard_version: number;
  revision_id: string;
  job_id?: string | null;
  ai_inference_reexecuted?: boolean;
  hazard_summary?: HazardSummaryResponse | null;
}

export interface VisualizationLayerLegend {
  kind: "categorical" | "continuous" | "bitmask" | "vector" | "report";
  palette?: string;
  nodata_rgba?: number[];
  entries?: Array<{
    code?: number;
    label: string;
    color?: string;
    meaning?: string;
  }>;
  vmin?: number;
  vmax?: number;
  units?: string;
  stops?: Array<{ fraction: number; color: string; label?: string }>;
}

export interface VisualizationLayerDescriptor {
  layer_id: string;
  title: string;
  layer_type: LayerType;
  raster_kind: "continuous" | "categorical" | "bitmask" | "vector" | "report";
  availability_status: AvailabilityStatus;
  units: string;
  crs_id: LunarCrsId | null;
  coordinate_system_mode: CoordinateSystemMode;
  native_resolution_m: number | null;
  visualization_resolution_m: number | null;
  width_px: number;
  height_px: number;
  bounds_projected_m: [number, number, number, number];
  bounds_lonlat_deg: [number, number, number, number] | null;
  zoom_range: [number, number] | null;
  tile_scheme_id: string;
  artifact_version: string;
  nodata_value: number | null;
  cog_available: boolean;
  cog_artifact_id: string | null;
  legend: VisualizationLayerLegend & Record<string, unknown>;
  limitations: string[];
  provenance: Record<string, unknown>;
  urls: Record<string, string>;
}

export interface VisualizationLayerRegistryResponse {
  analysis_id: string;
  revision_id: string;
  hazard_version: number;
  crs_id: LunarCrsId | null;
  coordinate_system_mode: CoordinateSystemMode;
  tile_scheme_id: string;
  total_layers: number;
  layers: VisualizationLayerDescriptor[];
}

export interface PointInspectionResponse {
  analysis_id: string;
  layer_id: string;
  artifact_version: string;
  grid_cell: { row: number; col: number };
  imagery_pixel: { col: number; row: number };
  projected_m: [number, number] | null;
  lunar_lon_lat_deg: [number, number] | null;
  crs_id: string;
  focused_value: number | number[] | null;
  units: string;
  native_resolution_m: number | null;
  sampling_method: string;
  measurements: {
    hazard_classification: HazardClass;
    boulder_density_per_100m2: number | null;
    max_mapped_diameter_m: number | null;
    rock_abundance_fraction: number | null;
    mapped_clearance_m: number | null;
    obstacle_occupancy: boolean | null;
    elevation_m: number | null;
    slope_deg: number | null;
    coverage_valid: boolean;
    visibility_status: number | null;
    detectability_status: number | null;
    mission_compatibility: number | null;
  };
  unknown_reason_flags: string[];
  quality_flags: string[];
  caveat: string;
}

export interface TerrainMetadataResponse {
  analysis_id: string;
  available: boolean;
  lunar_reference_radius_m: number;
  vertical_datum?: string;
  crs_id: LunarCrsId | null;
  coordinate_system_mode?: CoordinateSystemMode;
  native_dem_dimensions_px?: [number, number];
  native_dem_resolution_m: number | null;
  bounds_projected_m?: [number, number, number, number];
  bounds_lonlat_deg?: [number, number, number, number] | null;
  elevation_bounds_m?: [number | null, number | null];
  max_slope_deg?: number | null;
  valid_terrain_fraction?: number | null;
  vertical_exaggeration_default?: number;
  resolves_individual_boulders: boolean;
  boulder_heights_fabricated?: boolean;
  limitations: string[];
}

export interface TerrainGridResponse {
  analysis_id: string;
  available: boolean;
  source_product?: string;
  stride: number;
  rows: number;
  cols: number;
  native_dem_resolution_m?: number | null;
  native_dem_dimensions_px?: [number, number];
  bounds_projected_m?: [number, number, number, number];
  bounds_lonlat_deg?: [number, number, number, number] | null;
  elevation_bounds_m?: [number | null, number | null];
  max_slope_deg?: number | null;
  valid_terrain_fraction?: number;
  elevation_grid_m: Array<Array<number | null>>;
  elevation_m?: Array<Array<number | null>>;
  lunar_reference_radius_m?: number;
  resolves_individual_boulders?: boolean;
  limitations?: string[];
}

export interface BoulderCatalogueRecord {
  boulder_id: string;
  source_image: string;
  model_id: string;
  checkpoint_sha256: string;
  profile_id: string;
  confidence_raw: number | null;
  confidence_calibrated: number | null;
  bbox_px: [number, number, number, number] | number[];
  polygon_px: Array<[number, number] | number[]>;
  pixel_centroid: [number, number] | number[];
  projected_centroid_m: [number, number] | null;
  lunar_lon_lat_deg: [number, number] | null;
  crs: Record<string, unknown> | null;
  gsd_m_per_px: number | null;
  pixel_area: number;
  area_m2: number | null;
  feret_max_px: number;
  feret_max_m: number | null;
  feret_min_px: number;
  feret_min_m: number | null;
  equivalent_diameter_px: number;
  equivalent_diameter_m: number | null;
  major_axis_m: number | null;
  minor_axis_m: number | null;
  aspect_ratio: number | null;
  perimeter_m: number | null;
  height_m: number | null;
  dem_elevation_m: number | null;
  dem_slope_deg: number | null;
  coverage_valid: boolean | null;
  uncertainty_flags: string[];
  detectability_note: string;
  provenance: Record<string, unknown>;
  polygon_projected_m: Array<[number, number]> | null;
  polygon_lunar_lon_lat_deg: Array<[number, number]> | null;
  uncertainty: Record<string, unknown>;
}

export interface BoulderDetailResponse {
  analysis_id: string;
  boulder_id: string;
  revision_id: string;
  verification_status?: string;
  verification_flags?: {
    accepted: boolean;
    uncertain: boolean;
    human_added: boolean;
    edited_polygon: boolean;
    human_verified_not_ground_truth: boolean;
  };
  record: BoulderCatalogueRecord | null;
  measurement_sensitivity?: Record<string, unknown> | null;
}

export interface SpatialBoulderFeature {
  type: "Feature";
  id: string;
  geometry: {
    type: "Polygon" | "Point";
    coordinates: unknown;
  } | null;
  properties: {
    boulder_id: string;
    geometry_precision?: string;
    confidence_raw?: number | null;
    confidence_calibrated?: number | null;
    equivalent_diameter_m?: number | null;
    feret_max_m?: number | null;
    area_m2?: number | null;
    authoritative_equivalent_diameter_m?: number | null;
    authoritative_feret_max_m?: number | null;
    authoritative_area_m2?: number | null;
    height_m?: number | null;
    height_lower_m?: number | null;
    height_upper_m?: number | null;
    height_method?: string | null;
    height_status?: string | null;
    shadow_length_m?: number | null;
    solar_incidence_deg?: number | null;
    solar_elevation_deg?: number | null;
    solar_azimuth_deg?: number | null;
    shadow_association_status?: string | null;
    height_rejection_reason?: string | null;
    pixel_centroid?: [number, number];
    projected_centroid_m?: [number, number] | null;
    lunar_lon_lat_deg?: [number, number] | null;
    polygon_px?: Array<[number, number]>;
    review_status?: string;
    uncertainty_flags?: string[];
  };
}

export interface BoulderSpatialResponse {
  type?: "FeatureCollection" | "LunarFeatureCollection";
  planetary_body?: string;
  rfc7946_earth_geojson?: boolean;
  analysis_id?: string;
  revision_id?: string;
  coordinate_system_mode?: CoordinateSystemMode;
  crs_id?: string | null;
  crs?: Record<string, unknown>;
  total_matched: number;
  returned_count?: number;
  limit?: number;
  offset?: number;
  geometry_mode: "full" | "centroid" | "simplified";
  features?: SpatialBoulderFeature[];
  feature_collection?: {
    type: "FeatureCollection";
    features: SpatialBoulderFeature[];
    crs?: Record<string, unknown>;
  };
}

export interface MissionAssessResponse {
  analysis_id: string;
  revision_id: string;
  mission_compatibility: Record<string, unknown>;
  processing_duration_ms: number;
}

export interface JobStatusResponse {
  job_id: string;
  analysis_id: string;
  job_type: string;
  queue_backend: string;
  status: string;
  phase: string;
  progress_fraction: number;
  attempts: number;
  max_retries: number;
  cancel_requested: boolean;
  heartbeat_utc: string | null;
  created_utc: string;
  updated_utc: string;
  error: string | null;
  result: Record<string, unknown> | null;
}

export interface JobEventItem {
  seq: number;
  job_id: string;
  phase: string;
  status: string;
  progress_fraction: number;
  message: string;
  timestamp_utc: string;
}

export interface JobCancelResponse {
  job_id: string;
  analysis_id: string;
  status: string;
  cancel_requested: boolean;
  message: string;
}

export interface ModelCapabilitiesResponse {
  model_id: string;
  checkpoint_available: boolean;
  checkpoint_sha256: string | null;
  g1_status: string;
  profiles: Record<string, unknown>;
  limitations: string[];
}

export type ReviewActionLiteral =
  | "accept_detection"
  | "reject_false_positive"
  | "add_missed_boulder"
  | "edit_polygon"
  | "mark_uncertain"
  | "mark_unusable_area"
  | "add_note";

export interface ReviewActionSchema {
  action: ReviewActionLiteral;
  target_boulder_id?: string | null;
  polygon_px?: Array<[number, number]> | null;
  unusable_polygon_px?: Array<[number, number]> | null;
  reason: string;
  notes?: string;
}

export interface ReviewSubmissionRequest {
  expected_parent_revision_id: string;
  summary_reason?: string;
  actions: ReviewActionSchema[];
  is_demonstration_only?: boolean;
  client_reviewer_label?: string | null;
}

export interface RevisionRestoreRequest {
  expected_parent_revision_id: string;
  reason?: string;
  is_demonstration_only?: boolean;
}

export interface ReviewRevisionAcceptedResponse {
  analysis_id: string;
  job_id: string;
  previous_revision_id: string;
  target_status: string;
  actor_identity: Record<string, unknown>;
}

export interface RevisionSummaryResponse {
  revision_id: string;
  parent_revision_id: string | null;
  revision_number: number;
  created_utc: string;
  reviewer_id: string;
  summary_reason: string;
  active_boulder_count: number;
  accepted_count: number;
  rejected_count: number;
  uncertain_count: number;
  human_added_count: number;
  edited_count: number;
  unusable_area_count: number;
  note_count: number;
  catalogue_digest: string;
  baseline_ai_digest: string;
  is_demonstration_only: boolean;
  human_verified_not_ground_truth: boolean;
  actions: Array<Record<string, unknown>>;
}

export interface ArtifactMetadataResponse {
  artifact_id: string;
  analysis_id: string;
  revision_id: string;
  hazard_version: number;
  kind: string;
  relative_name: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  download_url: string;
  created_utc: string;
}

export interface ExportCreateRequest {
  create_zip?: boolean;
  include_visualizations?: boolean;
  include_mission_intelligence?: boolean;
}

export interface ExportListResponse {
  analysis_id: string;
  zip_available: boolean;
  latest_zip: ArtifactMetadataResponse | null;
  export_artifact_count: number;
  artifacts: ArtifactMetadataResponse[];
}

export interface ExportJobAcceptedResponse {
  analysis_id: string;
  job_id: string;
  status: string;
}

export interface EvidenceDashboardResponse {
  analysis_id: string | null;
  execution_mode: string | null;
  source_evidence?: Record<string, unknown>;
  ai_evidence?: Record<string, unknown>;
  physical_evidence?: Record<string, unknown>;
  hazard_evidence?: Record<string, unknown>;
  advanced_scientific_evidence?: Record<string, unknown>;
  mission_evidence?: Record<string, unknown>;
  gate_statuses?: Record<string, unknown>;
  combined_accuracy_or_safety_pct?: null;
  scientific_disclaimer?: string;
  [key: string]: unknown;
}

export type NavigatorMissionMode = "LANDING" | "FOOTPRINT" | "ROVER" | "SIMULATION" | "COMPARE";

export interface LandingFootSpec {
  foot_id: string;
  offset_x_m: number;
  offset_y_m: number;
  shape: "circle" | "rectangle";
  radius_m: number;
  width_m: number;
  length_m: number;
}

export interface BuiltinMissionProfile {
  profile_id: string;
  display_name: string;
  mission_kind: "lander" | "rover";
  profile_version: string;
  body_shape?: "rectangle" | "circle" | "polygon";
  body_width_m?: number;
  body_length_m?: number;
  landing_feet?: LandingFootSpec[];
  horizontal_clearance_margin_m?: number;
  rover_width_m?: number;
  rover_length_m?: number;
  horizontal_clearance_m?: number;
  max_slope_deg: number;
  max_roughness_m: number | null;
  min_hazardous_obstacle_m: number;
  min_observation_coverage_fraction?: number;
  unknown_terrain_policy?: "BLOCKED" | "PENALIZED_EXPLORATORY";
  position_sigma_m?: number;
  orientation_sigma_deg?: number;
  is_illustrative_profile: boolean;
  disclaimer: string;
}

export interface LandingOptimizeRequestPayload {
  profile_id?: string | null;
  custom_profile?: Record<string, unknown> | null;
  search_settings?: {
    position_step_m?: number;
    orientation_step_deg?: number;
    refinement_position_step_m?: number;
    refinement_orientation_step_deg?: number;
    top_k?: number;
    min_separation_m?: number;
    max_exact_checks?: number;
  };
  screening_mode: "strict_scientific" | "exploratory_mapped_only";
  force_recompute?: boolean;
}

export interface TerrainSampleStats {
  terrain_available: boolean;
  elevation_min_m: number | null;
  elevation_max_m: number | null;
  elevation_range_m: number | null;
  slope_mean_deg: number | null;
  slope_max_deg: number | null;
  roughness_max_m: number | null;
  valid_terrain_fraction: number;
  dem_native_gsd_m: number | null;
  sampling_baseline_note: string;
}

export interface CandidateConstraintEvaluation {
  candidate_id: string;
  x_m: number;
  y_m: number;
  theta_deg: number;
  feasible: boolean;
  reason_codes: string[];
  nearest_obstacle_id: string | null;
  nominal_clearance_m: number;
  buffered_clearance_m: number;
  footprint_area_m2: number;
  buffered_area_m2: number;
  mapped_obstacle_intersection_m2: number;
  mapped_obstacle_exposure_fraction: number;
  foot_intersections: string[];
  outside_observed_area_m2: number;
  observed_coverage_fraction: number;
  unknown_intersection_m2: number;
  unknown_exposure_fraction: number;
  terrain_stats: TerrainSampleStats;
  boundary_contact_violation: boolean;
  constraint_checks: Record<string, boolean>;
}

export interface LandingCandidateRecord {
  rank: number | null;
  candidate_id: string;
  screening_classification:
    | "DETERMINISTIC_CANDIDATE_SCREENING"
    | "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY";
  ranking_method: string;
  evaluation: CandidateConstraintEvaluation;
  body_polygon_projected_m: Array<[number, number]>;
  body_polygon_px: Array<[number, number]>;
  body_polygon_lunar_lon_lat_deg: Array<[number, number]> | null;
  foot_polygons_projected_m: Array<Array<[number, number]>>;
  foot_polygons_px: Array<Array<[number, number]>>;
  buffered_polygon_projected_m: Array<[number, number]>;
  buffered_polygon_px: Array<[number, number]>;
  center_px: [number, number];
  center_lunar_lon_lat_deg: [number, number] | null;
  explanation: string;
  limitations: string[];
}

export interface BaselineComparisonRecord {
  method_id: "fixed_threshold" | "centre_point" | "lunaris_exact_footprint";
  method_label: string;
  candidate_centers_considered: number;
  method_accepted_positions: number;
  exact_feasible_verified: number;
  false_acceptance_count: number;
  retained_candidate_fraction: number;
  best_pose_nominal_clearance_m: number | null;
  best_pose_obstacle_intersection_m2: number | null;
  best_pose_unknown_fraction: number | null;
  best_pose_reason_codes: string[];
  representative_pose_xy_theta: [number, number, number] | null;
  representative_pose_px: [number, number] | null;
  notes: string[];
}

export interface LandingGateAssessment {
  outcome_status:
    | "SUPPORTED"
    | "LIMITED_SCREENING_ONLY"
    | "INSUFFICIENT_EVIDENCE"
    | "UNSUPPORTED"
    | "NO_FEASIBLE_CANDIDATE";
  full_suitability_supported: boolean;
  exploratory_screening_permitted: boolean;
  blocking_reasons: string[];
  scientific_limitations: string[];
  recommended_actions: string[];
  nominal_obstacle_px: number | null;
  applicable_empirical_recall: number | null;
  g1_validated: boolean;
  height_evidence_available: boolean;
  terrain_evidence_available: boolean;
}

export interface LandingOptimizationResult {
  result_id: string;
  analysis_id: string | null;
  revision_id: string;
  hazard_version: number;
  mission_cache_key: string;
  cache_hit: boolean;
  ai_inference_reexecuted: boolean;
  profile: Record<string, unknown>;
  screening_mode: "strict_scientific" | "exploratory_mapped_only";
  outcome_status: LandingGateAssessment["outcome_status"];
  gate_assessment: LandingGateAssessment;
  candidates: LandingCandidateRecord[];
  exploratory_candidates: LandingCandidateRecord[];
  baselines: BaselineComparisonRecord[];
  search_diagnostics: Record<string, unknown>;
  coordinate_system_mode: CoordinateSystemMode;
  crs_id: LunarCrsId | null;
  provenance: Record<string, unknown>;
  scientific_limitations: string[];
  is_flight_certified: boolean;
  created_utc: string;
  result_sha256?: string;
  stale?: boolean;
  staleness?: MissionStalenessInfo;
}

export interface RoverRouteRequestPayload {
  profile_id?: string | null;
  custom_profile?: Record<string, unknown> | null;
  start: { x_m?: number; y_m?: number; px?: number; py?: number; lon_deg?: number; lat_deg?: number };
  destination: { x_m?: number; y_m?: number; px?: number; py?: number; lon_deg?: number; lat_deg?: number };
  allow_exploratory_mapped_only?: boolean;
  force_recompute?: boolean;
}

export interface RoverRouteSegmentCheck {
  segment_index: number;
  start_xy_m: [number, number];
  end_xy_m: [number, number];
  length_m: number;
  intersects_inflated_obstacle: boolean;
  intersects_unknown: boolean;
  outside_observed_region: boolean;
  max_slope_deg: number | null;
  missing_terrain_fraction: number;
  valid: boolean;
  reason_codes: string[];
}

export interface RoverRouteResult {
  result_id: string;
  analysis_id: string | null;
  revision_id: string;
  hazard_version: number;
  mission_cache_key: string;
  cache_hit: boolean;
  ai_inference_reexecuted: boolean;
  status: "FEASIBLE_UNDER_MAPPED_CONSTRAINTS" | "EVIDENCE_LIMITED" | "UNSUPPORTED" | "UNAVAILABLE";
  feasible: boolean;
  rover_profile: Record<string, unknown>;
  start_xy_m: [number, number];
  end_xy_m: [number, number];
  start_px: [number, number];
  end_px: [number, number];
  start_lon_lat_deg: [number, number] | null;
  end_lon_lat_deg: [number, number] | null;
  waypoints_projected_m: Array<[number, number]>;
  waypoints_px: Array<[number, number]>;
  waypoints_lon_lat_deg: Array<[number, number]> | null;
  elevation_profile_m: Array<number | null>;
  route_length_m: number | null;
  straight_line_distance_m: number;
  total_route_cost: number | null;
  min_mapped_obstacle_clearance_m: number | null;
  slope_mean_deg: number | null;
  slope_max_deg: number | null;
  roughness_max_m: number | null;
  unknown_exposure_fraction: number | null;
  observed_coverage_fraction: number;
  expanded_grid_nodes: number;
  segment_checks: RoverRouteSegmentCheck[];
  reason_codes: string[];
  explanation: string;
  scientific_limitations: string[];
  diagnostics: Record<string, unknown>;
  coordinate_system_mode: CoordinateSystemMode;
  crs_id: LunarCrsId | null;
  traversability_grid_meta: Record<string, unknown>;
  provenance: Record<string, unknown>;
  is_traversability_guaranteed: boolean;
  created_utc: string;
  result_sha256?: string;
  stale?: boolean;
  staleness?: MissionStalenessInfo;
}

export interface MissionJobAcceptedResponse {
  analysis_id: string;
  job_id: string;
  mission_kind: "LANDING" | "ROVER" | "SIMULATION" | "COMPARISON";
  status: string;
  job_url: string;
  results_url: string;
}

export interface MissionResultsListResponse<T> {
  analysis_id: string;
  mission_kind?: "LANDING" | "ROVER";
  result_kind?: "SIMULATION" | "COMPARISON";
  active_revision_id?: string;
  active_hazard_version?: number;
  count: number;
  results: Array<{
    result_id: string;
    profile_id: string;
    status: string;
    result_sha256: string;
    created_utc: string;
    revision_id?: string | null;
    hazard_version?: number | null;
    stale?: boolean;
    staleness?: MissionStalenessInfo;
    summary: Record<string, unknown>;
  }>;
  latest: T | null;
}

// ---- Stage 06D & 06E Simulation & Comparison Types ----

export interface TouchdownDistributionSpec {
  distribution_id: string;
  mean_x_m: number;
  mean_y_m: number;
  sigma_x_m: number;
  sigma_y_m: number;
  rho_xy: number;
  orientation_sigma_deg: number;
  nominal_orientation_deg: number;
  seed: number;
  sampling_method: "monte_carlo" | "sobol";
  sample_count: number;
  sobol_scramble_replicates: number;
  covariance_matrix_m2?: number[][];
  assumption_disclaimer?: string;
}

export interface WilsonInterval {
  estimate: number;
  lower: number;
  upper: number;
  confidence_level: number;
  event_count: number;
  sample_count: number;
  method: string;
  scope_note: string;
}

export interface SobolScrambleVariability {
  replicate_count: number;
  sample_count_per_replicate: number;
  mean_estimate: number;
  std_dev: number;
  min_estimate: number;
  max_estimate: number;
  note: string;
}

export interface ClearanceQuantiles {
  min_m: number;
  p05_m: number;
  median_m: number;
  p95_m: number;
  max_m: number;
  collision_frequency: number;
  definition: string;
  zero_clearance_note: string;
}

export interface ExposureMetricsSummary {
  sample_count: number;
  h_count: number;
  u_count: number;
  h_only_count: number;
  u_only_count: number;
  h_and_u_count: number;
  neither_count: number;
  h_or_u_count: number;
  p_h: number;
  p_u: number;
  p_h_and_u: number;
  p_h_or_u: number;
  p_h_given_u?: number | null;
  complement_neither_fraction: number;
  complement_label: string;
  slope_violation_count: number;
  roughness_violation_count: number;
  cause_counts: Record<string, number>;
  intervals_applicable: boolean;
  intervals: Record<string, WilsonInterval> | null;
  sobol_variability: Record<string, SobolScrambleVariability> | null;
  clearance_quantiles: ClearanceQuantiles;
}

export interface TouchdownSamplePoint {
  sample_index: number;
  dx_m: number;
  dy_m: number;
  dtheta_deg: number;
  x_m: number;
  y_m: number;
  theta_deg: number;
  px: [number, number] | null;
  event_h: boolean;
  event_u: boolean;
  event_category: "NEITHER" | "H_ONLY" | "U_ONLY" | "BOTH";
  nominal_clearance_m: number;
  cause_flags: string[];
}

export interface DispersionContourRecord {
  contour_id: string;
  label: string;
  scale_factor: number;
  semi_major_m: number;
  semi_minor_m: number;
  orientation_deg: number;
  center_projected_m: [number, number];
  ring_projected_m: Array<[number, number]>;
  ring_px: Array<[number, number]>;
  contour_disclaimer: string;
}

export interface CandidateSimulationRecord {
  candidate_id: string;
  risk_rank: number | null;
  pareto_optimal: boolean;
  screening_classification: string;
  x_m: number;
  y_m: number;
  theta_deg: number;
  center_px: [number, number];
  center_lunar_lon_lat_deg: [number, number] | null;
  body_polygon_px: Array<[number, number]>;
  foot_polygons_px: Array<Array<[number, number]>>;
  buffered_polygon_px: Array<[number, number]>;
  nominal_evaluation: CandidateConstraintEvaluation;
  exposure: ExposureMetricsSummary;
  dispersion_contours: DispersionContourRecord[];
  full_sample_count: number;
  rendered_sample_count: number;
  rendered_samples: TouchdownSamplePoint[];
  convergence_trace: Array<Record<string, unknown>>;
  explanation: string;
}

export interface TouchdownSimulationResult {
  result_id: string;
  analysis_id: string | null;
  revision_id: string;
  hazard_version: number;
  simulation_cache_key: string;
  cache_hit: boolean;
  ai_inference_reexecuted: boolean;
  profile: Record<string, unknown>;
  distribution: TouchdownDistributionSpec;
  stage_mode: "screening" | "finalist" | "two_stage";
  screening_sample_count: number;
  finalist_sample_count: number;
  sample_metadata: Record<string, unknown>;
  finalist_sample_metadata: Record<string, unknown> | null;
  screening_mode: "strict_scientific" | "exploratory_mapped_only";
  outcome_status: string;
  gate_assessment: LandingGateAssessment;
  candidates: CandidateSimulationRecord[];
  exploratory_candidates: CandidateSimulationRecord[];
  pareto_frontier_ids: string[];
  sensitivity_runs: Array<Record<string, unknown>>;
  runtime_ms: number;
  diagnostics: Record<string, unknown>;
  scientific_limitations: string[];
  is_flight_certified: boolean;
  created_utc: string;
  result_sha256?: string;
  stale?: boolean;
  staleness?: MissionStalenessInfo;
}

export interface SimulationRunRequestPayload {
  profile_id?: string | null;
  custom_profile?: Record<string, unknown> | null;
  distribution: Partial<TouchdownDistributionSpec>;
  stage_mode: "screening" | "finalist" | "two_stage";
  screening_mode: "strict_scientific" | "exploratory_mapped_only";
  screening_sample_count?: number;
  finalist_sample_count?: number;
  search_settings?: LandingOptimizeRequestPayload["search_settings"];
  custom_poses_xy_theta?: number[][] | null;
  include_sensitivity?: boolean;
  force_recompute?: boolean;
}

export interface MissionScenarioRecord {
  scenario_id: string;
  label: string;
  dataset_id: string | null;
  analysis_id: string | null;
  revision_id: string;
  hazard_version: number;
  scenario_digest: string;
  parent_scenario_id: string | null;
  profile: Record<string, unknown>;
  distribution: Record<string, unknown>;
  screening_mode: string;
  stage_mode: string;
  notes: string;
  scientific_limitations: string[];
  created_utc: string;
}

export interface MissionScenarioCreatePayload {
  label: string;
  profile_id?: string | null;
  custom_profile?: Record<string, unknown> | null;
  distribution: Partial<TouchdownDistributionSpec>;
  search_settings?: LandingOptimizeRequestPayload["search_settings"];
  screening_mode: "strict_scientific" | "exploratory_mapped_only";
  stage_mode: "screening" | "finalist" | "two_stage";
  parent_scenario_id?: string | null;
  notes?: string;
}

export interface BaselineMethodOutcome {
  method_id: string;
  method_label: string;
  candidate_domain_size: number;
  positions_examined: number;
  poses_examined: number;
  nominal_accepted_positions: number;
  nominal_retained_fraction: number;
  retained_area_m2: number | null;
  abstained: boolean;
  abstention_reason: string | null;
  selected_pose_xy_theta: [number, number, number] | null;
  selected_pose_px: [number, number] | null;
  exact_nominal_violation: boolean | null;
  false_acceptance_against_mapped: number;
  independent_false_low_hazard_rate: number | null;
  independent_reference_note: string;
  p_h: number | null;
  p_u: number | null;
  p_h_or_u: number | null;
  p_h_and_u: number | null;
  exposure_summary: ExposureMetricsSummary | null;
  search_runtime_ms: number;
  method_disclosures: string[];
}

export interface MissionComparisonResult {
  result_id: string;
  comparison_kind: "paired_baselines" | "multi_scenario";
  analysis_id: string;
  revision_id: string;
  comparison_cache_key: string;
  cache_hit: boolean;
  ai_inference_reexecuted: boolean;
  evidence_compatible?: boolean;
  compatibility_warnings?: string[];
  baseline_outcomes?: BaselineMethodOutcome[];
  scenario_entries?: Array<Record<string, unknown>>;
  paired_differences: Array<Record<string, unknown>>;
  scientific_limitations: string[];
  runtime_ms: number;
  created_utc: string;
  result_sha256?: string;
  stale?: boolean;
  staleness?: MissionStalenessInfo;
}

export interface MissionComparisonRequestPayload {
  comparison_kind: "paired_baselines" | "multi_scenario";
  profile_id?: string | null;
  custom_profile?: Record<string, unknown> | null;
  distribution?: Partial<TouchdownDistributionSpec>;
  search_settings?: LandingOptimizeRequestPayload["search_settings"];
  scenario_ids?: string[] | null;
  sample_count?: number;
  sampling_method?: "monte_carlo" | "sobol";
  seed?: number;
  force_recompute?: boolean;
}

export interface MissionStalenessInfo {
  stale: boolean;
  reasons: string[];
  result_revision_id?: string;
  active_revision_id?: string;
  result_hazard_version?: number | null;
  active_hazard_version?: number;
}

export interface AdvancedCapabilityEntry {
  capability_id: string;
  display_name: string;
  implementation_status: string;
  validation_status: string;
  required_inputs: string[];
  available_inputs: string[];
  missing_inputs: string[];
  supported_operations: string[];
  scientific_limitations: string[];
  reason: string;
  is_operational_for_apollo17: boolean;
}

export interface MissionCapabilitiesResponse {
  analysis_id: string;
  revision_id: string;
  capabilities: {
    stage: string;
    operational_count: number;
    total_count: number;
    entries: Record<string, AdvancedCapabilityEntry>;
    stereo_stack_probe: Record<string, unknown>;
  };
  residual_population: Record<string, unknown>;
  gate_audit: Record<string, unknown>;
}

export interface HeightClearanceCheckResult {
  status: string;
  underbody_clearance_m: number;
  vertical_clearance_verified: boolean;
  conservative_2d_preserved: boolean;
  geometry_or_solar_verified: boolean;
  terrain_compatible: boolean;
  checked_count: number;
  counts: Record<string, number>;
  scientific_limitations: string[];
  reason: string;
  is_synthetic: boolean;
}

export interface MissionReportBundle {
  analysis_id: string;
  report_json: {
    provenance: Record<string, unknown>;
    [k: string]: unknown;
  };
  report_markdown: string;
}

export interface HazardReportSection {
  id: string;
  number: number;
  title: string;
  paragraphs: string[];
  bullets?: string[];
  table?: {
    headers: string[];
    rows: string[][];
  };
}

export interface HazardReportBundle {
  analysis_id: string;
  report_sha256: string | null;
  report_json: {
    report_type: string;
    schema_version: string;
    is_flight_certified: boolean;
    scientific_gates_passed: boolean;
    combined_safety_score: null;
    provenance: Record<string, unknown>;
    sections: HazardReportSection[];
  };
  report_markdown: string;
}
