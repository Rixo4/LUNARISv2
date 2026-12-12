"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Compass,
  Loader2,
  Maximize2,
  Rocket,
  ShieldCheck,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { MissionCompatibilityPanel } from "@/components/scientific/MissionCompatibilityPanel";
import { Button, EmptyState } from "@/components/ui/Primitives";
import Regional2DCanvas from "@/components/viewer/Regional2DCanvas";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useBoulderSpatialQuery,
  useJobStatusQuery,
  useLandingResultsQuery,
  useLayersQuery,
  useMissionAssessMutation,
  useMissionProfilesQuery,
  useOptimizeLandingMutation,
} from "@/hooks/useLunarisQueries";
import { useWorkspaceStore } from "@/stores/workspaceStore";
import type { LandingCandidateRecord, LandingOptimizationResult } from "@/types/lunaris";

function LandingPlannerInner() {
  const router = useRouter();
  const { effectiveAnalysisId, activeAnalysis } = useActiveSession();
  const isCompleted =
    activeAnalysis?.execution_state === "COMPLETED" ||
    activeAnalysis?.execution_state === "COMPLETED_WITH_LIMITATIONS";

  const {
    missionDraft,
    updateMissionDraft,
    selectedLanderProfileId,
    setSelectedLanderProfileId,
    landingScreeningMode,
    setLandingScreeningMode,
    selectedCandidateId,
    setSelectedCandidateId,
    setRoverStartPx,
    setRoverDestPx,
    selectedBoulderId,
    selectBoulder,
    hoveredBoulderId,
    setActiveJobId,
  } = useWorkspaceStore();

  const profiles = useMissionProfilesQuery();
  const layers = useLayersQuery(isCompleted ? effectiveAnalysisId : null);
  const boulders = useBoulderSpatialQuery(
    isCompleted ? effectiveAnalysisId : null,
    { minConfidence: null, minDiameterM: null, geometryMode: "full" }
  );
  const landingResults = useLandingResultsQuery(isCompleted ? effectiveAnalysisId : null);
  const missionAssess = useMissionAssessMutation(effectiveAnalysisId);
  const optimizeLanding = useOptimizeLandingMutation(effectiveAnalysisId);
  const [pendingJobId, setPendingJobId] = useState<string | null>(null);
  const pendingJob = useJobStatusQuery(pendingJobId);

  useEffect(() => {
    const st = pendingJob.data?.status;
    if (!pendingJobId || !st) return;
    if (st === "COMPLETED" || st === "FAILED" || st === "CANCELLED") {
      setPendingJobId(null);
      if (st === "COMPLETED") {
        void landingResults.refetch();
      }
    }
  }, [pendingJobId, pendingJob.data?.status, landingResults]);

  const landerProfiles = useMemo(
    () => (profiles.data?.profiles ?? []).filter((p) => p.mission_kind !== "rover"),
    [profiles.data]
  );

  const activeLanderPreset =
    landerProfiles.find((p) => p.profile_id === selectedLanderProfileId) ?? landerProfiles[0];

  // Essential landing requirements (editable, initialized from active preset)
  const [maxSlopeDeg, setMaxSlopeDeg] = useState<number>(12.0);
  const [minObstacleM, setMinObstacleM] = useState<number>(2.0);
  const [clearanceMarginM, setClearanceMarginM] = useState<number>(1.0);
  const [requirementsEdited, setRequirementsEdited] = useState(false);

  useEffect(() => {
    if (!activeLanderPreset || requirementsEdited) return;
    setMaxSlopeDeg(activeLanderPreset.max_slope_deg ?? 12.0);
    setMinObstacleM(activeLanderPreset.min_hazardous_obstacle_m ?? 2.0);
    setClearanceMarginM(activeLanderPreset.horizontal_clearance_margin_m ?? 1.0);
  }, [activeLanderPreset, requirementsEdited]);

  const rawLatestLanding = landingResults.data?.latest ?? landingResults.data?.results?.[0] ?? null;
  const latestLanding: LandingOptimizationResult | null =
    rawLatestLanding && "candidates" in rawLatestLanding ? rawLatestLanding : null;

  const displayedCandidates: LandingCandidateRecord[] = useMemo(() => {
    if (!latestLanding) return [];
    return latestLanding.candidates.length > 0
      ? latestLanding.candidates
      : latestLanding.exploratory_candidates;
  }, [latestLanding]);

  const selectedCandidate = useMemo(
    () =>
      displayedCandidates.find((c) => c.candidate_id === selectedCandidateId) ??
      displayedCandidates[0] ??
      null,
    [displayedCandidates, selectedCandidateId]
  );

  const [canvasLayer, setCanvasLayer] = useState<"orthomosaic" | "slope" | "hazard_composite">("orthomosaic");
  const [cameraCommand, setCameraCommand] = useState<{ kind: string; seq: number } | null>(null);
  const [focusCandidateCommand, setFocusCandidateCommand] = useState<{
    centerPx: [number, number];
    seq: number;
  } | null>(null);

  const enabledLayers = useMemo(() => {
    const base: Record<string, boolean> = {
      orthomosaic: true,
      boulder_overlay: true,
    };
    if (canvasLayer === "slope") base.slope = true;
    if (canvasLayer === "hazard_composite") base.hazard_composite = true;
    return base;
  }, [canvasLayer]);

  const layerOpacities = useMemo(
    () => ({
      orthomosaic: 1,
      boulder_overlay: 0.72,
      slope: 0.55,
      hazard_composite: 0.55,
    }),
    []
  );

  const handleSelectCandidate = (candidate: LandingCandidateRecord) => {
    setSelectedCandidateId(candidate.candidate_id);
    if (candidate.center_px && candidate.center_px.length >= 2) {
      setFocusCandidateCommand({
        centerPx: [candidate.center_px[0], candidate.center_px[1]],
        seq: Date.now(),
      });
    }
  };

  const handleOpenInSimulator = (candidate: LandingCandidateRecord) => {
    setSelectedCandidateId(candidate.candidate_id);
    if (candidate.center_px && candidate.center_px.length >= 2) {
      setRoverStartPx([Math.round(candidate.center_px[0]), Math.round(candidate.center_px[1])]);
    }
    setRoverDestPx(null);
    if (!effectiveAnalysisId || !activeAnalysis) return;
    router.push(
      `/simulation?analysis_id=${encodeURIComponent(effectiveAnalysisId)}&candidate_id=${encodeURIComponent(candidate.candidate_id)}&revision_id=${encodeURIComponent(activeAnalysis.active_revision_id)}`
    );
  };

  const handleFindLandingSites = () => {
    const useOverride = Boolean(
      activeLanderPreset &&
        (Math.abs(maxSlopeDeg - activeLanderPreset.max_slope_deg) > 0.01 ||
          Math.abs(minObstacleM - activeLanderPreset.min_hazardous_obstacle_m) > 0.01 ||
          Math.abs(clearanceMarginM - (activeLanderPreset.horizontal_clearance_margin_m ?? 1.0)) > 0.01)
    );
    optimizeLanding.mutate(
      {
        profile_id: activeLanderPreset?.profile_id ?? selectedLanderProfileId,
        custom_profile: useOverride && activeLanderPreset
          ? {
              body_width_m: activeLanderPreset.body_width_m,
              body_length_m: activeLanderPreset.body_length_m,
              horizontal_clearance_margin_m: clearanceMarginM,
              max_slope_deg: maxSlopeDeg,
              min_hazardous_obstacle_m: minObstacleM,
            }
          : null,
        screening_mode: landingScreeningMode,
      },
      {
        onSuccess: (res) => {
          if (res?.job_id) {
            setActiveJobId(res.job_id);
            setPendingJobId(res.job_id);
          }
        },
      }
    );
  };

  const noCandidateExplanation = useMemo(() => {
    if (!latestLanding || displayedCandidates.length > 0) return null;
    const status = latestLanding.outcome_status;
    const gate = latestLanding.gate_assessment;
    const diag = latestLanding.search_diagnostics as Record<string, unknown> | undefined;
    const exactHist = (diag?.exact_rejection_reason_histogram ?? {}) as Record<string, number>;

    if (status === "INSUFFICIENT_EVIDENCE" && latestLanding.screening_mode === "strict_scientific") {
      return {
        title: "Strict Scientific Mode Abstained",
        detail:
          gate?.blocking_reasons?.[0] ||
          "Strict Scientific mode requires full G1/G2 detector validation. Switch to Exploratory Screening to screen mapped boulders and terrain slope.",
        offerExploratory: true,
      };
    }
    if (status === "UNSUPPORTED") {
      return {
        title: "Insufficient Evidence / Resolution Unsupported",
        detail:
          gate?.blocking_reasons?.[0] ||
          "The requested minimum obstacle size is below the 3.0 px physical resolution boundary for this image's GSD. Increase Min Obstacle (m) or use higher-resolution imagery.",
        offerExploratory: false,
      };
    }
    if (exactHist.SLOPE_LIMIT_EXCEEDED) {
      return {
        title: "Infeasible Landing Geometry (Slope Exceeded)",
        detail: `All ${exactHist.SLOPE_LIMIT_EXCEEDED} evaluated positions exceeded the ${maxSlopeDeg.toFixed(1)}° maximum slope requirement. Try increasing Max Slope or selecting Heavy Lander.`,
        offerExploratory: false,
      };
    }
    if (exactHist.MAPPED_OBSTACLE_INTERSECTION || exactHist.INSUFFICIENT_HORIZONTAL_CLEARANCE) {
      return {
        title: "Infeasible Landing Geometry (Obstacle Clearance)",
        detail:
          "All evaluated touchdown poses intersected detected boulders or violated the horizontal clearance buffer. Try reducing Buffer (m) or selecting a smaller spacecraft preset.",
        offerExploratory: false,
      };
    }
    return {
      title: "No Feasible Landing Sites Found",
      detail:
        (diag?.abstention_summary as string) ||
        "No touchdown footprint satisfied all obstacle clearance and terrain slope constraints in this region.",
      offerExploratory: false,
    };
  }, [latestLanding, displayedCandidates.length, maxSlopeDeg]);

  const isExploratoryResult =
    latestLanding?.screening_mode === "exploratory_mapped_only" ||
    selectedCandidate?.screening_classification === "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY";

  return (
    <AppShell
      title="Landing Site Planner"
      subtitle="Interactive lunar touchdown screening & ranked candidate selection"
    >
      <div className="mx-auto max-w-[1480px]">
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Primary Interactive Lunar Map */}
          <div className="lg:col-span-8">
            <div className="relative h-[500px] overflow-hidden rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] lg:h-[700px]">
              {/* Map Toolbar Overlay */}
              <div className="pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-wrap items-center justify-between gap-2">
                <div className="glass-hud pointer-events-auto inline-flex items-center gap-1 rounded-md p-1">
                  {(
                    [
                      { id: "orthomosaic", label: "Lunar Image" },
                      { id: "slope", label: "Slope" },
                      { id: "hazard_composite", label: "Hazard" },
                    ] as const
                  ).map((layerOpt) => (
                    <button
                      key={layerOpt.id}
                      type="button"
                      onClick={() => setCanvasLayer(layerOpt.id)}
                      className={`rounded-[3px] px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        canvasLayer === layerOpt.id
                          ? "bg-[var(--accent-primary)]/18 text-[var(--accent-primary)] font-semibold"
                          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {layerOpt.label}
                    </button>
                  ))}
                </div>

                <div className="glass-hud pointer-events-auto flex items-center divide-x divide-[var(--border-subtle)] rounded-md p-0.5">
                  <button
                    type="button"
                    onClick={() => setCameraCommand({ kind: "zoom_in", seq: Date.now() })}
                    className="inline-flex h-7 w-7 items-center justify-center rounded-l-[3px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    title="Zoom in"
                    aria-label="Zoom in"
                  >
                    <ZoomIn className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setCameraCommand({ kind: "zoom_out", seq: Date.now() })}
                    className="inline-flex h-7 w-7 items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    title="Zoom out"
                    aria-label="Zoom out"
                  >
                    <ZoomOut className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setCameraCommand({ kind: "fit_analysis", seq: Date.now() })}
                    className="inline-flex h-7 items-center gap-1 rounded-r-[3px] px-2.5 text-[11px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    title="Fit terrain to viewport"
                  >
                    <Maximize2 className="h-3 w-3" />
                    Fit
                  </button>
                </div>
              </div>

              {isCompleted && effectiveAnalysisId ? (
                <Regional2DCanvas
                  analysisId={effectiveAnalysisId}
                  layers={layers.data?.layers ?? []}
                  enabledLayers={enabledLayers}
                  layerOpacities={layerOpacities}
                  boulders={boulders.data?.features ?? []}
                  selectedBoulderId={selectedBoulderId}
                  hoveredBoulderId={hoveredBoulderId}
                  showPolygons={true}
                  showCentroids={false}
                  activeInspectLayerId={canvasLayer}
                  cameraCommand={cameraCommand}
                  landingResult={latestLanding}
                  selectedCandidateId={selectedCandidate?.candidate_id ?? null}
                  focusCandidateCommand={focusCandidateCommand}
                  onSelectLandingCandidate={(id) => {
                    const found = displayedCandidates.find((c) => c.candidate_id === id);
                    if (found) handleSelectCandidate(found);
                    else setSelectedCandidateId(id);
                  }}
                  onSelectBoulder={selectBoulder}
                  onSelectCell={() => {}}
                />
              ) : (
                <div className="flex h-full items-center justify-center p-6">
                  <EmptyState
                    title="Completed Analysis Required"
                    description="Select or complete an analysis session in Analysis Studio before screening landing sites."
                    action={
                      <Button size="sm" onClick={() => router.push("/analysis")}>
                        Open Analysis Studio →
                      </Button>
                    }
                  />
                </div>
              )}
            </div>
          </div>

          {/* Right: Clean Landing Site Planner Controls & Ranked Candidates */}
          <div className="space-y-4 lg:col-span-4">
            {/* Setup Card */}
            <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Rocket className="h-4 w-4 text-[var(--accent-primary)]" />
                  <h2 className="font-display text-sm font-semibold text-[var(--text-primary)]">
                    Spacecraft &amp; Screening
                  </h2>
                </div>
                {displayedCandidates.length > 0 && (
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono-tech text-[10px] ${
                      isExploratoryResult
                        ? "bg-amber-500/15 text-[var(--status-amber-text)]"
                        : "bg-emerald-500/15 text-[var(--status-green-text)]"
                    }`}
                  >
                    {displayedCandidates.length} site{displayedCandidates.length === 1 ? "" : "s"}
                  </span>
                )}
              </div>

              {/* Spacecraft Preset */}
              <label className="block space-y-1 text-xs">
                <span className="text-[var(--text-secondary)]">Spacecraft Preset</span>
                <select
                  aria-label="Spacecraft Preset"
                  value={activeLanderPreset?.profile_id ?? selectedLanderProfileId}
                  onChange={(e) => {
                    setSelectedLanderProfileId(e.target.value);
                    setRequirementsEdited(false);
                  }}
                  className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
                >
                  {landerProfiles.map((p) => (
                    <option key={p.profile_id} value={p.profile_id}>
                      {p.display_name} ({p.body_width_m}×{p.body_length_m}m)
                    </option>
                  ))}
                </select>
              </label>

              {/* Essential Landing Requirements */}
              <div className="grid grid-cols-3 gap-2">
                <label className="block space-y-1 text-[11px]">
                  <span className="text-[var(--text-secondary)]">Max Slope (°)</span>
                  <input
                    type="number"
                    min={2}
                    max={30}
                    step={0.5}
                    value={maxSlopeDeg}
                    onChange={(e) => {
                      setMaxSlopeDeg(Number(e.target.value) || 10);
                      setRequirementsEdited(true);
                    }}
                    className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 font-mono-tech text-xs text-[var(--text-primary)]"
                  />
                </label>
                <label className="block space-y-1 text-[11px]">
                  <span className="text-[var(--text-secondary)]">Min Obstacle (m)</span>
                  <input
                    type="number"
                    min={0.5}
                    max={15}
                    step={0.5}
                    value={minObstacleM}
                    onChange={(e) => {
                      setMinObstacleM(Number(e.target.value) || 2);
                      setRequirementsEdited(true);
                    }}
                    className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 font-mono-tech text-xs text-[var(--text-primary)]"
                  />
                </label>
                <label className="block space-y-1 text-[11px]">
                  <span className="text-[var(--text-secondary)]">Buffer (m)</span>
                  <input
                    type="number"
                    min={0}
                    max={10}
                    step={0.5}
                    value={clearanceMarginM}
                    onChange={(e) => {
                      setClearanceMarginM(Number(e.target.value) || 0);
                      setRequirementsEdited(true);
                    }}
                    className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 font-mono-tech text-xs text-[var(--text-primary)]"
                  />
                </label>
              </div>

              {/* Clearly Distinguished Screening Mode */}
              <div className="space-y-1.5">
                <span className="block text-[11px] text-[var(--text-secondary)]">Screening Mode</span>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setLandingScreeningMode("exploratory_mapped_only")}
                    className={`rounded-[4px] border p-2.5 text-left transition-colors ${
                      landingScreeningMode === "exploratory_mapped_only"
                        ? "border-amber-400/60 bg-amber-500/12 text-[var(--text-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 text-xs font-semibold">
                      <Compass className="h-3.5 w-3.5 text-amber-400" />
                      Exploratory
                    </div>
                    <p className="mt-1 text-[10px] leading-snug text-[var(--text-secondary)]">
                      Screens mapped boulders &amp; slope; ignores unpassed G1 gate.
                    </p>
                  </button>

                  <button
                    type="button"
                    onClick={() => setLandingScreeningMode("strict_scientific")}
                    className={`rounded-[4px] border p-2.5 text-left transition-colors ${
                      landingScreeningMode === "strict_scientific"
                        ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/12 text-[var(--text-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 text-xs font-semibold">
                      <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
                      Strict Scientific
                    </div>
                    <p className="mt-1 text-[10px] leading-snug text-[var(--text-secondary)]">
                      Requires full G1/G2 validation; abstains when uncertified.
                    </p>
                  </button>
                </div>
              </div>

              <Button
                variant="primary"
                size="md"
                onClick={handleFindLandingSites}
                disabled={!effectiveAnalysisId || !isCompleted || optimizeLanding.isPending || Boolean(pendingJobId)}
                className="w-full justify-center gap-2 font-semibold"
              >
                {optimizeLanding.isPending || pendingJobId ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Finding Landing Sites…
                  </>
                ) : (
                  <>
                    <Rocket className="h-4 w-4" />
                    Find Landing Sites
                  </>
                )}
              </Button>

              {optimizeLanding.error && (
                <p className="text-xs text-[var(--status-red-text)]">
                  {optimizeLanding.error instanceof Error
                    ? optimizeLanding.error.message
                    : "Landing screening failed"}
                </p>
              )}
            </div>

            {/* Ranked Candidates List */}
            {displayedCandidates.length > 0 && (
              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="font-display text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Ranked Landing Sites
                  </h3>
                  <span className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                    Click to zoom
                  </span>
                </div>

                <div className="max-h-[300px] space-y-1.5 overflow-y-auto pr-1">
                  {displayedCandidates.map((cand) => {
                    const isSel = selectedCandidate?.candidate_id === cand.candidate_id;
                    const slopeMax = cand.evaluation.terrain_stats?.slope_max_deg;
                    return (
                      <button
                        key={cand.candidate_id}
                        type="button"
                        onClick={() => handleSelectCandidate(cand)}
                        className={`w-full rounded-[4px] border p-2.5 text-left transition-colors ${
                          isSel
                            ? "border-[var(--accent-primary)] border-l-2 border-l-[var(--accent-primary)] bg-[var(--accent-primary)]/10"
                            : "border-[var(--border-subtle)] bg-[var(--bg-well)] hover:border-[var(--border-strong)]"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <span
                              className={`inline-flex h-5 w-5 items-center justify-center rounded-full font-mono-tech text-[11px] font-bold ${
                                isSel
                                  ? "bg-cyan-400 text-[#080b12]"
                                  : isExploratoryResult
                                  ? "bg-amber-400 text-[#080b12]"
                                  : "bg-emerald-400 text-[#080b12]"
                              }`}
                            >
                              {cand.rank}
                            </span>
                            <span className="text-xs font-semibold text-[var(--text-primary)]">
                              Candidate #{cand.rank}
                            </span>
                          </div>
                          <span className="inline-flex items-center gap-1 font-mono-tech text-[11px] text-emerald-300">
                            <CheckCircle2 className="h-3 w-3" />
                            {cand.evaluation.nominal_clearance_m.toFixed(2)} m
                          </span>
                        </div>

                        <div className="mt-2 grid grid-cols-3 gap-2 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                          <span>Slope: {slopeMax != null ? `${slopeMax.toFixed(1)}°` : "—"}</span>
                          <span>Heading: {cand.evaluation.theta_deg.toFixed(0)}°</span>
                          <span className="text-right">
                            {cand.center_lunar_lon_lat_deg
                              ? `${cand.center_lunar_lon_lat_deg[1].toFixed(3)}°, ${cand.center_lunar_lon_lat_deg[0].toFixed(3)}°`
                              : `${Math.round(cand.center_px[0])}, ${Math.round(cand.center_px[1])} px`}
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>

                {selectedCandidate && effectiveAnalysisId && (
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() => handleOpenInSimulator(selectedCandidate)}
                    className="w-full"
                  >
                    Simulate Rover Mission
                  </Button>
                )}
              </div>
            )}

            {/* Honest No-Candidate Explanation */}
            {noCandidateExplanation && (
              <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-4 space-y-2">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                  <div className="space-y-1">
                    <h3 className="text-xs font-semibold text-[var(--status-amber-text)]">
                      {noCandidateExplanation.title}
                    </h3>
                    <p className="text-[11px] leading-relaxed text-[var(--text-secondary)]">
                      {noCandidateExplanation.detail}
                    </p>
                  </div>
                </div>
                {noCandidateExplanation.offerExploratory && (
                  <Button
                    size="xs"
                    variant="secondary"
                    onClick={() => setLandingScreeningMode("exploratory_mapped_only")}
                    className="w-full"
                  >
                    Switch to Exploratory Screening
                  </Button>
                )}
              </div>
            )}

            {/* Expandable Advanced Scientific Details */}
            <details className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <summary className="flex cursor-pointer list-none items-center justify-between text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
                <span>Advanced Scientific Details</span>
                <ChevronDown className="h-4 w-4" />
              </summary>
              <div className="mt-3 space-y-3 border-t border-[var(--border-subtle)] pt-3 text-[11px] text-[var(--text-secondary)]">
                {latestLanding?.scientific_limitations && latestLanding.scientific_limitations.length > 0 && (
                  <ul className="list-disc space-y-1 pl-4">
                    {latestLanding.scientific_limitations.map((lim, i) => (
                      <li key={i}>{lim}</li>
                    ))}
                  </ul>
                )}
                {latestLanding?.search_diagnostics && (
                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5 font-mono-tech text-[10px]">
                    <div>
                      Outcome: {latestLanding.outcome_status} · Mode: {latestLanding.screening_mode}
                    </div>
                    <div>
                      Checks: {String((latestLanding.search_diagnostics as Record<string, unknown>).exact_checks ?? "—")} ·
                      Survived: {String((latestLanding.search_diagnostics as Record<string, unknown>).coarse_centers_survived ?? "—")}
                    </div>
                  </div>
                )}
                <MissionCompatibilityPanel
                  draft={missionDraft}
                  onUpdateDraft={updateMissionDraft}
                  onAssess={(req) => missionAssess.mutate(req)}
                  result={(missionAssess.data as Record<string, unknown> | undefined) ?? null}
                  gsdMPerPx={null}
                  isPending={missionAssess.isPending}
                />
              </div>
            </details>
          </div>
        </div>
      </div>
    </AppShell>
  );
}

export default function MissionPage() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-xs text-[var(--text-secondary)]">Loading Landing Site Planner…</div>
      }
    >
      <LandingPlannerInner />
    </Suspense>
  );
}
