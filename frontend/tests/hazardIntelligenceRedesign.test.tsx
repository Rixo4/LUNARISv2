import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { AssessmentOverviewView } from "@/components/hazards/AssessmentOverviewView";
import { FeatureInspectionPanel } from "@/components/hazards/FeatureInspectionPanel";
import { HazardMapExplorerView } from "@/components/hazards/HazardMapExplorerView";
import { HazardPresentView } from "@/components/hazards/HazardPresentView";
import { AnalysisSettingsPanel } from "@/components/hazards/AnalysisSettingsPanel";
import {
  buildBoulderInspectionBrief,
  buildCellInspectionBrief,
} from "@/lib/hazards/featureInspection";
import {
  EPISTEMIC_STATUS_META,
  formatFeatureCoord,
  synthesizeHazardIntelligence,
  type HazardIntelligenceInput,
} from "@/lib/hazards/hazardIntelligenceModel";
import { buildClientScientificHazardReport } from "@/lib/hazards/scientificReportBuilder";
import {
  computeThresholdChangeDiff,
  validateHazardThresholds,
} from "@/lib/hazards/thresholdValidation";
import { DEFAULT_HAZARD_CONFIG } from "@/stores/workspaceStore";
import type {
  BoulderDetailResponse,
  DatasetMetadataResponse,
  EvidenceDashboardResponse,
  HazardSummaryResponse,
  PointInspectionResponse,
  SpatialBoulderFeature,
  TerrainMetadataResponse,
  VisualizationLayerDescriptor,
} from "@/types/lunaris";

vi.mock("@/components/viewer/Regional2DCanvas", () => ({
  default: ({ activeInspectLayerId }: { activeInspectLayerId: string }) => (
    <div data-testid="mock-regional-canvas" data-inspect-layer={activeInspectLayerId} />
  ),
}));

const APOLLO_DATASET: DatasetMetadataResponse = {
  dataset_id: "apollo17",
  name: "Apollo 17 Taurus-Littrow AOI",
  tier: "A",
  coordinate_system_mode: "lunar_georeferenced",
  crs_id: "IAU_2015:30100",
  width_px: 840,
  height_px: 840,
  gsd_m_per_px: 0.6,
  imagery_sha256: "abc123def456",
  has_dem: true,
  has_coverage_mask: true,
  is_immutable: true,
  created_utc: "2026-01-01T00:00:00Z",
  metadata: {},
  preview_available: true,
};

const APOLLO_TERRAIN: TerrainMetadataResponse = {
  analysis_id: "an_apollo",
  available: true,
  lunar_reference_radius_m: 1737400,
  crs_id: "IAU_2015:30100",
  coordinate_system_mode: "lunar_georeferenced",
  native_dem_resolution_m: 2.0,
  elevation_bounds_m: [-2650.5, -2618.7],
  max_slope_deg: 34.8,
  resolves_individual_boulders: false,
  boulder_heights_fabricated: false,
  limitations: ["Native DEM resolution is 2.0 m/px; does NOT resolve individual boulders."],
};

const APOLLO_HAZARD: HazardSummaryResponse = {
  analysis_id: "an_apollo",
  revision_id: "rev_0000_ai_baseline",
  hazard_version: 2,
  threshold_config: {
    version: "v3.1-default",
    mode: "terrain_inclusive",
    diameter_metric: "feret_max_m",
    diameter_low_upper_m: 2.0,
    diameter_high_above_m: 4.0,
    density_low_upper_per_100m2: 2.0,
    density_high_above_per_100m2: 5.0,
    slope_low_upper_deg: 5.0,
    slope_high_above_deg: 10.0,
    obstacle_buffer_m: 1.5,
  },
  area_stats: {
    HIGH_MAPPED_HAZARD: { cell_count: 1000, area_m2: 1000, pct_of_observed: 4.5 },
    CAUTION: { cell_count: 2500, area_m2: 2500, pct_of_observed: 12.5 },
    LOW_MAPPED_HAZARD: { cell_count: 0, area_m2: 0, pct_of_observed: 0 },
    UNKNOWN: { cell_count: 21000, area_m2: 21000, pct_of_observed: 83.0 },
  },
  density_summary: { density_per_100m2_mean: 0.08, density_per_100m2_max: 3.0 },
  unioned_mapped_rock_area_m2: 810,
  unioned_mapped_rock_fraction: 0.003,
  clearance_summary: { median_available_clearance_m: 11.3 },
  safeguard_low_hazard_supported: false,
};

const APOLLO_EVIDENCE: EvidenceDashboardResponse = {
  analysis_id: "an_apollo",
  execution_mode: "research",
  source_evidence: { observed_area_m2: 254016, imagery_source: "apollo17" },
  ai_evidence: { calibration_status: "INSUFFICIENT_EVIDENCE" },
  physical_evidence: { unioned_occupied_rock_area_m2: 810 },
  hazard_evidence: {
    unknown_reason_counts: {
      MODEL_VALIDATION_PENDING: 21000,
      UNSUPPORTED_OBJECT_SIZE: 21000,
      HEIGHT_ESTIMATE_UNAVAILABLE: 21000,
      SHADOW_SUSPECTED: 1200,
      MEASUREMENT_THRESHOLD_OVERLAP: 450,
    },
  },
  advanced_scientific_evidence: {
    photometry_status: "SOLAR_GEOMETRY_UNAVAILABLE",
    valid_conditional_height_count: 0,
  },
  mission_evidence: {
    mission_id: "apollo17_general_screening",
    overall_compatibility_status: "UNSUPPORTED",
    unsupported_requirements: ["MODEL_VALIDATION_PENDING: Gate G1 has not passed."],
  },
  gate_statuses: {
    g1_detector_optimization_passed: false,
    g2_stage03_scientific_acceptance_passed: false,
  },
};

const SAMPLE_BOULDER: SpatialBoulderFeature = {
  type: "Feature",
  id: "b_0001",
  geometry: { type: "Polygon", coordinates: [[[30.77, 20.19], [30.771, 20.19], [30.771, 20.191], [30.77, 20.19]]] },
  properties: {
    boulder_id: "b_0001",
    equivalent_diameter_m: 5.2,
    feret_max_m: 6.1,
    area_m2: 21.2,
    height_m: null,
    confidence_raw: 0.87,
    confidence_calibrated: null,
    uncertainty_flags: ["HEIGHT_UNAVAILABLE"],
    pixel_centroid: [410, 312],
    lunar_lon_lat_deg: [30.7705, 20.1905],
  },
};

const SAMPLE_LAYERS: VisualizationLayerDescriptor[] = [
  {
    layer_id: "orthomosaic",
    title: "Lunar Orthomosaic Imagery",
    layer_type: "scientific_raster",
    raster_kind: "continuous",
    availability_status: "AVAILABLE",
    units: "DN",
    crs_id: "IAU_2015:30100",
    coordinate_system_mode: "lunar_georeferenced",
    native_resolution_m: 0.6,
    visualization_resolution_m: 0.6,
    width_px: 840,
    height_px: 840,
    bounds_projected_m: [0, 0, 504, 504],
    bounds_lonlat_deg: [30.76, 20.18, 30.78, 20.20],
    zoom_range: [0, 3],
    tile_scheme_id: "lunar",
    artifact_version: "v1",
    nodata_value: null,
    cog_available: false,
    cog_artifact_id: null,
    legend: { kind: "continuous", vmin: 0, vmax: 255, units: "DN" },
    limitations: ["Single solar illumination angle."],
    provenance: {},
    urls: {},
  },
  {
    layer_id: "hazard_classification",
    title: "Dynamic Lunar Hazard Classification",
    layer_type: "scientific_raster",
    raster_kind: "categorical",
    availability_status: "AVAILABLE_WITH_LIMITATIONS",
    units: "categorical",
    crs_id: "IAU_2015:30100",
    coordinate_system_mode: "lunar_georeferenced",
    native_resolution_m: 1.0,
    visualization_resolution_m: 1.0,
    width_px: 504,
    height_px: 504,
    bounds_projected_m: [0, 0, 504, 504],
    bounds_lonlat_deg: [30.76, 20.18, 30.78, 20.20],
    zoom_range: [0, 3],
    tile_scheme_id: "lunar",
    artifact_version: "h2",
    nodata_value: null,
    cog_available: false,
    cog_artifact_id: null,
    legend: { kind: "categorical", entries: [{ code: 2, label: "HIGH" }, { code: 3, label: "UNKNOWN" }] },
    limitations: ["G1 NOT_PASSED"],
    provenance: {},
    urls: {},
  },
];

describe("Hazard Intelligence Redesign Verification", () => {
  const input: HazardIntelligenceInput = {
    analysis: {
      analysis_id: "an_apollo",
      dataset_id: "apollo17",
      model_id: "lunaris-v3-exp-c-yolo26s-seg",
      inference_profile: "regional_scan",
      execution_mode: "research",
      execution_state: "COMPLETED",
      active_revision_id: "rev_0000_ai_baseline",
      hazard_version: 2,
      latest_job_id: null,
      is_demonstration: true,
      created_utc: "2026-01-01T00:00:00Z",
      updated_utc: "2026-01-01T00:00:00Z",
      manifest: null,
    },
    dataset: APOLLO_DATASET,
    hazardSummary: APOLLO_HAZARD,
    evidenceSummary: APOLLO_EVIDENCE,
    terrainMeta: APOLLO_TERRAIN,
    layers: SAMPLE_LAYERS,
    boulders: [SAMPLE_BOULDER],
    modelDetail: {
      model_id: "lunaris-v3-exp-c-yolo26s-seg",
      architecture: "yolo26s-seg",
      checkpoint_available: true,
      checkpoint_sha256: "373073d0b41b9999",
      g1_status: "NOT_PASSED",
      scientifically_optimized: false,
      is_fallback: true,
      status_label: "Fallback",
      supported_inference_profiles: ["regional_scan"],
      validation_metrics: {},
      validation_methodology: "Stage 02B frozen val split",
      calibration_available_profiles: [],
      detectability_available_profiles: [],
      limitations: ["Recall below G1 release gate."],
    },
    missionCriticalDiameterM: 2.0,
  };

  it("synthesizes structured 6-field scenarios & keeps unknown distinct from no-hazard", () => {
    // Also confirm GeoJSON polygon coordinate fallback works when lunar_lon_lat_deg is absent
    const geomOnlyFeature: SpatialBoulderFeature = {
      ...SAMPLE_BOULDER,
      properties: { ...SAMPLE_BOULDER.properties, lunar_lon_lat_deg: undefined, pixel_centroid: undefined },
    };
    expect(formatFeatureCoord(geomOnlyFeature, "lunar_georeferenced")).toContain("deg E");

    const syn = synthesizeHazardIntelligence(input);
    expect(syn.scenarios.length).toBeGreaterThanOrEqual(8);
    const types = new Set(syn.scenarios.map((s) => s.scenarioType));
    expect(types.has("LARGE_OBSTACLE_DETECTED")).toBe(true);
    expect(types.has("STEEP_TERRAIN")).toBe(true);
    expect(types.has("UNCLASSIFIED_TERRAIN")).toBe(true);
    expect(types.has("MISSING_BOULDER_HEIGHT_EVIDENCE")).toBe(true);
    expect(types.has("MISSING_SOLAR_GEOMETRY")).toBe(true);
    expect(types.has("DETECTOR_VALIDATION_NOT_PASSED")).toBe(true);
    expect(types.has("INSUFFICIENT_EVIDENCE_FOR_LANDING_ASSESSMENT")).toBe(true);

    for (const scn of syn.scenarios) {
      expect(scn.finding.length).toBeGreaterThan(10);
      expect(scn.location.length).toBeGreaterThan(5);
      expect(scn.scientificSignificance.length).toBeGreaterThan(10);
      expect(scn.supportingEvidence.length).toBeGreaterThan(5);
      expect(scn.confidenceAndLimitations.length).toBeGreaterThan(10);
      expect(scn.recommendedAction.length).toBeGreaterThan(10);
    }

    // Separate run with zero boulders & zero G1 -> NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE, NEVER NO_HAZARD_DETECTED
    const emptySyn = synthesizeHazardIntelligence({
      ...input,
      boulders: [],
      hazardSummary: {
        ...APOLLO_HAZARD,
        area_stats: {
          HIGH_MAPPED_HAZARD: { cell_count: 0, area_m2: 0, pct_of_observed: 0 },
          CAUTION: { cell_count: 0, area_m2: 0, pct_of_observed: 0 },
          LOW_MAPPED_HAZARD: { cell_count: 0, area_m2: 0, pct_of_observed: 0 },
          UNKNOWN: { cell_count: 1000, area_m2: 1000, pct_of_observed: 100 },
        },
        density_summary: { density_per_100m2_mean: 0, density_per_100m2_max: 0 },
      },
    });
    const noHaz = emptySyn.scenarios.find((s) => s.scenarioType === "NO_HAZARDS_DETECTED_IN_EVIDENCE");
    expect(noHaz).toBeDefined();
    expect(noHaz?.epistemicStatus).toBe("NO_HAZARD_OBSERVED_IN_AVAILABLE_EVIDENCE");
    expect(EPISTEMIC_STATUS_META.UNCLASSIFIED_TERRAIN.label).not.toBe(
      EPISTEMIC_STATUS_META.NO_HAZARD_DETECTED.label
    );
  });

  it("validates invalid thresholds and computes accurate change previews", () => {
    const invalid = validateHazardThresholds(
      { ...DEFAULT_HAZARD_CONFIG, diameter_low_upper_m: 5.0, diameter_high_above_m: 3.0 },
      0.6,
      false
    );
    expect(invalid.valid).toBe(false);
    expect(invalid.errors[0]).toMatch(/strictly lower/i);

    const floorWarn = validateHazardThresholds(
      { ...DEFAULT_HAZARD_CONFIG, diameter_low_upper_m: 2.0, diameter_high_above_m: 4.0 },
      0.6,
      false
    );
    expect(floorWarn.valid).toBe(true);
    expect(floorWarn.warnings.some((w) => w.includes("5.0 px detectability floor"))).toBe(true);

    const diffs = computeThresholdChangeDiff(APOLLO_HAZARD.threshold_config, {
      ...DEFAULT_HAZARD_CONFIG,
      slope_high_above_deg: 14.0,
      obstacle_buffer_m: 2.5,
    });
    expect(diffs.some((d) => d.field === "slope_high_above_deg" && d.direction === "looser")).toBe(true);
    expect(diffs.some((d) => d.field === "obstacle_buffer_m" && d.direction === "stricter")).toBe(true);
  });

  it("organizes 5 logical map groups and preserves unavailable capabilities", () => {
    const syn = synthesizeHazardIntelligence(input);
    expect(syn.layerGroups.map((g) => g.id)).toEqual(["terrain", "boulders", "hazards", "evidence", "mission"]);
    const roughness = syn.layerGroups
      .find((g) => g.id === "terrain")
      ?.layers.find((l) => l.layerId === "terrain_roughness");
    expect(roughness?.available).toBe(false);
    const heightLayer = syn.layerGroups
      .find((g) => g.id === "boulders")
      ?.layers.find((l) => l.layerId === "boulder_height_product");
    expect(heightLayer?.available).toBe(false);
  });

  it("preserves null height and rejects invented coordinates in feature inspection", () => {
    const bDetail: BoulderDetailResponse = {
      analysis_id: "an_apollo",
      boulder_id: "b_0001",
      revision_id: "rev_0000_ai_baseline",
      verification_status: "UNREVIEWED",
      record: {
        boulder_id: "b_0001",
        source_image: "apollo17",
        model_id: "lunaris-v3-exp-c-yolo26s-seg",
        checkpoint_sha256: "373073d0b41b",
        profile_id: "regional_scan",
        confidence_raw: 0.87,
        confidence_calibrated: null,
        bbox_px: [0, 0, 10, 10],
        polygon_px: [[0, 0], [10, 0], [10, 10]],
        pixel_centroid: [410, 312],
        projected_centroid_m: [-4252100, 612200],
        lunar_lon_lat_deg: [30.7705, 20.1905],
        crs: { crs_id: "IAU_2015:30100" },
        gsd_m_per_px: 0.6,
        pixel_area: 58,
        area_m2: 21.2,
        feret_max_px: 10,
        feret_max_m: 6.1,
        feret_min_px: 8,
        feret_min_m: 4.8,
        equivalent_diameter_px: 8.6,
        equivalent_diameter_m: 5.2,
        major_axis_m: 6.1,
        minor_axis_m: 4.8,
        aspect_ratio: 1.27,
        perimeter_m: 18.4,
        height_m: null,
        dem_elevation_m: -2635.2,
        dem_slope_deg: 6.4,
        coverage_valid: true,
        uncertainty_flags: ["HEIGHT_UNAVAILABLE"],
        detectability_note: "Descriptive polygon only.",
        provenance: {},
        polygon_projected_m: null,
        polygon_lunar_lon_lat_deg: null,
        uncertainty: {},
      },
    };
    const tierABrief = buildBoulderInspectionBrief(bDetail, APOLLO_DATASET, false);
    expect(tierABrief).not.toBeNull();
    const heightEntry = tierABrief?.dimensions.find((d) => d.label.includes("Vertical Height"));
    expect(heightEntry?.value).toContain("null");
    expect(tierABrief?.coordinatesDisplay).toContain("30.770500");

    // Tier B image_local dataset must NOT show lunar lon/lat or DEM elevation
    const tierBDataset: DatasetMetadataResponse = {
      ...APOLLO_DATASET,
      dataset_id: "tierb_crop",
      tier: "B",
      coordinate_system_mode: "image_local",
      crs_id: null,
      has_dem: false,
    };
    const cellInsp: PointInspectionResponse = {
      analysis_id: "an_tierb",
      layer_id: "hazard_classification",
      artifact_version: "h1",
      grid_cell: { row: 12, col: 15 },
      imagery_pixel: { col: 15, row: 12 },
      projected_m: null,
      lunar_lon_lat_deg: null,
      crs_id: "image_local",
      focused_value: 3,
      units: "code",
      native_resolution_m: null,
      sampling_method: "nearest",
      measurements: {
        hazard_classification: "UNKNOWN",
        boulder_density_per_100m2: 0,
        max_mapped_diameter_m: null,
        rock_abundance_fraction: 0,
        mapped_clearance_m: null,
        obstacle_occupancy: false,
        elevation_m: null,
        slope_deg: null,
        coverage_valid: true,
        visibility_status: 1,
        detectability_status: 0,
        mission_compatibility: 1,
      },
      unknown_reason_flags: ["NO_DEM_ELEVATION"],
      quality_flags: [],
      caveat: "Tier B image-local cell.",
    };
    const cellBrief = buildCellInspectionBrief(cellInsp, tierBDataset, false);
    expect(cellBrief.coordinatesDisplay).toContain("Imagery px");
    expect(cellBrief.dimensions.find((d) => d.label === "DEM Elevation")?.value).toContain("null");
  });

  it("generates an 11-section traceable report with no SAFE/UNSAFE verdict and preserves null safety score", () => {
    const syn = synthesizeHazardIntelligence(input);
    const report = buildClientScientificHazardReport(input, syn);
    expect(report.report_json.sections).toHaveLength(11);
    expect(report.report_json.combined_safety_score).toBeNull();
    expect(report.report_json.is_flight_certified).toBe(false);
    expect(report.report_markdown).toContain("b_0001");
    expect(report.report_markdown).toContain("30.77050 deg E");
    expect(report.report_markdown).toContain("11. Technical Appendix");
  });

  it("renders Guided, Professional, and Present mode differences cleanly", () => {
    const syn = synthesizeHazardIntelligence(input);

    const { unmount } = render(
      <AssessmentOverviewView
        synthesis={syn}
        experienceLevel="guided"
        analysisId="an_apollo"
        revisionId="rev_0000"
        hazardVersion={2}
        onNavigateView={() => {}}
      />
    );
    expect(screen.getByText(/Guided Assessment Summary/i)).toBeInTheDocument();
    unmount();

    render(
      <FeatureInspectionPanel
        brief={{
          featureId: "b_0001",
          featureKind: "boulder",
          title: "AI Boulder Candidate b_0001",
          coordinatesDisplay: "30.770500 deg E, 20.190500 deg N",
          projectedDisplay: "X=-4252100.00 m, Y=612200.00 m",
          classification: "Large Mapped Boulder",
          epistemicStatus: "POTENTIAL_HAZARD_IDENTIFIED",
          dimensions: [{ label: "Vertical Height (height_m)", value: "null (Unavailable)", isMissing: true }],
          measurementMethod: "Polygon mask",
          confidenceAndUncertainty: "87% raw",
          supportingEvidence: ["Revision rev_0000"],
          sourceData: "Apollo 17",
          whyItMatters: "Large obstacle",
          whatRemainsUnknown: ["Height null"],
          recommendedNextAction: "Review polygon",
        }}
        isLoading={false}
        isProfessional={true}
      />
    );
    expect(screen.getByText(/Projected Coords:/i)).toBeInTheDocument();

    render(
      <HazardPresentView
        analysisId="an_apollo"
        revisionId="rev_0000"
        hazardVersion={2}
        synthesis={syn}
        layers={SAMPLE_LAYERS}
        boulders={[SAMPLE_BOULDER]}
        layerOpacities={{}}
        onOpenReport={() => {}}
        onExitPresent={() => {}}
      />
    );
    expect(screen.getByText(/Hazard Intelligence Briefing/i)).toBeInTheDocument();

    render(
      <HazardMapExplorerView
        analysisId="an_apollo"
        synthesis={syn}
        experienceLevel="professional"
        rawLayers={SAMPLE_LAYERS}
        boulders={[SAMPLE_BOULDER]}
        enabledLayers={{ hazard_classification: true }}
        layerOpacities={{}}
        activeInspectLayerId="hazard_classification"
        selectedBoulderId={null}
        hoveredBoulderId={null}
        showPolygons={true}
        showCentroids={false}
        inspectionBrief={null}
        inspectionLoading={false}
        hazardDraft={DEFAULT_HAZARD_CONFIG}
        hazardSummary={APOLLO_HAZARD}
        recalcPending={false}
        settingsOpen={false}
        onToggleSettingsOpen={() => {}}
        onToggleLayer={() => {}}
        onSetOpacity={() => {}}
        onSetInspectLayer={() => {}}
        onTogglePolygons={() => {}}
        onToggleCentroids={() => {}}
        onSelectBoulder={() => {}}
        onSelectCell={() => {}}
        onUpdateDraft={() => {}}
        onResetDraft={() => {}}
        onApplyDraft={() => {}}
      />
    );
    expect(screen.getByLabelText(/Toggle Terrain Roughness/i)).toBeDisabled();

    // AnalysisSettingsPanel blocks Apply button on invalid thresholds
    render(
      <AnalysisSettingsPanel
        draft={{ ...DEFAULT_HAZARD_CONFIG, diameter_low_upper_m: 6.0, diameter_high_above_m: 3.0 }}
        summary={APOLLO_HAZARD}
        gsdMPerPx={0.6}
        g1Passed={false}
        isPending={false}
        onUpdateDraft={() => {}}
        onReset={() => {}}
        onApply={() => {}}
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/Invalid Threshold Combination/i);
    fireEvent.click(screen.getByRole("button", { name: /Apply Thresholds/i }));
  });
});
