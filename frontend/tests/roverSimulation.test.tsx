import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

const pushMock = vi.fn();
const searchParamsGetMock = vi.fn((): string | null => null);
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock, replace: vi.fn() }),
  usePathname: () => "/simulation",
  useSearchParams: () => ({ get: searchParamsGetMock }),
}));

const planMutateMock = vi.fn();
const inspectMutateMock = vi.fn();
const createScenarioMutateMock = vi.fn();

let mockSessionData: Record<string, unknown> = {};
let mockLandingData: Record<string, unknown> | undefined = undefined;
let mockRoverData: Record<string, unknown> | undefined = undefined;
let mockScenariosData: Record<string, unknown> | undefined = undefined;

vi.mock("@/hooks/useActiveSession", () => ({
  useActiveSession: () => mockSessionData,
}));

vi.mock("@/hooks/useLunarisQueries", () => ({
  useAnalysesQuery: () => ({ data: mockSessionData.analyses ?? [] }),
  useHealthQuery: () => ({ data: { status: "ok", g1_detector_passed: false, g2_scientific_release_passed: false } }),
  useJobStatusQuery: () => ({ data: null }),
  useDatasetMetadataQuery: () => ({
    data: {
      dataset_id: "apollo17",
      name: "Apollo 17 AOI",
      tier: "tier_a_geotiff",
      coordinate_system_mode: "lunar_georeferenced",
      crs_id: "IAU_2015:30100",
      width_px: 840,
      height_px: 840,
      gsd_m_per_px: 0.6,
      imagery_sha256: "abc",
      has_dem: true,
      has_coverage_mask: true,
      is_immutable: true,
      created_utc: "2026-12-12T00:00:00Z",
      metadata: {},
      preview_available: true,
    },
  }),
  useMissionProfilesQuery: () => ({
    data: {
      profiles: [
        {
          profile_id: "standard_rover_illustrative",
          display_name: "Standard Rover (2.0m)",
          mission_kind: "rover",
          rover_width_m: 1.2,
          rover_length_m: 1.8,
          horizontal_clearance_m: 0.5,
          min_hazardous_obstacle_m: 2.0,
          max_slope_deg: 12.0,
          max_roughness_m: 1.2,
          require_terrain_evidence: true,
          require_g1_validated_detector: true,
          unknown_terrain_policy: "BLOCKED",
        },
      ],
    },
  }),
  useLayersQuery: () => ({ data: { analysis_id: "an_01", layers: [] } }),
  useBoulderSpatialQuery: () => ({ data: { features: [] } }),
  useLandingResultsQuery: () => ({ data: mockLandingData, refetch: vi.fn() }),
  useRoverResultsQuery: () => ({ data: mockRoverData, refetch: vi.fn() }),
  useScenariosQuery: () => ({ data: mockScenariosData, refetch: vi.fn() }),
  usePointInspectMutation: () => ({ mutate: inspectMutateMock, data: undefined, isPending: false }),
  usePlanRoverMutation: () => ({ mutate: planMutateMock, isPending: false, error: null }),
  useCreateScenarioMutation: () => ({ mutate: createScenarioMutateMock, isPending: false }),
  useTerrainMetadataQuery: () => ({
    data: {
      analysis_id: "an_01",
      available: true,
      lunar_reference_radius_m: 1_737_400,
      crs_id: "IAU_2015:30100",
      native_dem_resolution_m: 2.0,
      elevation_bounds_m: [-2640, -2590],
      max_slope_deg: 21.3,
      resolves_individual_boulders: false,
      limitations: [],
    },
    isLoading: false,
    error: null,
  }),
  useTerrainGridQuery: () => ({
    data: {
      analysis_id: "an_01",
      available: true,
      stride: 2,
      rows: 3,
      cols: 3,
      elevation_grid_m: [
        [-2620, -2618, -2616],
        [-2619, -2617, -2614],
        [-2618, -2615, -2613],
      ],
      bounds_lonlat_deg: [30.76, 20.18, 30.78, 20.2],
    },
    isLoading: false,
    error: null,
  }),
}));

let lastCanvasProps: Record<string, unknown> | null = null;
let last3DViewerProps: Record<string, unknown> | null = null;
vi.mock("@/components/viewer/Regional2DCanvas", () => ({
  default: (props: Record<string, unknown>) => {
    lastCanvasProps = props;
    return (
      <div
        data-testid="mock-regional-canvas"
        onClick={() => {
          const cb = props.onPickRoverPointPx as ((px: [number, number]) => void) | undefined;
          if (props.roverPickTarget === "destination" && cb) {
            cb([520, 410]);
          }
        }}
      />
    );
  },
}));

vi.mock("@/components/viewer/LunarTerrain3DViewer", () => ({
  default: (props: Record<string, unknown>) => {
    last3DViewerProps = props;
    return (
      <div
        data-testid="mock-terrain-3d-viewer"
        onClick={() => {
          const cb = props.onPickRoverPointPx as ((px: [number, number]) => void) | undefined;
          if (props.roverPickTarget === "destination" && cb) {
            cb([520, 410]);
          }
        }}
      />
    );
  },
}));

import {
  buildRoverRouteTimeline,
  isLandingCandidateCurrent,
  isRoverRouteCurrentAndValid,
  sampleRoverTelemetry,
  validateDestinationSelection,
} from "@/lib/lunar/roverSimulation";
import { RoverSimulatorWorkspace } from "@/components/mission/RoverSimulatorWorkspace";
import { useWorkspaceStore } from "@/stores/workspaceStore";
import type { LandingOptimizationResult, RoverRouteResult } from "@/types/lunaris";

function makeLandingResult(overrides: Partial<LandingOptimizationResult> = {}): LandingOptimizationResult {
  return {
    result_id: "land_01",
    analysis_id: "an_01",
    revision_id: "rev_0001",
    hazard_version: 1,
    mission_cache_key: "k1",
    cache_hit: false,
    ai_inference_reexecuted: false,
    profile: { profile_id: "standard_lander_4m" },
    screening_mode: "exploratory_mapped_only",
    outcome_status: "LIMITED_SCREENING_ONLY",
    gate_assessment: {
      outcome_status: "LIMITED_SCREENING_ONLY",
      full_suitability_supported: false,
      exploratory_screening_permitted: true,
      blocking_reasons: [],
      scientific_limitations: [],
      recommended_actions: [],
      nominal_obstacle_px: 3.33,
      applicable_empirical_recall: null,
      g1_validated: false,
      height_evidence_available: false,
      terrain_evidence_available: true,
    },
    candidates: [],
    exploratory_candidates: [
      {
        rank: 1,
        candidate_id: "cand_01",
        screening_classification: "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY",
        ranking_method: "lexicographic",
        evaluation: {
          candidate_id: "cand_01",
          x_m: -4252200,
          y_m: 612200,
          theta_deg: 15,
          feasible: true,
          reason_codes: [],
          nearest_obstacle_id: null,
          nominal_clearance_m: 6.4,
          buffered_clearance_m: 5.4,
          footprint_area_m2: 16.0,
          buffered_area_m2: 28.0,
          mapped_obstacle_intersection_m2: 0,
          mapped_obstacle_exposure_fraction: 0,
          foot_intersections: [],
          outside_observed_area_m2: 0,
          observed_coverage_fraction: 1.0,
          unknown_intersection_m2: 0,
          unknown_exposure_fraction: 0,
          terrain_stats: {
            terrain_available: true,
            slope_mean_deg: 2.5,
            slope_max_deg: 5.1,
            roughness_max_m: 0.4,
            elevation_min_m: -2620,
            elevation_max_m: -2618,
            elevation_range_m: 2.0,
            valid_terrain_fraction: 1.0,
            dem_native_gsd_m: 2.0,
            sampling_baseline_note: "test",
          },
          boundary_contact_violation: false,
          constraint_checks: { obstacle_clear: true },
        },
        body_polygon_projected_m: [],
        body_polygon_px: [],
        body_polygon_lunar_lon_lat_deg: null,
        foot_polygons_projected_m: [],
        foot_polygons_px: [],
        buffered_polygon_projected_m: [],
        buffered_polygon_px: [],
        center_px: [220, 310],
        center_lunar_lon_lat_deg: [30.77, 20.19],
        explanation: "Exploratory candidate",
        limitations: [],
      },
    ],
    baselines: [],
    search_diagnostics: {},
    coordinate_system_mode: "lunar_georeferenced",
    crs_id: "IAU_2015:30100",
    provenance: {},
    scientific_limitations: [],
    is_flight_certified: false,
    created_utc: "2026-12-12T00:00:00Z",
    ...overrides,
  };
}

function makeRoverRoute(overrides: Partial<RoverRouteResult> = {}): RoverRouteResult {
  return {
    result_id: "rov_01",
    analysis_id: "an_01",
    revision_id: "rev_0001",
    hazard_version: 1,
    mission_cache_key: "rk1",
    cache_hit: false,
    ai_inference_reexecuted: false,
    status: "EVIDENCE_LIMITED",
    feasible: true,
    rover_profile: { profile_id: "standard_rover_illustrative" },
    start_xy_m: [0, 0],
    end_xy_m: [30, 0],
    start_px: [220, 310],
    end_px: [520, 410],
    start_lon_lat_deg: [30.77, 20.19],
    end_lon_lat_deg: [30.78, 20.18],
    waypoints_projected_m: [
      [0, 0],
      [15, 5],
      [30, 0],
    ],
    waypoints_px: [
      [220, 310],
      [370, 360],
      [520, 410],
    ],
    waypoints_lon_lat_deg: [
      [30.77, 20.19],
      [30.775, 20.185],
      [30.78, 20.18],
    ],
    elevation_profile_m: [-2620.0, -2617.5, -2614.0],
    route_length_m: 31.62,
    straight_line_distance_m: 30.0,
    total_route_cost: 34.0,
    min_mapped_obstacle_clearance_m: 4.5,
    slope_mean_deg: 3.1,
    slope_max_deg: 7.4,
    roughness_max_m: 0.3,
    unknown_exposure_fraction: 0.0,
    observed_coverage_fraction: 1.0,
    expanded_grid_nodes: 120,
    segment_checks: [
      {
        segment_index: 0,
        start_xy_m: [0, 0],
        end_xy_m: [15, 5],
        length_m: 15.81,
        intersects_inflated_obstacle: false,
        intersects_unknown: false,
        outside_observed_region: false,
        max_slope_deg: 6.2,
        missing_terrain_fraction: 0,
        valid: true,
        reason_codes: [],
      },
      {
        segment_index: 1,
        start_xy_m: [15, 5],
        end_xy_m: [30, 0],
        length_m: 15.81,
        intersects_inflated_obstacle: false,
        intersects_unknown: false,
        outside_observed_region: false,
        max_slope_deg: 7.4,
        missing_terrain_fraction: 0,
        valid: true,
        reason_codes: [],
      },
    ],
    reason_codes: [],
    explanation: "Valid exploratory route",
    scientific_limitations: [],
    diagnostics: {},
    coordinate_system_mode: "lunar_georeferenced",
    crs_id: "IAU_2015:30100",
    traversability_grid_meta: { unknown_terrain_policy: "BLOCKED" },
    provenance: {},
    is_traversability_guaranteed: false,
    created_utc: "2026-12-12T00:00:00Z",
    ...overrides,
  };
}

describe("roverSimulation pure logic", () => {
  it("validates landing currency, route currency, and failed segment rejection", () => {
    const analysis = { analysis_id: "an_01", active_revision_id: "rev_0001", hazard_version: 1 };
    expect(isLandingCandidateCurrent(makeLandingResult(), analysis)).toBe(true);
    expect(isLandingCandidateCurrent(makeLandingResult({ stale: true }), analysis)).toBe(false);
    expect(isLandingCandidateCurrent(makeLandingResult({ revision_id: "rev_0000" }), analysis)).toBe(false);

    expect(isRoverRouteCurrentAndValid(makeRoverRoute(), analysis).valid).toBe(true);
    expect(isRoverRouteCurrentAndValid(makeRoverRoute({ feasible: false }), analysis).valid).toBe(false);
    const badSeg = makeRoverRoute();
    badSeg.segment_checks[1] = {
      ...badSeg.segment_checks[1],
      valid: false,
      reason_codes: ["SLOPE_LIMIT_EXCEEDED"],
    };
    const badCheck = isRoverRouteCurrentAndValid(badSeg, analysis);
    expect(badCheck.valid).toBe(false);
    expect(badCheck.reason).toContain("SLOPE_LIMIT_EXCEEDED");
  });

  it("validates destination bounds, coverage, obstacles, DEM terrain, and Tier B CRS suppression", () => {
    const outBounds = validateDestinationSelection({
      px: [900, 100],
      dataset: {
        dataset_id: "apollo17",
        name: "Apollo 17",
        tier: "tier_a_geotiff",
        coordinate_system_mode: "lunar_georeferenced",
        crs_id: "IAU_2015:30100",
        width_px: 840,
        height_px: 840,
        gsd_m_per_px: 0.6,
        imagery_sha256: "a",
        has_dem: true,
        has_coverage_mask: true,
        is_immutable: true,
        created_utc: "",
        metadata: {},
        preview_available: true,
      },
      inspection: null,
      requireTerrainEvidence: true,
      unknownTerrainPolicy: "BLOCKED",
    });
    expect(outBounds.valid).toBe(false);
    expect(outBounds.blockingReasons[0]).toMatch(/outside dataset bounds/i);

    const tierB = validateDestinationSelection({
      px: [120, 120],
      dataset: {
        dataset_id: "ds_b",
        name: "Tier B",
        tier: "tier_b_nongeoreferenced",
        coordinate_system_mode: "image_local",
        crs_id: null,
        width_px: 500,
        height_px: 500,
        gsd_m_per_px: 0.6,
        imagery_sha256: "b",
        has_dem: false,
        has_coverage_mask: false,
        is_immutable: true,
        created_utc: "",
        metadata: {},
        preview_available: true,
      },
      inspection: {
        analysis_id: "an_b",
        layer_id: "orthomosaic",
        artifact_version: "1",
        grid_cell: { row: 10, col: 10 },
        imagery_pixel: { col: 120, row: 120 },
        projected_m: [10, -10],
        lunar_lon_lat_deg: [30.77, 20.19],
        crs_id: "image_local",
        focused_value: 100,
        units: "dn",
        native_resolution_m: 0.6,
        sampling_method: "exact_grid_cell",
        measurements: {
          hazard_classification: "UNKNOWN",
          boulder_density_per_100m2: 0,
          max_mapped_diameter_m: 0,
          rock_abundance_fraction: 0,
          mapped_clearance_m: 5,
          obstacle_occupancy: false,
          elevation_m: null,
          slope_deg: null,
          coverage_valid: true,
          visibility_status: 1,
          detectability_status: 1,
          mission_compatibility: 2,
        },
        unknown_reason_flags: [],
        quality_flags: [],
        caveat: "",
      },
      requireTerrainEvidence: false,
      unknownTerrainPolicy: "BLOCKED",
    });
    expect(tierB.valid).toBe(true);
    expect(tierB.lunarLonLatDeg).toBeNull();
    expect(tierB.elevationM).toBeNull();
  });

  it("builds timeline, interpolates telemetry, and preserves null when DEM is absent", () => {
    const analysis = { analysis_id: "an_01", active_revision_id: "rev_0001", hazard_version: 1 };
    const route = makeRoverRoute();
    const tl = buildRoverRouteTimeline(route, analysis, 0.15)!;
    expect(tl.totalDistanceM).toBeCloseTo(31.62, 2);
    expect(tl.elevationNetChangeM).toBeCloseTo(6.0, 2);

    const mid = sampleRoverTelemetry(tl, route, 0.5);
    expect(mid.waypointsCompleted).toBe(2);
    expect(mid.positionPx[0]).toBeCloseTo(370, 1);

    const end = sampleRoverTelemetry(tl, route, 1.0);
    expect(end.completed).toBe(true);
    expect(end.waypointsCompleted).toBe(3);

    const noDemTl = buildRoverRouteTimeline(
      makeRoverRoute({ elevation_profile_m: [null, null, null], slope_max_deg: null }),
      analysis
    )!;
    expect(noDemTl.elevationAvailable).toBe(false);
    expect(noDemTl.elevationNetChangeM).toBeNull();
  });
});

describe("MissionSimulator UI workflow", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    lastCanvasProps = null;
    last3DViewerProps = null;
    useWorkspaceStore.setState({
      activeDatasetId: "apollo17",
      activeAnalysisId: "an_01",
      selectedCandidateId: "cand_01",
      selectedRoverProfileId: "standard_rover_illustrative",
      roverStartPx: [220, 310],
      roverDestPx: [520, 410],
      roverPickTarget: null,
    });
    mockSessionData = {
      analyses: [
        {
          analysis_id: "an_01",
          dataset_id: "apollo17",
          execution_state: "COMPLETED_WITH_LIMITATIONS",
          active_revision_id: "rev_0001",
          hazard_version: 1,
        },
      ],
      isLoadingAnalyses: false,
      activeAnalysis: {
        analysis_id: "an_01",
        dataset_id: "apollo17",
        execution_state: "COMPLETED_WITH_LIMITATIONS",
        active_revision_id: "rev_0001",
        hazard_version: 1,
      },
      effectiveAnalysisId: "an_01",
      effectiveDatasetId: "apollo17",
    };
    mockLandingData = { latest: makeLandingResult(), results: [makeLandingResult()] };
    mockRoverData = { latest: makeRoverRoute(), results: [makeRoverRoute()] };
    mockScenariosData = { scenarios: [] };
  });

  it("displays landing-site handoff, playback controls, live telemetry, and scenario persistence", () => {
    render(<RoverSimulatorWorkspace />);

    expect(screen.getByTestId("mock-terrain-3d-viewer")).toBeInTheDocument();
    expect(last3DViewerProps?.cameraMode).toBe("overview");
    expect(screen.getByText(/Landing Site \(Start\)/i)).toBeInTheDocument();
    expect(screen.getByText(/an_01/i)).toBeInTheDocument();
    expect(screen.getByText(/Distance Travelled/i)).toBeInTheDocument();
    expect(screen.getByText(/Remaining Distance/i)).toBeInTheDocument();
    expect(screen.getByText(/Terrain Elevation \(DEM\)/i)).toBeInTheDocument();
    expect(screen.getByText(/-2620\.00 m/)).toBeInTheDocument();
    expect(screen.getAllByText(/31\.62 m/)).toHaveLength(2);
    expect(screen.getByText(/6\.20° \/ 7\.40°/)).toBeInTheDocument();
    expect(screen.getByText(/WP 1 \/ 3 \(1 done\)/)).toBeInTheDocument();

    // Camera mode switching: Overview -> Follow Rover -> Rover POV -> 2D -> 3D
    fireEvent.click(screen.getByRole("button", { name: /Follow Rover/i }));
    expect(last3DViewerProps?.cameraMode).toBe("follow");
    fireEvent.click(screen.getByRole("button", { name: /Rover POV/i }));
    expect(last3DViewerProps?.cameraMode).toBe("pov");
    fireEvent.click(screen.getByRole("button", { name: /^2D$/i }));
    expect(screen.getByTestId("mock-regional-canvas")).toBeInTheDocument();
    expect(lastCanvasProps?.roverResult).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^3D$/i }));
    expect(screen.getByTestId("mock-terrain-3d-viewer")).toBeInTheDocument();

    // Playback controls: Start -> Pause -> Resume -> Reset & Speed
    fireEvent.click(screen.getByRole("button", { name: /^Start$/i }));
    expect(screen.getByRole("button", { name: /^Pause$/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Pause$/i }));
    expect(screen.getByRole("button", { name: /^Resume$/i })).toBeInTheDocument();

    // Scrub timeline to 100% and verify completion telemetry
    fireEvent.change(screen.getByLabelText("Rover traverse timeline"), { target: { value: "100" } });
    expect(screen.getByText("Mission Complete")).toBeInTheDocument();
    expect(screen.getByText(/WP 3 \/ 3 \(3 done\)/)).toBeInTheDocument();

    // Save scenario
    fireEvent.change(screen.getByLabelText("Scenario label"), { target: { value: "Test Rover Run" } });
    fireEvent.click(screen.getByRole("button", { name: /^Save$/i }));
    expect(createScenarioMutateMock).toHaveBeenCalledTimes(1);
  });

  it("suppresses invalid/infeasible route drawing and blocks stale landing candidates", () => {
    mockRoverData = {
      latest: makeRoverRoute({
        feasible: false,
        status: "UNAVAILABLE",
        waypoints_px: [],
        reason_codes: ["DISCONNECTED_TRAVERSABILITY_GRAPH"],
        explanation: "No traversable path connects start and destination.",
      }),
    };
    render(<RoverSimulatorWorkspace />);

    expect(screen.getByText(/Route Unavailable \(UNAVAILABLE\)/i)).toBeInTheDocument();
    expect(screen.getByText(/DISCONNECTED_TRAVERSABILITY_GRAPH/)).toBeInTheDocument();
    expect(last3DViewerProps?.roverResult).toBeNull();

    // Stale landing result blocks simulation cleanly
    mockLandingData = { latest: makeLandingResult({ stale: true }) };
    render(<RoverSimulatorWorkspace />);
    expect(screen.getByText(/Landing candidate selection is stale/i)).toBeInTheDocument();
  });
});
