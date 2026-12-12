// GENERATED FROM LUNARIS V3.1 OpenAPI Schema (Stage 04A-04F) — DO NOT EDIT MANUALLY
// NOTE: Stage 02 G1 and Stage 03 G2 gates remain NOT_PASSED; do not present as certified safety scores.

export type LunarCrsId = "IAU_2015:30100" | string;
export type CoordinateSystemMode = "lunar_georeferenced" | "image_local";
export type LayerType = "scientific_raster" | "rendered_overlay" | "vector" | "terrain_elevation" | "diagnostic";
export type AvailabilityStatus = "AVAILABLE" | "AVAILABLE_WITH_LIMITATIONS" | "MISSING_REQUIRED_DATA" | "NOT_AVAILABLE" | "EXPERIMENTAL" | "INSUFFICIENT_EVIDENCE";
export type HazardClass = "LOW_MAPPED_HAZARD" | "CAUTION" | "HIGH_MAPPED_HAZARD" | "UNKNOWN";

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

export interface AnalysisCreateRequest {
  dataset_id?: string;
  model_id?: string;
  inference_profile?: "quick_scan" | "regional_scan" | "precision_scan";
  execution_mode?: "essential" | "scientific" | "research";
  reuse_cached_detections?: boolean;
  confidence_threshold?: number | null;
  hazard_configuration?: HazardConfigurationInput | Record<string, unknown>;
  mission_requirements?: MissionRequirementsInput | Record<string, unknown>;
  idempotency_key?: string | null;
  is_demonstration?: boolean;
}

export interface AnalysisDetailResponse {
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

export interface Body_upload_dataset_v1_datasets_upload_post {
  file: string;
  dataset_name?: string | null;
  assumed_gsd_m_per_px?: number | null;
  project_id?: string | null;
}

export interface BoulderListResponse {
  analysis_id: string;
  revision_id: string;
  total_filtered: number;
  limit: number;
  offset: number;
  records: Array<Record<string, unknown>>;
}

export interface CoordinatePointInput {
  x_m?: number | null;
  y_m?: number | null;
  px?: number | null;
  py?: number | null;
  lon_deg?: number | null;
  lat_deg?: number | null;
}

export interface DatasetMetadataResponse {
  dataset_id: string;
  name: string;
  tier: string;
  coordinate_system_mode: string;
  crs_id: string | null;
  width_px: number;
  height_px: number;
  gsd_m_per_px: number | null;
  imagery_sha256: string;
  has_dem: boolean;
  has_coverage_mask: boolean;
  is_immutable: boolean;
  created_utc: string;
  planetary_body?: string;
  lunar_radius_m?: number;
  metadata: Record<string, unknown>;
  preview_available: boolean;
}

export interface DatasetSummaryResponse {
  dataset_id: string;
  name: string;
  tier: string;
  coordinate_system_mode: string;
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

export interface DatasetUploadResponse {
  dataset: DatasetSummaryResponse;
  deduplicated: boolean;
  warnings: Array<string>;
}

export interface ExportCreateRequest {
  create_zip?: boolean;
  include_visualizations?: boolean;
  include_mission_intelligence?: boolean;
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>;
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

export interface HazardRecalculateResponse {
  mode: "synchronous_cached" | "async_evidence_rebuild";
  analysis_id: string;
  hazard_version: number;
  revision_id: string;
  job_id?: string | null;
  ai_inference_reexecuted?: boolean;
  hazard_summary?: HazardSummaryResponse | null;
}

export interface HazardSummaryResponse {
  analysis_id: string;
  revision_id: string;
  hazard_version: number;
  threshold_config: Record<string, unknown>;
  area_stats: Record<string, unknown>;
  density_summary: Record<string, unknown>;
  unioned_mapped_rock_area_m2: number;
  unioned_mapped_rock_fraction: number;
  clearance_summary: Record<string, unknown>;
  safeguard_low_hazard_supported: boolean;
  preserved_classes?: Array<string>;
  cache_hit?: boolean;
  ai_inference_reexecuted?: boolean;
  processing_duration_ms?: number;
  updated_layers?: Array<Record<string, unknown>>;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  stage: string;
  g1_detector_passed?: boolean;
  g2_scientific_release_passed?: boolean;
}

export interface HeightClearanceCheckRequest {
  underbody_clearance_m?: number;
  use_synthetic_fixture?: boolean;
}

export interface JobCancelResponse {
  job_id: string;
  analysis_id: string;
  status: string;
  cancel_requested: boolean;
  message: string;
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

export interface LandingFootInput {
  foot_id: string;
  offset_x_m: number;
  offset_y_m: number;
  shape?: "circle" | "rectangle";
  radius_m?: number;
  width_m?: number;
  length_m?: number;
}

export interface LandingOptimizeRequest {
  profile_id?: string | null;
  custom_profile?: SpacecraftProfileInput | null;
  search_settings?: LandingSearchSettingsInput;
  screening_mode?: "strict_scientific" | "exploratory_mapped_only";
  force_recompute?: boolean;
}

export interface LandingSearchSettingsInput {
  position_step_m?: number;
  orientation_step_deg?: number;
  refinement_position_step_m?: number;
  refinement_orientation_step_deg?: number;
  top_k?: number;
  min_separation_m?: number;
  max_exact_checks?: number;
}

export interface MissionAssessResponse {
  analysis_id: string;
  revision_id: string;
  mission_compatibility: Record<string, unknown>;
  processing_duration_ms: number;
}

export interface MissionComparisonRequest {
  comparison_kind?: "paired_baselines" | "multi_scenario";
  profile_id?: string | null;
  custom_profile?: SpacecraftProfileInput | null;
  distribution?: TouchdownDistributionInput;
  search_settings?: LandingSearchSettingsInput;
  scenario_ids?: Array<string> | null;
  sample_count?: number;
  sampling_method?: "monte_carlo" | "sobol";
  seed?: number;
  force_recompute?: boolean;
}

export interface MissionJobAcceptedResponse {
  analysis_id: string;
  job_id: string;
  mission_kind: "LANDING" | "ROVER" | "SIMULATION" | "COMPARISON";
  status: string;
  job_url: string;
  results_url: string;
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

export interface MissionScenarioCreateRequest {
  label: string;
  profile_id?: string | null;
  custom_profile?: SpacecraftProfileInput | null;
  distribution?: TouchdownDistributionInput;
  search_settings?: LandingSearchSettingsInput;
  screening_mode?: "strict_scientific" | "exploratory_mapped_only";
  stage_mode?: "screening" | "finalist" | "two_stage";
  parent_scenario_id?: string | null;
  notes?: string;
}

export interface ModelCapabilitiesResponse {
  model_id: string;
  checkpoint_available: boolean;
  checkpoint_sha256: string | null;
  g1_status: string;
  profiles: Record<string, unknown>;
  limitations: Array<string>;
}

export interface ModelDetailResponse {
  model_id: string;
  architecture: string;
  checkpoint_available: boolean;
  checkpoint_sha256: string | null;
  g1_status: string;
  scientifically_optimized: boolean;
  is_fallback: boolean;
  status_label: string;
  supported_inference_profiles: Array<string>;
  validation_metrics: Record<string, unknown>;
  validation_methodology: string;
  calibration_available_profiles: Array<string>;
  detectability_available_profiles: Array<string>;
  limitations: Array<string>;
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
  supported_inference_profiles: Array<string>;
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
  readiness_cache?: Record<string, unknown> | null;
  note?: string;
}

export interface ReviewActionSchema {
  action: "accept_detection" | "reject_false_positive" | "add_missed_boulder" | "edit_polygon" | "mark_uncertain" | "mark_unusable_area" | "add_note";
  target_boulder_id?: string | null;
  polygon_px?: Array<Array<number>> | null;
  unusable_polygon_px?: Array<Array<number>> | null;
  reason: string;
  notes?: string;
}

export interface ReviewRevisionAcceptedResponse {
  analysis_id: string;
  job_id: string;
  previous_revision_id: string;
  target_status: string;
  actor_identity: Record<string, unknown>;
}

export interface ReviewSubmissionRequest {
  expected_parent_revision_id: string;
  summary_reason?: string;
  actions: Array<ReviewActionSchema>;
  is_demonstration_only?: boolean;
  client_reviewer_label?: string | null;
}

export interface RevisionRestoreRequest {
  expected_parent_revision_id: string;
  reason?: string;
  is_demonstration_only?: boolean;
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

export interface RoverProfileInput {
  profile_id?: string;
  display_name?: string;
  rover_width_m?: number;
  rover_length_m?: number;
  horizontal_clearance_m?: number;
  min_hazardous_obstacle_m?: number;
  max_slope_deg?: number;
  max_roughness_m?: number | null;
  require_terrain_evidence?: boolean;
  require_g1_validated_detector?: boolean;
  unknown_terrain_policy?: "BLOCKED" | "PENALIZED_EXPLORATORY";
  connectivity?: 4 | 8;
  slope_penalty_weight?: number;
  roughness_penalty_weight?: number;
  obstacle_proximity_penalty_weight?: number;
  allow_segment_smoothing?: boolean;
}

export interface RoverRouteRequest {
  profile_id?: string | null;
  custom_profile?: RoverProfileInput | null;
  start: CoordinatePointInput;
  destination: CoordinatePointInput;
  allow_exploratory_mapped_only?: boolean;
  force_recompute?: boolean;
}

export interface ScenarioDuplicateRequest {
  label: string;
  profile_id?: string | null;
  custom_profile?: SpacecraftProfileInput | null;
  distribution?: TouchdownDistributionInput | null;
  search_settings?: LandingSearchSettingsInput | null;
  screening_mode?: "strict_scientific" | "exploratory_mapped_only" | null;
  stage_mode?: "screening" | "finalist" | "two_stage" | null;
  notes?: string;
}

export interface SimulationRunRequest {
  profile_id?: string | null;
  custom_profile?: SpacecraftProfileInput | null;
  distribution?: TouchdownDistributionInput;
  stage_mode?: "screening" | "finalist" | "two_stage";
  screening_mode?: "strict_scientific" | "exploratory_mapped_only";
  screening_sample_count?: number | null;
  finalist_sample_count?: number | null;
  search_settings?: LandingSearchSettingsInput;
  custom_poses_xy_theta?: Array<Array<number>> | null;
  include_sensitivity?: boolean;
  force_recompute?: boolean;
}

export interface SpacecraftProfileInput {
  profile_id?: string;
  display_name?: string;
  body_shape?: "rectangle" | "circle" | "polygon";
  body_width_m?: number;
  body_length_m?: number;
  body_polygon_local_m?: Array<Array<number>> | null;
  landing_feet?: Array<LandingFootInput> | null;
  horizontal_clearance_margin_m?: number;
  max_slope_deg?: number;
  max_roughness_m?: number | null;
  min_hazardous_obstacle_m?: number;
  min_observation_coverage_fraction?: number;
  require_clear_visibility?: boolean;
  require_terrain_evidence?: boolean;
  require_vertical_clearance_evidence?: boolean;
  require_g1_validated_detector?: boolean;
  max_mapped_exposure_fraction?: number;
  max_unknown_exposure_fraction?: number;
  position_sigma_m?: number;
  orientation_sigma_deg?: number;
}

export interface SubsystemReadiness {
  available: boolean;
  detail: string;
}

export interface TouchdownDistributionInput {
  distribution_id?: string;
  mean_x_m?: number;
  mean_y_m?: number;
  sigma_x_m?: number;
  sigma_y_m?: number;
  rho_xy?: number;
  orientation_sigma_deg?: number;
  nominal_orientation_deg?: number;
  seed?: number;
  sampling_method?: "monte_carlo" | "sobol";
  sample_count?: number;
  sobol_scramble_replicates?: number;
}

export interface ValidationError {
  loc: Array<string | number>;
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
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
  legend: Record<string, unknown>;
  limitations: string[];
  provenance: Record<string, unknown>;
  urls: Record<string, string>;
}

export interface VisualizationLayerRegistryResponse {
  analysis_id: string;
  revision_id: string;
  hazard_version: number;
  crs_id: LunarCrsId;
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
  crs_id: LunarCrsId;
  coordinate_system_mode?: CoordinateSystemMode;
  native_dem_dimensions_px?: [number, number];
  native_dem_resolution_m: number | null;
  bounds_projected_m?: [number, number, number, number];
  bounds_lonlat_deg?: [number, number, number, number] | null;
  elevation_bounds_m?: [number | null, number | null];
  max_slope_deg?: number | null;
  vertical_exaggeration_default?: number;
  resolves_individual_boulders: boolean;
  boulder_heights_fabricated?: boolean;
  limitations: string[];
}

export interface ReadinessCacheMeta {
  cache_hit: boolean;
  checked_at_utc: string;
  cache_age_sec: number;
  ttl_sec: number;
  stale: boolean;
  last_probe_duration_ms: number;
}

export interface OpsMetricsSnapshot {
  started_utc: string;
  uptime_sec: number;
  counters: Record<string, number>;
  http_status_counts: Record<string, number>;
  timings_ms: Record<string, { count: number; avg_ms: number; max_ms: number; p95_ms: number }>;
  worker_heartbeat: { last_heartbeat_utc: string | null; age_sec: number | null; last_job: Record<string, unknown> | null };
  queue_active_jobs: number;
  queue_active_analyses: number;
  model_lifecycle: Record<string, unknown>;
}