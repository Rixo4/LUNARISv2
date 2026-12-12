import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { AdvancedCapabilitiesCard } from "@/components/mission/AdvancedCapabilitiesCard";
import { MissionNavigatorPanel } from "@/components/mission/MissionNavigatorPanel";
import { MissionComparePanel } from "@/components/mission/MissionComparePanel";
import { SimulationPanel } from "@/components/mission/SimulationPanel";
import { DEFAULT_MISSION_REQUIREMENTS } from "@/stores/workspaceStore";
import type {
  BuiltinMissionProfile,
  LandingOptimizationResult,
  MissionComparisonResult,
  RoverRouteResult,
  TouchdownSimulationResult,
} from "@/types/lunaris";

const PROFILES: BuiltinMissionProfile[] = [
  {
    profile_id: "heavy_lander_8m",
    display_name: "Heavy Lander (8m Illustrative)",
    mission_kind: "lander",
    profile_version: "1.0",
    body_shape: "rectangle",
    body_width_m: 8.0,
    body_length_m: 8.0,
    horizontal_clearance_margin_m: 2.0,
    max_slope_deg: 8.0,
    max_roughness_m: 0.8,
    min_hazardous_obstacle_m: 3.0,
    is_illustrative_profile: true,
    disclaimer: "Illustrative ONLY",
  },
  {
    profile_id: "standard_rover_illustrative",
    display_name: "Standard Surface Rover (2.0m Illustrative)",
    mission_kind: "rover",
    profile_version: "1.0",
    rover_width_m: 1.2,
    rover_length_m: 1.8,
    horizontal_clearance_m: 0.5,
    max_slope_deg: 12.0,
    max_roughness_m: 1.2,
    min_hazardous_obstacle_m: 2.0,
    unknown_terrain_policy: "BLOCKED",
    is_illustrative_profile: true,
    disclaimer: "Illustrative ONLY",
  },
];

const LANDING_ABSTAIN_RES: LandingOptimizationResult = {
  result_id: "lnd_test01",
  analysis_id: "an_demo",
  revision_id: "rev_0000_ai_baseline",
  hazard_version: 1,
  mission_cache_key: "abc123",
  cache_hit: false,
  ai_inference_reexecuted: false,
  profile: {},
  screening_mode: "strict_scientific",
  outcome_status: "INSUFFICIENT_EVIDENCE",
  gate_assessment: {
    outcome_status: "INSUFFICIENT_EVIDENCE",
    full_suitability_supported: false,
    exploratory_screening_permitted: true,
    blocking_reasons: ["DETECTABILITY_INSUFFICIENT: EXP-C fallback pending G1."],
    scientific_limitations: ["height_m unavailable (null)"],
    recommended_actions: ["Complete E01/E05 GPU validation"],
    nominal_obstacle_px: 5.0,
    applicable_empirical_recall: null,
    g1_validated: false,
    height_evidence_available: false,
    terrain_evidence_available: true,
  },
  candidates: [],
  exploratory_candidates: [],
  baselines: [
    {
      method_id: "fixed_threshold",
      method_label: "Baseline A — Fixed-Threshold",
      candidate_centers_considered: 100,
      method_accepted_positions: 40,
      exact_feasible_verified: 12,
      false_acceptance_count: 28,
      retained_candidate_fraction: 0.4,
      best_pose_nominal_clearance_m: 1.2,
      best_pose_obstacle_intersection_m2: 0.5,
      best_pose_unknown_fraction: 0.0,
      best_pose_reason_codes: ["MAPPED_OBSTACLE_INTERSECTION"],
      representative_pose_xy_theta: [0, 0, 0],
      representative_pose_px: [200, 200],
      notes: [],
    },
  ],
  search_diagnostics: { abstention_summary: "ABSTENTION: G1 validation pending." },
  coordinate_system_mode: "lunar_georeferenced",
  crs_id: "IAU_2015:30100",
  provenance: {},
  scientific_limitations: ["Not flight certified."],
  is_flight_certified: false,
  created_utc: "2026-12-09T00:00:00Z",
};

const ROVER_UNAVAILABLE_RES: RoverRouteResult = {
  result_id: "rov_test01",
  analysis_id: "an_demo",
  revision_id: "rev_0000_ai_baseline",
  hazard_version: 1,
  mission_cache_key: "rov123",
  cache_hit: false,
  ai_inference_reexecuted: false,
  status: "UNAVAILABLE",
  feasible: false,
  rover_profile: {},
  start_xy_m: [10, 10],
  end_xy_m: [100, 100],
  start_px: [140, 420],
  end_px: [680, 380],
  start_lon_lat_deg: null,
  end_lon_lat_deg: null,
  waypoints_projected_m: [],
  waypoints_px: [],
  waypoints_lon_lat_deg: null,
  elevation_profile_m: [],
  route_length_m: null,
  straight_line_distance_m: 127.28,
  total_route_cost: null,
  min_mapped_obstacle_clearance_m: null,
  slope_mean_deg: null,
  slope_max_deg: null,
  roughness_max_m: null,
  unknown_exposure_fraction: null,
  observed_coverage_fraction: 1.0,
  expanded_grid_nodes: 0,
  segment_checks: [],
  reason_codes: ["START_IN_UNKNOWN_TERRAIN"],
  explanation: "ABSTENTION: Start inside shadowed UNKNOWN region; endpoint preserved.",
  scientific_limitations: ["DEM 2.0 m/px baseline"],
  diagnostics: {},
  coordinate_system_mode: "lunar_georeferenced",
  crs_id: "IAU_2015:30100",
  traversability_grid_meta: { unknown_terrain_policy: "BLOCKED" },
  provenance: {},
  is_traversability_guaranteed: false,
  created_utc: "2026-12-09T00:00:00Z",
};

describe("Stage 06 LUNARIS Navigator Components", () => {
  it("preserves scientific abstention and baseline comparison transparency without certified safe badges", () => {
    const onRun = vi.fn();
    render(
      <MissionNavigatorPanel
        analysisId="an_demo"
        mode="LANDING"
        onSetMode={vi.fn()}
        profiles={PROFILES}
        selectedLanderProfileId="heavy_lander_8m"
        onSelectLanderProfileId={vi.fn()}
        landingScreeningMode="strict_scientific"
        onSetLandingScreeningMode={vi.fn()}
        landingResult={LANDING_ABSTAIN_RES}
        selectedCandidateId={null}
        onSelectCandidateId={vi.fn()}
        activeBaselineOverlay="lunaris_exact_footprint"
        onSetActiveBaselineOverlay={vi.fn()}
        isSubmittingLanding={false}
        onRunLandingOptimization={onRun}
        selectedRoverProfileId="standard_rover_illustrative"
        onSelectRoverProfileId={vi.fn()}
        roverStartPx={[140, 420]}
        roverDestPx={[680, 380]}
        roverPickTarget={null}
        onSetRoverPickTarget={vi.fn()}
        roverResult={null}
        isSubmittingRover={false}
        onRunRoverRoute={vi.fn()}
        onSwitchTo2D={vi.fn()}
        compatDraft={DEFAULT_MISSION_REQUIREMENTS}
        compatResult={null}
        gsdMPerPx={0.6}
        isCompatPending={false}
        onUpdateCompatDraft={vi.fn()}
        onAssessCompat={vi.fn()}
        theme="dark"
      />
    );

    expect(screen.getByText(/No Certified Official Landing Recommendations/i)).toBeTruthy();
    expect(screen.getByText(/False Accept: 28/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Run Landing Optimization/i }));
    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it("displays explicit UNAVAILABLE abstention state & UNKNOWN BLOCKED policy in ROVER mode", () => {
    render(
      <MissionNavigatorPanel
        analysisId="an_demo"
        mode="ROVER"
        onSetMode={vi.fn()}
        profiles={PROFILES}
        selectedLanderProfileId="heavy_lander_8m"
        onSelectLanderProfileId={vi.fn()}
        landingScreeningMode="strict_scientific"
        onSetLandingScreeningMode={vi.fn()}
        landingResult={null}
        selectedCandidateId={null}
        onSelectCandidateId={vi.fn()}
        activeBaselineOverlay="lunaris_exact_footprint"
        onSetActiveBaselineOverlay={vi.fn()}
        isSubmittingLanding={false}
        onRunLandingOptimization={vi.fn()}
        selectedRoverProfileId="standard_rover_illustrative"
        onSelectRoverProfileId={vi.fn()}
        roverStartPx={[140, 420]}
        roverDestPx={[680, 380]}
        roverPickTarget={null}
        onSetRoverPickTarget={vi.fn()}
        roverResult={ROVER_UNAVAILABLE_RES}
        isSubmittingRover={false}
        onRunRoverRoute={vi.fn()}
        onSwitchTo2D={vi.fn()}
        compatDraft={DEFAULT_MISSION_REQUIREMENTS}
        compatResult={null}
        gsdMPerPx={0.6}
        isCompatPending={false}
        onUpdateCompatDraft={vi.fn()}
        onAssessCompat={vi.fn()}
        theme="dark"
      />
    );

    expect(screen.getByText(/Route Unavailable \(UNAVAILABLE\)/i)).toBeTruthy();
    expect(screen.getByText("BLOCKED", { exact: true })).toBeTruthy();
    expect(screen.getByText(/endpoint preserved/i)).toBeTruthy();
  });

  it("renders SIMULATION exposure intervals, Sobol safeguards, and touchdown inspection", () => {
    const simMock: TouchdownSimulationResult = {
      result_id: "sim_mock1",
      analysis_id: "an_demo",
      revision_id: "rev_0000_ai_baseline",
      hazard_version: 1,
      simulation_cache_key: "sim_ck",
      cache_hit: false,
      ai_inference_reexecuted: false,
      profile: {},
      distribution: {
        distribution_id: "d2m",
        mean_x_m: 0,
        mean_y_m: 0,
        sigma_x_m: 2,
        sigma_y_m: 2,
        rho_xy: 0,
        orientation_sigma_deg: 0,
        nominal_orientation_deg: 0,
        seed: 42,
        sampling_method: "monte_carlo",
        sample_count: 1000,
        sobol_scramble_replicates: 4,
      },
      stage_mode: "two_stage",
      screening_sample_count: 1000,
      finalist_sample_count: 10000,
      sample_metadata: {},
      finalist_sample_metadata: null,
      screening_mode: "exploratory_mapped_only",
      outcome_status: "LIMITED_SCREENING_ONLY",
      gate_assessment: LANDING_ABSTAIN_RES.gate_assessment,
      candidates: [],
      exploratory_candidates: [
        {
          candidate_id: "cand_sim_1",
          risk_rank: 1,
          pareto_optimal: true,
          screening_classification: "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY",
          x_m: 100,
          y_m: 200,
          theta_deg: 0,
          center_px: [420, 420],
          center_lunar_lon_lat_deg: [30.77, 20.19],
          body_polygon_px: [],
          foot_polygons_px: [],
          buffered_polygon_px: [],
          nominal_evaluation: {
            candidate_id: "cand_sim_1",
            x_m: 100,
            y_m: 200,
            theta_deg: 0,
            feasible: true,
            reason_codes: [],
            nearest_obstacle_id: "b1",
            nominal_clearance_m: 18.2,
            buffered_clearance_m: 17.2,
            footprint_area_m2: 16,
            buffered_area_m2: 36,
            mapped_obstacle_intersection_m2: 0,
            mapped_obstacle_exposure_fraction: 0,
            foot_intersections: [],
            outside_observed_area_m2: 0,
            observed_coverage_fraction: 1,
            unknown_intersection_m2: 0,
            unknown_exposure_fraction: 0,
            terrain_stats: {
              terrain_available: true,
              elevation_min_m: -2630,
              elevation_max_m: -2629,
              elevation_range_m: 1,
              slope_mean_deg: 3.1,
              slope_max_deg: 4.5,
              roughness_max_m: 0.1,
              valid_terrain_fraction: 1,
              dem_native_gsd_m: 2,
              sampling_baseline_note: "DEM 2m",
            },
            boundary_contact_violation: false,
            constraint_checks: {},
          },
          exposure: {
            sample_count: 10000,
            h_count: 120,
            u_count: 30,
            h_only_count: 110,
            u_only_count: 20,
            h_and_u_count: 10,
            neither_count: 9860,
            h_or_u_count: 140,
            p_h: 0.012,
            p_u: 0.003,
            p_h_and_u: 0.001,
            p_h_or_u: 0.014,
            complement_neither_fraction: 0.986,
            complement_label: "Neither mapped event observed under the assumed scenario",
            slope_violation_count: 0,
            roughness_violation_count: 0,
            cause_counts: { body_collision: 90, foot_collision: 30 },
            intervals_applicable: true,
            intervals: {
              p_h_or_u: {
                estimate: 0.014,
                lower: 0.0119,
                upper: 0.0165,
                confidence_level: 0.95,
                event_count: 140,
                sample_count: 10000,
                method: "wilson_score",
                scope_note: "IID only",
              },
            },
            sobol_variability: null,
            clearance_quantiles: {
              min_m: 0.0,
              p05_m: 4.2,
              median_m: 18.1,
              p95_m: 22.4,
              max_m: 24.0,
              collision_frequency: 0.012,
              definition: "unbuffered",
              zero_clearance_note: "0.0 indicates contact only",
            },
          },
          dispersion_contours: [],
          full_sample_count: 10000,
          rendered_sample_count: 1,
          rendered_samples: [
            {
              sample_index: 7,
              dx_m: 1.5,
              dy_m: -0.8,
              dtheta_deg: 0,
              x_m: 101.5,
              y_m: 199.2,
              theta_deg: 0,
              px: [422, 421],
              event_h: true,
              event_u: false,
              event_category: "H_ONLY",
              nominal_clearance_m: 0.0,
              cause_flags: ["body_collision"],
            },
          ],
          convergence_trace: [],
          explanation: "Exploratory simulation",
        },
      ],
      pareto_frontier_ids: ["cand_sim_1"],
      sensitivity_runs: [],
      runtime_ms: 410,
      diagnostics: {},
      scientific_limitations: [],
      is_flight_certified: false,
      created_utc: "2026-12-09T00:00:00Z",
    };
    const onRun = vi.fn();
    render(
      <SimulationPanel
        analysisId="an_demo"
        profiles={PROFILES}
        selectedLanderProfileId="heavy_lander_8m"
        onSelectLanderProfileId={vi.fn()}
        landingScreeningMode="exploratory_mapped_only"
        onSetLandingScreeningMode={vi.fn()}
        simulationResult={simMock}
        selectedCandidateId="cand_sim_1"
        onSelectCandidateId={vi.fn()}
        selectedSampleIndex={7}
        onSelectSampleIndex={vi.fn()}
        isSubmitting={false}
        error={null}
        onRunSimulation={onRun}
        onSwitchTo2D={vi.fn()}
        theme="dark"
      />
    );
    expect(screen.getByText(/Full Simulated N=10,000/i)).toBeTruthy();
    expect(screen.getByText(/95% Wilson CI/i)).toBeTruthy();
    expect(screen.getByText(/Touchdown #7/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Run Conditional Touchdown Simulation/i }));
    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it("renders COMPARE abstained Baseline A without rewarding zero exposure", () => {
    const cmpMock: MissionComparisonResult = {
      result_id: "cmp_mock1",
      comparison_kind: "paired_baselines",
      analysis_id: "an_demo",
      revision_id: "rev_0000_ai_baseline",
      comparison_cache_key: "cmp_ck",
      cache_hit: false,
      ai_inference_reexecuted: false,
      evidence_compatible: true,
      compatibility_warnings: [],
      baseline_outcomes: [
        {
          method_id: "fixed_threshold",
          method_label: "Baseline A — Fixed-Threshold",
          candidate_domain_size: 100,
          positions_examined: 100,
          poses_examined: 100,
          nominal_accepted_positions: 0,
          nominal_retained_fraction: 0,
          retained_area_m2: 0,
          abstained: true,
          abstention_reason: "Accepted 0 cells",
          selected_pose_xy_theta: null,
          selected_pose_px: null,
          exact_nominal_violation: null,
          false_acceptance_against_mapped: 0,
          independent_false_low_hazard_rate: null,
          independent_reference_note: "No independent reference",
          p_h: null,
          p_u: null,
          p_h_or_u: null,
          p_h_and_u: null,
          exposure_summary: null,
          search_runtime_ms: 12,
          method_disclosures: [],
        },
      ],
      paired_differences: [
        {
          method_a: "LUNARIS Exact",
          method_b: "Baseline A (Fixed-Threshold)",
          comparable: false,
          reason: "METHOD_ABSTAINED_NO_CANDIDATES",
        },
      ],
      scientific_limitations: [],
      runtime_ms: 52,
      created_utc: "2026-12-09T00:00:00Z",
    };
    render(
      <MissionComparePanel
        analysisId="an_demo"
        profiles={PROFILES}
        selectedLanderProfileId="heavy_lander_8m"
        scenarios={[]}
        comparisonResult={cmpMock}
        isCreatingScenario={false}
        isSubmittingComparison={false}
        error={null}
        onCreateScenario={vi.fn()}
        onRunComparison={vi.fn()}
        theme="dark"
      />
    );
    expect(screen.getByText("ABSTAINED", { exact: true })).toBeTruthy();
    expect(screen.getByText(/never scored as 0%/i)).toBeTruthy();
    expect(screen.getByText(/METHOD_ABSTAINED_NO_CANDIDATES/i)).toBeTruthy();
  });

  it("renders Stage 06F capability matrix honestly & triggers synthetic/real height check", () => {
    const onCheckHeight = vi.fn();
    render(
      <AdvancedCapabilitiesCard
        analysisId="an_demo"
        capabilitiesData={{
          analysis_id: "an_demo",
          revision_id: "rev_0000_ai_baseline",
          capabilities: {
            stage: "06F-06G",
            operational_count: 0,
            total_count: 2,
            stereo_stack_probe: { ready: false },
            entries: {
              stereo_reconstruction: {
                capability_id: "stereo_reconstruction",
                display_name: "Calibrated Stereo DEM Reconstruction (ASP / ISIS)",
                implementation_status: "IMPLEMENTED_CAPABILITY_AND_CONTRACTS",
                validation_status: "UNSUPPORTED_PREREQUISITES",
                required_inputs: ["NASA ASP"],
                available_inputs: [],
                missing_inputs: ["NASA Ames Stereo Pipeline (`stereo` CLI)"],
                supported_operations: ["dependency_probe"],
                scientific_limitations: [],
                reason: "ASP / ISIS / SPICE stereo processing stack unavailable on Windows local host.",
                is_operational_for_apollo17: false,
              },
              height_aware_clearance: {
                capability_id: "height_aware_clearance",
                display_name: "Height-Aware Underbody Clearance",
                implementation_status: "IMPLEMENTED_STAGE06F",
                validation_status: "MISSING_REQUIRED_DATA",
                required_inputs: ["height_m != null"],
                available_inputs: [],
                missing_inputs: ["Validated individual boulder height estimates (`height_m = null`)"],
                supported_operations: ["HEIGHT_EVIDENCE_UNAVAILABLE abstention"],
                scientific_limitations: [],
                reason: "HEIGHT_EVIDENCE_UNAVAILABLE: individual boulder heights are null.",
                is_operational_for_apollo17: false,
              },
            },
          },
          residual_population: {},
          gate_audit: {},
        }}
        heightCheckResult={{
          status: "HEIGHT_UNCERTAINTY_OVERLAP",
          underbody_clearance_m: 1.5,
          vertical_clearance_verified: false,
          conservative_2d_preserved: true,
          geometry_or_solar_verified: true,
          terrain_compatible: true,
          checked_count: 2,
          counts: { uncertainty_overlap: 1 },
          scientific_limitations: [],
          reason: "Synthetic test fixture overlap.",
          is_synthetic: true,
        }}
        isCheckingHeight={false}
        onCheckHeightClearance={onCheckHeight}
        missionReport={null}
        isFetchingReport={false}
        onFetchMissionReport={vi.fn()}
        comparisonResult={null}
        simulationResult={null}
      />
    );
    expect(screen.getByText(/0\/2 real capabilities active/i)).toBeTruthy();
    expect(screen.getByText(/ASP \/ ISIS \/ SPICE stereo processing stack unavailable/i)).toBeTruthy();
    expect(screen.getByText(/SYNTHETIC NON-LUNAR/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Check Real Data/i }));
    expect(onCheckHeight).toHaveBeenCalledWith(1.5, false);
  });
});
