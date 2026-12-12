"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  Compass,
  Crosshair,
  Footprints,
  GitCompare,
  Loader2,
  MapPin,
  Navigation,
  Rocket,
  ShieldAlert,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { MissionCompatibilityPanel } from "@/components/scientific/MissionCompatibilityPanel";
import { AdvancedCapabilitiesCard } from "@/components/mission/AdvancedCapabilitiesCard";
import { MissionComparePanel } from "@/components/mission/MissionComparePanel";
import { SimulationPanel } from "@/components/mission/SimulationPanel";
import { AvailabilityBadge, Button, ErrorBanner, MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type {
  BuiltinMissionProfile,
  HeightClearanceCheckResult,
  LandingCandidateRecord,
  LandingOptimizationResult,
  LandingOptimizeRequestPayload,
  MissionCapabilitiesResponse,
  MissionComparisonRequestPayload,
  MissionComparisonResult,
  MissionReportBundle,
  MissionRequirementsInput,
  MissionScenarioCreatePayload,
  MissionScenarioRecord,
  NavigatorMissionMode,
  RoverRouteRequestPayload,
  RoverRouteResult,
  SimulationRunRequestPayload,
  TouchdownSimulationResult,
} from "@/types/lunaris";

export function MissionNavigatorPanel({
  analysisId,
  mode,
  onSetMode,
  profiles,
  selectedLanderProfileId,
  onSelectLanderProfileId,
  landingScreeningMode,
  onSetLandingScreeningMode,
  landingResult,
  selectedCandidateId,
  onSelectCandidateId,
  activeBaselineOverlay,
  onSetActiveBaselineOverlay,
  isSubmittingLanding,
  landingError,
  onRunLandingOptimization,
  selectedRoverProfileId,
  onSelectRoverProfileId,
  roverStartPx,
  roverDestPx,
  roverPickTarget,
  onSetRoverPickTarget,
  roverResult,
  isSubmittingRover,
  roverError,
  onRunRoverRoute,
  onSwitchTo2D,
  compatDraft,
  compatResult,
  gsdMPerPx,
  isCompatPending,
  compatError,
  onUpdateCompatDraft,
  onAssessCompat,
  simulationResult,
  selectedSimCandidateId,
  onSelectSimCandidateId,
  selectedSampleIndex,
  onSelectSampleIndex,
  isSubmittingSimulation,
  simulationError,
  onRunSimulation,
  scenarios,
  comparisonResult,
  isCreatingScenario,
  isSubmittingComparison,
  comparisonError,
  onCreateScenario,
  onDuplicateScenario,
  onRunComparison,
  missionCapabilities,
  heightCheckResult,
  isCheckingHeight,
  heightError,
  onCheckHeightClearance,
  missionReport,
  isFetchingReport,
  onFetchMissionReport,
  theme,
}: {
  analysisId: string | null;
  mode: NavigatorMissionMode;
  onSetMode: (m: NavigatorMissionMode) => void;
  profiles: BuiltinMissionProfile[];
  selectedLanderProfileId: string;
  onSelectLanderProfileId: (id: string) => void;
  landingScreeningMode: "strict_scientific" | "exploratory_mapped_only";
  onSetLandingScreeningMode: (m: "strict_scientific" | "exploratory_mapped_only") => void;
  landingResult?: LandingOptimizationResult | null;
  selectedCandidateId: string | null;
  onSelectCandidateId: (id: string | null) => void;
  activeBaselineOverlay: "lunaris_exact_footprint" | "fixed_threshold" | "centre_point";
  onSetActiveBaselineOverlay: (m: "lunaris_exact_footprint" | "fixed_threshold" | "centre_point") => void;
  isSubmittingLanding: boolean;
  landingError?: string | null;
  onRunLandingOptimization: (payload: LandingOptimizeRequestPayload) => void;
  selectedRoverProfileId: string;
  onSelectRoverProfileId: (id: string) => void;
  roverStartPx: [number, number] | null;
  roverDestPx: [number, number] | null;
  roverPickTarget: "start" | "destination" | null;
  onSetRoverPickTarget: (target: "start" | "destination" | null) => void;
  roverResult?: RoverRouteResult | null;
  isSubmittingRover: boolean;
  roverError?: string | null;
  onRunRoverRoute: (payload: RoverRouteRequestPayload) => void;
  onSwitchTo2D: () => void;
  compatDraft: MissionRequirementsInput;
  compatResult?: Record<string, unknown> | null;
  gsdMPerPx: number | null;
  isCompatPending: boolean;
  compatError?: string | null;
  onUpdateCompatDraft: (p: Partial<MissionRequirementsInput>) => void;
  onAssessCompat: (req: MissionRequirementsInput) => void;
  simulationResult?: TouchdownSimulationResult | null;
  selectedSimCandidateId?: string | null;
  onSelectSimCandidateId?: (id: string | null) => void;
  selectedSampleIndex?: number | null;
  onSelectSampleIndex?: (idx: number | null) => void;
  isSubmittingSimulation?: boolean;
  simulationError?: string | null;
  onRunSimulation?: (payload: SimulationRunRequestPayload) => void;
  scenarios?: MissionScenarioRecord[];
  comparisonResult?: MissionComparisonResult | null;
  isCreatingScenario?: boolean;
  isSubmittingComparison?: boolean;
  comparisonError?: string | null;
  onCreateScenario?: (payload: MissionScenarioCreatePayload) => void;
  onDuplicateScenario?: (scenarioId: string, label: string) => void;
  onRunComparison?: (payload: MissionComparisonRequestPayload) => void;
  missionCapabilities?: MissionCapabilitiesResponse | null;
  heightCheckResult?: HeightClearanceCheckResult | null;
  isCheckingHeight?: boolean;
  heightError?: string | null;
  onCheckHeightClearance?: (underbodyM: number, useSyntheticFixture: boolean) => void;
  missionReport?: MissionReportBundle | null;
  isFetchingReport?: boolean;
  onFetchMissionReport?: () => void;
  theme: "dark" | "light";
}) {
  const landerProfiles = useMemo(() => profiles.filter((p) => p.mission_kind === "lander"), [profiles]);
  const roverProfiles = useMemo(() => profiles.filter((p) => p.mission_kind === "rover"), [profiles]);

  const activeLanderPreset =
    landerProfiles.find((p) => p.profile_id === selectedLanderProfileId) ?? landerProfiles[0];
  const activeRoverPreset =
    roverProfiles.find((p) => p.profile_id === selectedRoverProfileId) ?? roverProfiles[0];

  // Editable spacecraft overrides synced cleanly without rerunning AI
  const [useCustomLander, setUseCustomLander] = useState(false);
  const [customWidthM, setCustomWidthM] = useState(4.0);
  const [customLengthM, setCustomLengthM] = useState(4.0);
  const [customMarginM, setCustomMarginM] = useState(1.0);
  const [customSlopeDeg, setCustomSlopeDeg] = useState(10.0);
  const [customMinObsM, setCustomMinObsM] = useState(2.0);
  const [previewThetaDeg, setPreviewThetaDeg] = useState(0);

  const [roverSlopeDeg, setRoverSlopeDeg] = useState<number | null>(null);
  const [roverClearanceM, setRoverClearanceM] = useState<number | null>(null);
  const [allowExploratoryRover, setAllowExploratoryRover] = useState(false);

  const effWidth = useCustomLander ? customWidthM : activeLanderPreset?.body_width_m ?? 4.0;
  const effLength = useCustomLander ? customLengthM : activeLanderPreset?.body_length_m ?? 4.0;
  const effMargin = useCustomLander ? customMarginM : activeLanderPreset?.horizontal_clearance_margin_m ?? 1.0;
  const effSlope = useCustomLander ? customSlopeDeg : activeLanderPreset?.max_slope_deg ?? 10.0;
  const effMinObs = useCustomLander ? customMinObsM : activeLanderPreset?.min_hazardous_obstacle_m ?? 2.0;

  const displayCandidates: LandingCandidateRecord[] = useMemo(() => {
    if (!landingResult) return [];
    return landingResult.candidates.length > 0
      ? landingResult.candidates
      : landingResult.exploratory_candidates;
  }, [landingResult]);

  const activeCandidate =
    displayCandidates.find((c) => c.candidate_id === selectedCandidateId) ?? displayCandidates[0] ?? null;

  const elevChartData = useMemo(() => {
    if (!roverResult || !roverResult.elevation_profile_m.length) return [];
    return roverResult.elevation_profile_m.map((elev, idx) => ({
      idx,
      elev: elev ?? undefined,
    }));
  }, [roverResult]);

  const isDark = theme === "dark";

  return (
    <div className="flex flex-col gap-3">
      {/* Mode Selector: LANDING | FOOTPRINT | ROVER */}
      <PanelCard>
        <SectionHeader
          title="Stage 06 LUNARIS Navigator"
          subtitle="Deterministic footprint optimization & A* rover pathfinding (No Stage 02 re-run)"
          action={<Compass className="h-4 w-4 text-[var(--accent-primary)]" />}
        />
        <div className="p-2.5">
          <div className="grid grid-cols-5 gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 text-[10px] font-medium">
            {(["LANDING", "FOOTPRINT", "ROVER", "SIMULATION", "COMPARE"] as NavigatorMissionMode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => onSetMode(m)}
                className={`flex items-center justify-center gap-0.5 rounded px-1 py-1.5 transition-colors ${
                  mode === m
                    ? "bg-[var(--accent-primary)]/20 text-[var(--accent-primary)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {m === "LANDING" && <Rocket className="h-3 w-3 shrink-0" />}
                {m === "FOOTPRINT" && <Footprints className="h-3 w-3 shrink-0" />}
                {m === "ROVER" && <Navigation className="h-3 w-3 shrink-0" />}
                {m === "SIMULATION" && <Crosshair className="h-3 w-3 shrink-0" />}
                {m === "COMPARE" && <GitCompare className="h-3 w-3 shrink-0" />}
                <span className="truncate">{m === "SIMULATION" ? "SIM" : m}</span>
              </button>
            ))}
          </div>

          <div className="mt-2 rounded border border-[var(--hazard-caution)]/40 bg-[var(--hazard-caution)]/10 px-2 py-1.5 text-[10px] text-[var(--status-amber-text)]">
            Illustrative engineering profiles only. EXP-C G1 fallback & missing height_m (`null`) remain active;
            recommendations are NOT flight certification or safe-landing guarantees.
          </div>
        </div>
      </PanelCard>

      {/* LANDING & FOOTPRINT PANELS */}
      {(mode === "LANDING" || mode === "FOOTPRINT") && (
        <>
          <PanelCard>
            <SectionHeader
              title="Spacecraft Configuration (Illustrative)"
              subtitle="Exact Shapely 2D body + landing-foot + clearance envelope"
              action={<Footprints className="h-4 w-4 text-[var(--accent-primary)]" />}
            />
            <div className="space-y-2.5 p-3 text-xs">
              <div>
                <label className="mb-1 block text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  Illustrative Lander Preset
                </label>
                <select
                  aria-label="Illustrative Lander Preset"
                  value={selectedLanderProfileId}
                  onChange={(e) => {
                    const pid = e.target.value;
                    onSelectLanderProfileId(pid);
                    const p = landerProfiles.find((x) => x.profile_id === pid);
                    if (p) {
                      setCustomWidthM(p.body_width_m ?? 4.0);
                      setCustomLengthM(p.body_length_m ?? 4.0);
                      setCustomMarginM(p.horizontal_clearance_margin_m ?? 1.0);
                      setCustomSlopeDeg(p.max_slope_deg);
                      setCustomMinObsM(p.min_hazardous_obstacle_m);
                    }
                  }}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1.5 text-xs text-[var(--text-primary)]"
                >
                  {landerProfiles.map((p) => (
                    <option key={p.profile_id} value={p.profile_id}>
                      {p.display_name}
                    </option>
                  ))}
                </select>
              </div>

              <label className="flex items-center gap-2 text-[11px] text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={useCustomLander}
                  onChange={(e) => setUseCustomLander(e.target.checked)}
                />
                Customize illustrative spacecraft dimensions & slope limits
              </label>

              {useCustomLander && (
                <div className="grid grid-cols-2 gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2">
                  <div>
                    <label className="block text-[10px] text-[var(--text-secondary)]">Body Width (m)</label>
                    <input
                      type="number"
                      step={0.5}
                      min={0.5}
                      max={40}
                      value={customWidthM}
                      onChange={(e) => setCustomWidthM(Number(e.target.value) || 2)}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-[var(--text-secondary)]">Body Length (m)</label>
                    <input
                      type="number"
                      step={0.5}
                      min={0.5}
                      max={40}
                      value={customLengthM}
                      onChange={(e) => setCustomLengthM(Number(e.target.value) || 2)}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-[var(--text-secondary)]">Clearance Margin (m)</label>
                    <input
                      type="number"
                      step={0.25}
                      min={0}
                      max={20}
                      value={customMarginM}
                      onChange={(e) => setCustomMarginM(Number(e.target.value) || 0)}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] text-[var(--text-secondary)]">Max DEM Slope (deg)</label>
                    <input
                      type="number"
                      step={1}
                      min={1}
                      max={45}
                      value={customSlopeDeg}
                      onChange={(e) => setCustomSlopeDeg(Number(e.target.value) || 8)}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                    />
                  </div>
                  <div className="col-span-2">
                    <label className="block text-[10px] text-[var(--text-secondary)]">
                      Min Hazardous Obstacle (m) {gsdMPerPx ? `(${(customMinObsM / gsdMPerPx).toFixed(1)} px)` : ""}
                    </label>
                    <input
                      type="number"
                      step={0.2}
                      min={0.2}
                      max={20}
                      value={customMinObsM}
                      onChange={(e) => setCustomMinObsM(Number(e.target.value) || 1)}
                      className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                    />
                  </div>
                </div>
              )}

              {/* True-Scale Top-Down SVG Footprint Preview */}
              <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-2">
                <div className="mb-1 flex items-center justify-between text-[10px] text-[var(--text-secondary)]">
                  <span>
                    Envelope ({effWidth.toFixed(1)}x{effLength.toFixed(1)}m + {effMargin.toFixed(1)}m • ≤{effSlope}° • obs≥{effMinObs}m)
                  </span>
                  <span className="font-mono-tech text-[var(--accent-primary)]">{previewThetaDeg} deg</span>
                </div>
                <svg viewBox="-12 -12 24 24" className="mx-auto h-28 w-full max-w-[210px]">
                  <rect x="-12" y="-12" width="24" height="24" fill="none" stroke="rgba(147,164,184,0.16)" strokeWidth="0.1" />
                  <line x1="-12" y1="0" x2="12" y2="0" stroke="rgba(147,164,184,0.16)" strokeWidth="0.08" />
                  <line x1="0" y1="-12" x2="0" y2="12" stroke="rgba(147,164,184,0.16)" strokeWidth="0.08" />
                  {(() => {
                    const maxDim = Math.max(effWidth, effLength) + effMargin * 2;
                    const scale = maxDim > 0 ? Math.min(1.0, 16 / maxDim) : 1.0;
                    const bw = effWidth * scale;
                    const bl = effLength * scale;
                    const bm = effMargin * scale;
                    return (
                      <g transform={`rotate(${-previewThetaDeg})`}>
                        <rect
                          x={-bw / 2 - bm}
                          y={-bl / 2 - bm}
                          width={bw + bm * 2}
                          height={bl + bm * 2}
                          rx={bm}
                          fill="rgba(233, 196, 106, 0.12)"
                          stroke="#e9c46a"
                          strokeDasharray="0.5 0.4"
                          strokeWidth="0.18"
                        />
                        <rect
                          x={-bw / 2}
                          y={-bl / 2}
                          width={bw}
                          height={bl}
                          fill="rgba(66, 217, 245, 0.2)"
                          stroke="#42d9f5"
                          strokeWidth="0.22"
                        />
                        {[
                          [-bw / 2 - 0.35 * scale, -bl / 2 - 0.35 * scale],
                          [bw / 2 + 0.35 * scale, -bl / 2 - 0.35 * scale],
                          [-bw / 2 - 0.35 * scale, bl / 2 + 0.35 * scale],
                          [bw / 2 + 0.35 * scale, bl / 2 + 0.35 * scale],
                        ].map(([fx, fy], idx) => (
                          <circle
                            key={idx}
                            cx={fx}
                            cy={fy}
                            r={0.32 * scale}
                            fill="#9275ff"
                            stroke="#edf2f7"
                            strokeWidth="0.08"
                          />
                        ))}
                        <line x1="0" y1="0" x2={bw / 2 + 1.2 * scale} y2="0" stroke="#42d9f5" strokeWidth="0.2" />
                      </g>
                    );
                  })()}
                </svg>
                <div className="mt-1 flex items-center gap-2 text-[10px]">
                  <span className="text-[var(--text-secondary)]">Preview Orientation:</span>
                  <input
                    aria-label="Preview orientation degrees"
                    type="range"
                    min={0}
                    max={345}
                    step={15}
                    value={previewThetaDeg}
                    onChange={(e) => setPreviewThetaDeg(Number(e.target.value))}
                    className="flex-1 accent-[var(--accent-primary)]"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  Scientific Gate Mode
                </label>
                <select
                  aria-label="Scientific Gate Mode"
                  value={landingScreeningMode}
                  onChange={(e) =>
                    onSetLandingScreeningMode(e.target.value as "strict_scientific" | "exploratory_mapped_only")
                  }
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1.5 text-xs"
                >
                  <option value="strict_scientific">Strict Scientific (Abstain on G1/G2 gaps)</option>
                  <option value="exploratory_mapped_only">Exploratory Mapped-Obstacle Screening Only</option>
                </select>
              </div>

              {landingError && <ErrorBanner title="Landing Request Failed" detail={landingError} />}

              <Button
                size="sm"
                variant="primary"
                className="w-full"
                disabled={!analysisId || isSubmittingLanding}
                onClick={() => {
                  onSwitchTo2D();
                  onRunLandingOptimization({
                    profile_id: useCustomLander ? null : selectedLanderProfileId,
                    custom_profile: useCustomLander
                      ? {
                          profile_id: "custom_lander_ui",
                          display_name: "Custom Lander UI (Illustrative)",
                          body_width_m: customWidthM,
                          body_length_m: customLengthM,
                          horizontal_clearance_margin_m: customMarginM,
                          max_slope_deg: customSlopeDeg,
                          min_hazardous_obstacle_m: customMinObsM,
                        }
                      : null,
                    screening_mode: landingScreeningMode,
                    search_settings: {
                      position_step_m: 4.0,
                      orientation_step_deg: 30.0,
                      top_k: 5,
                      max_exact_checks: 1200,
                    },
                  });
                }}
              >
                {isSubmittingLanding ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Rocket className="h-3.5 w-3.5" />}
                {isSubmittingLanding ? "Submitting Screening Job..." : "Run Landing Optimization"}
              </Button>
            </div>
          </PanelCard>

          {/* Landing Screening Output & Abstention / Candidate Inspector */}
          {landingResult && (
            <>
              <PanelCard>
                <SectionHeader
                  title="Landing Gate & Screening Result"
                  subtitle={`Rev ${landingResult.revision_id} • h${landingResult.hazard_version} • ${landingResult.cache_hit ? "Cache HIT" : "Fresh Compute"}`}
                  action={<AvailabilityBadge status={landingResult.outcome_status} />}
                />
                <div className="space-y-2 p-3 text-xs">
                  {landingResult.stale && (
                    <div className="rounded border border-[#E9C46A]/60 bg-[#E9C46A]/15 p-2 text-[10px] text-[#E9C46A]">
                      <AlertTriangle className="mr-1 inline h-3 w-3" />
                      <strong>STALE RESULT ({landingResult.revision_id}):</strong> Revision or hazard thresholds changed since this landing run. Recompute above for current outputs.
                    </div>
                  )}
                  {landingResult.candidates.length === 0 && (
                    <div className="rounded border border-[var(--hazard-caution)]/40 bg-[var(--hazard-caution)]/10 p-2 text-[11px] text-[var(--status-amber-text)]">
                      <div className="flex items-center gap-1.5 font-semibold">
                        <ShieldAlert className="h-3.5 w-3.5" />
                        No Certified Official Landing Recommendations
                      </div>
                      <p className="mt-1">
                        {String(landingResult.search_diagnostics?.abstention_summary ?? landingResult.gate_assessment.blocking_reasons[0] ?? "Abstained under current evidence constraints.")}
                      </p>
                    </div>
                  )}

                  {displayCandidates.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                        {landingResult.candidates.length > 0
                          ? `Deterministic Candidates (${displayCandidates.length})`
                          : `Exploratory Mapped-Only Poses (${displayCandidates.length} — Not G1 Certified)`}
                      </div>
                      <div className="flex flex-col gap-1">
                        {displayCandidates.map((cand) => {
                          const isSel = activeCandidate?.candidate_id === cand.candidate_id;
                          return (
                            <button
                              key={cand.candidate_id}
                              type="button"
                              onClick={() => onSelectCandidateId(cand.candidate_id)}
                              className={`flex items-center justify-between rounded border px-2 py-1.5 text-left font-mono-tech text-[11px] ${
                                isSel
                                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/10 text-[var(--text-primary)]"
                                  : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                              }`}
                            >
                              <span>
                                #{cand.rank} • ({cand.evaluation.x_m.toFixed(0)}, {cand.evaluation.y_m.toFixed(0)},{" "}
                                {cand.evaluation.theta_deg.toFixed(0)}°)
                              </span>
                              <span className="text-[10px] text-[var(--accent-primary)]">
                                {cand.evaluation.nominal_clearance_m.toFixed(1)} m clear
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {activeCandidate && (
                    <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
                      <MetricRow
                        label="Pose (theta)"
                        value={`${activeCandidate.evaluation.theta_deg.toFixed(1)} deg`}
                        mono
                      />
                      <MetricRow
                        label="Lunar Coords"
                        value={
                          activeCandidate.center_lunar_lon_lat_deg
                            ? `${activeCandidate.center_lunar_lon_lat_deg[1].toFixed(5)} N, ${activeCandidate.center_lunar_lon_lat_deg[0].toFixed(5)} E`
                            : "Image-Local (Tier B)"
                        }
                        mono
                      />
                      <MetricRow
                        label="Min Nominal Clearance"
                        value={`${activeCandidate.evaluation.nominal_clearance_m.toFixed(2)} m`}
                        mono
                      />
                      <MetricRow
                        label="Mapped Overlap / Unknown"
                        value={`${activeCandidate.evaluation.mapped_obstacle_intersection_m2.toFixed(2)} m² / ${(activeCandidate.evaluation.unknown_exposure_fraction * 100).toFixed(1)}%`}
                        mono
                      />
                      <MetricRow
                        label="DEM Slope Max (2m)"
                        value={
                          activeCandidate.evaluation.terrain_stats.slope_max_deg !== null
                            ? `${activeCandidate.evaluation.terrain_stats.slope_max_deg.toFixed(2)} deg`
                            : "Unavailable"
                        }
                        mono
                      />
                      <p className="mt-1 rounded bg-[var(--bg-elevated)] p-2 text-[10px] leading-relaxed text-[var(--text-secondary)]">
                        {activeCandidate.explanation}
                      </p>
                    </div>
                  )}
                </div>
              </PanelCard>

              {/* Baseline Method Comparison (Task 29) */}
              <PanelCard>
                <SectionHeader
                  title="Baseline Method Comparison"
                  subtitle="Identical boulders, bounds, profile & exact footprint audit (No simulated % reduction)"
                  action={<GitCompare className="h-4 w-4 text-[var(--accent-secondary)]" />}
                />
                <div className="space-y-2 p-3 text-[11px]">
                  <div className="flex flex-wrap gap-1">
                    {landingResult.baselines.map((b) => (
                      <button
                        key={b.method_id}
                        type="button"
                        onClick={() => onSetActiveBaselineOverlay(b.method_id)}
                        className={`rounded border px-2 py-1 text-[10px] font-medium ${
                          activeBaselineOverlay === b.method_id
                            ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/15 text-[var(--accent-primary)]"
                            : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)]"
                        }`}
                      >
                        {b.method_id === "fixed_threshold"
                          ? "Baseline A: Fixed"
                          : b.method_id === "centre_point"
                          ? "Baseline B: Centre"
                          : "LUNARIS Exact"}
                      </button>
                    ))}
                  </div>

                  <div className="space-y-1.5">
                    {landingResult.baselines.map((b) => (
                      <div
                        key={b.method_id}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2 font-mono-tech text-[10px]"
                      >
                        <div className="font-sans text-[11px] font-medium text-[var(--text-primary)]">{b.method_label}</div>
                        <div className="mt-1 flex flex-wrap justify-between gap-2 text-[var(--text-secondary)]">
                          <span>Accepted: {b.method_accepted_positions}</span>
                          <span>Exact Valid: {b.exact_feasible_verified}</span>
                          <span className={b.false_acceptance_count > 0 ? "text-[var(--status-red-text)]" : ""}>
                            False Accept: {b.false_acceptance_count}
                          </span>
                          <span>Retained: {(b.retained_candidate_fraction * 100).toFixed(1)}%</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </PanelCard>
            </>
          )}
        </>
      )}

      {/* ROVER PATHFINDER PANEL (Stage 06C) */}
      {mode === "ROVER" && (
        <>
          <PanelCard>
            <SectionHeader
              title="LUNARIS PATHFINDER (Rover A*)"
              subtitle="Circular-inflated obstacles, UNKNOWN blocked by default, segment verified"
              action={<Navigation className="h-4 w-4 text-[var(--accent-primary)]" />}
            />
            <div className="space-y-2.5 p-3 text-xs">
              <div>
                <label className="mb-1 block text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                  Illustrative Rover Profile
                </label>
                <select
                  aria-label="Illustrative Rover Profile"
                  value={selectedRoverProfileId}
                  onChange={(e) => onSelectRoverProfileId(e.target.value)}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1.5 text-xs"
                >
                  {roverProfiles.map((p) => (
                    <option key={p.profile_id} value={p.profile_id}>
                      {p.display_name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[10px] text-[var(--text-secondary)]">Horizontal Margin (m)</label>
                  <input
                    type="number"
                    step={0.25}
                    min={0}
                    max={10}
                    value={roverClearanceM ?? activeRoverPreset?.horizontal_clearance_m ?? 0.5}
                    onChange={(e) => setRoverClearanceM(Number(e.target.value))}
                    className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 font-mono-tech text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-[var(--text-secondary)]">Max DEM Slope (deg)</label>
                  <input
                    type="number"
                    step={1}
                    min={1}
                    max={40}
                    value={roverSlopeDeg ?? activeRoverPreset?.max_slope_deg ?? 12}
                    onChange={(e) => setRoverSlopeDeg(Number(e.target.value))}
                    className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 font-mono-tech text-xs"
                  />
                </div>
              </div>

              {/* Start / Destination Picker on 2D Regional Canvas */}
              <div className="space-y-1.5 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-tech text-[10px]">
                    Start px: {roverStartPx ? `${roverStartPx[0].toFixed(0)}, ${roverStartPx[1].toFixed(0)}` : "Unset"}
                  </span>
                  <Button
                    size="xs"
                    variant={roverPickTarget === "start" ? "primary" : "secondary"}
                    onClick={() => {
                      onSwitchTo2D();
                      onSetRoverPickTarget(roverPickTarget === "start" ? null : "start");
                    }}
                  >
                    <Crosshair className="h-3 w-3" />
                    {roverPickTarget === "start" ? "Click 2D Map..." : "Pick Start"}
                  </Button>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-tech text-[10px]">
                    Goal px: {roverDestPx ? `${roverDestPx[0].toFixed(0)}, ${roverDestPx[1].toFixed(0)}` : "Unset"}
                  </span>
                  <Button
                    size="xs"
                    variant={roverPickTarget === "destination" ? "primary" : "secondary"}
                    onClick={() => {
                      onSwitchTo2D();
                      onSetRoverPickTarget(roverPickTarget === "destination" ? null : "destination");
                    }}
                  >
                    <MapPin className="h-3 w-3" />
                    {roverPickTarget === "destination" ? "Click 2D Map..." : "Pick Dest"}
                  </Button>
                </div>
              </div>

              <label className="flex items-center gap-2 text-[11px] text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={allowExploratoryRover}
                  onChange={(e) => setAllowExploratoryRover(e.target.checked)}
                />
                Allow exploratory mapped-only path under G1=NOT_PASSED (UNKNOWN stays BLOCKED)
              </label>

              {roverError && <ErrorBanner title="Rover Planning Failed" detail={roverError} />}

              <Button
                size="sm"
                variant="primary"
                className="w-full"
                disabled={!analysisId || isSubmittingRover || !roverStartPx || !roverDestPx}
                onClick={() => {
                  if (!roverStartPx || !roverDestPx) return;
                  onSwitchTo2D();
                  const useCustom = roverClearanceM !== null || roverSlopeDeg !== null;
                  onRunRoverRoute({
                    profile_id: useCustom ? null : selectedRoverProfileId,
                    custom_profile: useCustom
                      ? {
                          profile_id: selectedRoverProfileId,
                          display_name: activeRoverPreset?.display_name ?? "Custom Rover",
                          rover_width_m: activeRoverPreset?.rover_width_m ?? 1.2,
                          rover_length_m: activeRoverPreset?.rover_length_m ?? 1.8,
                          horizontal_clearance_m: roverClearanceM ?? activeRoverPreset?.horizontal_clearance_m ?? 0.5,
                          min_hazardous_obstacle_m: activeRoverPreset?.min_hazardous_obstacle_m ?? 2.0,
                          max_slope_deg: roverSlopeDeg ?? activeRoverPreset?.max_slope_deg ?? 12.0,
                        }
                      : null,
                    start: { px: roverStartPx[0], py: roverStartPx[1] },
                    destination: { px: roverDestPx[0], py: roverDestPx[1] },
                    allow_exploratory_mapped_only: allowExploratoryRover,
                  });
                }}
              >
                {isSubmittingRover ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Navigation className="h-3.5 w-3.5" />}
                {isSubmittingRover ? "Running A* Planner..." : "Plan A* Rover Route"}
              </Button>
            </div>
          </PanelCard>

          {roverResult && (
            <PanelCard>
              <SectionHeader
                title="Rover Pathfinding Result"
                subtitle={`Expanded ${roverResult.expanded_grid_nodes} nodes • ${roverResult.cache_hit ? "Cache HIT" : "Fresh A*"}`}
                action={<AvailabilityBadge status={roverResult.status} />}
              />
              <div className="space-y-2 p-3 text-xs">
                {roverResult.stale && (
                  <div className="rounded border border-[#E9C46A]/60 bg-[#E9C46A]/15 p-2 text-[10px] text-[#E9C46A]">
                    <AlertTriangle className="mr-1 inline h-3 w-3" />
                    <strong>STALE ROUTE ({roverResult.revision_id}):</strong> Revision or hazard thresholds changed since planning.
                  </div>
                )}
                {!roverResult.feasible && (
                  <div className="rounded border border-[var(--hazard-high)]/40 bg-[var(--hazard-high)]/10 p-2 text-[11px] text-[var(--status-red-text)]">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Route Unavailable ({roverResult.status})
                    </div>
                    <p className="mt-1">{roverResult.explanation}</p>
                  </div>
                )}

                <MetricRow
                  label="Route Length"
                  value={roverResult.route_length_m !== null ? `${roverResult.route_length_m.toFixed(2)} m` : "Unavailable"}
                  mono
                />
                <MetricRow
                  label="Straight Distance"
                  value={`${roverResult.straight_line_distance_m.toFixed(2)} m`}
                  mono
                />
                <MetricRow
                  label="Min Mapped Clearance"
                  value={
                    roverResult.min_mapped_obstacle_clearance_m !== null
                      ? `${roverResult.min_mapped_obstacle_clearance_m.toFixed(2)} m`
                      : "N/A"
                  }
                  mono
                />
                <MetricRow
                  label="Max DEM Slope"
                  value={roverResult.slope_max_deg !== null ? `${roverResult.slope_max_deg.toFixed(2)} deg` : "Unavailable"}
                  mono
                />
                <MetricRow
                  label="Unknown Terrain Policy"
                  value={`${String(roverResult.traversability_grid_meta?.unknown_terrain_policy ?? "BLOCKED")}`}
                  mono
                />

                {elevChartData.length > 0 && (
                  <div className="pt-1">
                    <div className="mb-1 text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                      DEM Elevation Profile Along Route (m)
                    </div>
                    <div className="h-32 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={elevChartData}>
                          <CartesianGrid stroke={isDark ? "#263344" : "#cbd5e1"} strokeDasharray="3 3" />
                          <XAxis dataKey="idx" tick={{ fill: isDark ? "#93a4b8" : "#475569", fontSize: 10 }} />
                          <YAxis
                            domain={["auto", "auto"]}
                            tick={{ fill: isDark ? "#93a4b8" : "#475569", fontSize: 10 }}
                            width={46}
                          />
                          <Tooltip />
                          <Area
                            type="monotone"
                            dataKey="elev"
                            stroke={isDark ? "#42d9f5" : "#0284c7"}
                            fill={isDark ? "#42d9f5" : "#0284c7"}
                            fillOpacity={0.22}
                            isAnimationActive={false}
                            connectNulls={false}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                <p className="rounded bg-[var(--bg-elevated)] p-2 text-[10px] leading-relaxed text-[var(--text-secondary)]">
                  {roverResult.scientific_limitations.join(" ")}
                </p>
              </div>
            </PanelCard>
          )}
        </>
      )}

      {/* SIMULATION PANEL (Stage 06D) */}
      {mode === "SIMULATION" && (
        <SimulationPanel
          analysisId={analysisId}
          profiles={profiles}
          selectedLanderProfileId={selectedLanderProfileId}
          onSelectLanderProfileId={onSelectLanderProfileId}
          landingScreeningMode={landingScreeningMode}
          onSetLandingScreeningMode={onSetLandingScreeningMode}
          simulationResult={simulationResult ?? null}
          selectedCandidateId={selectedSimCandidateId ?? null}
          onSelectCandidateId={(id) => onSelectSimCandidateId?.(id)}
          selectedSampleIndex={selectedSampleIndex ?? null}
          onSelectSampleIndex={(idx) => onSelectSampleIndex?.(idx)}
          isSubmitting={Boolean(isSubmittingSimulation)}
          error={simulationError}
          onRunSimulation={(payload) => onRunSimulation?.(payload)}
          onSwitchTo2D={onSwitchTo2D}
          theme={theme}
        />
      )}

      {/* COMPARE PANEL (Stage 06E) */}
      {mode === "COMPARE" && (
        <MissionComparePanel
          analysisId={analysisId}
          profiles={profiles}
          selectedLanderProfileId={selectedLanderProfileId}
          scenarios={scenarios ?? []}
          comparisonResult={comparisonResult ?? null}
          isCreatingScenario={Boolean(isCreatingScenario)}
          isSubmittingComparison={Boolean(isSubmittingComparison)}
          error={comparisonError}
          onCreateScenario={(payload) => onCreateScenario?.(payload)}
          onDuplicateScenario={(sid, lbl) => onDuplicateScenario?.(sid, lbl)}
          onRunComparison={(payload) => onRunComparison?.(payload)}
          theme={theme}
        />
      )}

      {/* Stage 06F & 06G Advanced Capability Discovery, Optional Height Screening, Report & Takeaways */}
      <AdvancedCapabilitiesCard
        analysisId={analysisId}
        capabilitiesData={missionCapabilities ?? null}
        heightCheckResult={heightCheckResult ?? null}
        isCheckingHeight={Boolean(isCheckingHeight)}
        heightError={heightError}
        onCheckHeightClearance={(m, syn) => onCheckHeightClearance?.(m, syn)}
        missionReport={missionReport ?? null}
        isFetchingReport={Boolean(isFetchingReport)}
        onFetchMissionReport={() => onFetchMissionReport?.()}
        comparisonResult={comparisonResult ?? null}
        simulationResult={simulationResult ?? null}
      />

      {/* Preserve existing Quick Mission Compatibility Screen cleanly */}
      <MissionCompatibilityPanel
        draft={compatDraft}
        result={compatResult}
        gsdMPerPx={gsdMPerPx}
        isPending={isCompatPending}
        error={compatError}
        onUpdateDraft={onUpdateCompatDraft}
        onAssess={onAssessCompat}
      />
    </div>
  );
}
