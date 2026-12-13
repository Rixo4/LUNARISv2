"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Compass,
  Crosshair,
  Eye,
  Layers,
  Loader2,
  Maximize2,
  Mountain,
  Navigation,
  Pause,
  Play,
  RotateCcw,
  Save,
  Sparkles,
  Video,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  AvailabilityBadge,
  Button,
  EmptyState,
  ErrorBanner,
  MetricRow,
  PanelCard,
  SectionHeader,
} from "@/components/ui/Primitives";
import LunarTerrain3DViewer from "@/components/viewer/LunarTerrain3DViewer";
import Regional2DCanvas from "@/components/viewer/Regional2DCanvas";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useBoulderSpatialQuery,
  useCreateScenarioMutation,
  useDatasetMetadataQuery,
  useJobStatusQuery,
  useLandingResultsQuery,
  useLayersQuery,
  useMissionProfilesQuery,
  usePlanRoverMutation,
  usePointInspectMutation,
  useRoverResultsQuery,
  useScenariosQuery,
  useTerrainGridQuery,
  useTerrainMetadataQuery,
} from "@/hooks/useLunarisQueries";
import { LunarisApiError } from "@/lib/api/client";
import type { RoverCameraMode } from "@/lib/lunar/roverCamera3d";
import {
  DEFAULT_ROVER_NOMINAL_SPEED_MPS,
  buildRoverRouteTimeline,
  formatDurationSeconds,
  isLandingCandidateCurrent,
  isRoverRouteCurrentAndValid,
  resolveSelectedLandingCandidate,
  sampleRoverTelemetry,
  validateDestinationSelection,
} from "@/lib/lunar/roverSimulation";
import { useWorkspaceStore } from "@/stores/workspaceStore";
import type {
  LandingOptimizationResult,
  RoverRouteResult,
} from "@/types/lunaris";

type PlaybackState = "idle" | "playing" | "paused" | "completed";

export function RoverSimulatorWorkspace() {
  const searchParams = useSearchParams();
  const qpAnalysisId = searchParams.get("analysis_id");
  const qpCandidateId = searchParams.get("candidate_id");
  const qpRevisionId = searchParams.get("revision_id");

  const { analyses, activeAnalysis, effectiveAnalysisId, effectiveDatasetId } = useActiveSession();
  const isCompleted =
    activeAnalysis?.execution_state === "COMPLETED" ||
    activeAnalysis?.execution_state === "COMPLETED_WITH_LIMITATIONS";

  const {
    activeAnalysisId,
    setActiveAnalysisId,
    selectedCandidateId,
    setSelectedCandidateId,
    selectedRoverProfileId,
    setSelectedRoverProfileId,
    roverStartPx,
    setRoverStartPx,
    roverDestPx,
    setRoverDestPx,
    roverPickTarget,
    setRoverPickTarget,
    setActiveJobId,
    experienceLevel,
  } = useWorkspaceStore();

  useEffect(() => {
    if (qpAnalysisId && qpAnalysisId !== activeAnalysisId) {
      const exists = analyses.some((a) => a.analysis_id === qpAnalysisId);
      if (exists || analyses.length === 0) {
        setActiveAnalysisId(qpAnalysisId);
      }
    }
    if (qpCandidateId && qpCandidateId !== selectedCandidateId) {
      setSelectedCandidateId(qpCandidateId);
    }
  }, [
    qpAnalysisId,
    qpCandidateId,
    activeAnalysisId,
    selectedCandidateId,
    analyses,
    setActiveAnalysisId,
    setSelectedCandidateId,
  ]);

  const datasetMeta = useDatasetMetadataQuery(effectiveDatasetId);
  const profilesQuery = useMissionProfilesQuery();
  const layersQuery = useLayersQuery(effectiveAnalysisId, isCompleted);
  const terrainMetaQuery = useTerrainMetadataQuery(effectiveAnalysisId, isCompleted);
  const terrainGridQuery = useTerrainGridQuery(
    effectiveAnalysisId,
    2,
    isCompleted && Boolean(terrainMetaQuery.data?.available)
  );
  const bouldersQuery = useBoulderSpatialQuery(
    effectiveAnalysisId,
    { minConfidence: null, minDiameterM: null, geometryMode: "full" },
    isCompleted
  );
  const landingQuery = useLandingResultsQuery(effectiveAnalysisId, isCompleted);
  const roverQuery = useRoverResultsQuery(effectiveAnalysisId, isCompleted);
  const scenariosQuery = useScenariosQuery(effectiveAnalysisId, isCompleted);
  const pointInspectMut = usePointInspectMutation(effectiveAnalysisId);
  const planRoverMut = usePlanRoverMutation(effectiveAnalysisId);
  const createScenarioMut = useCreateScenarioMutation(effectiveAnalysisId);

  const [roverJobId, setRoverJobId] = useState<string | null>(null);
  const roverJobQuery = useJobStatusQuery(roverJobId, Boolean(roverJobId));

  useEffect(() => {
    const st = roverJobQuery.data?.status;
    if (!roverJobId || !st) return;
    if (st === "COMPLETED" || st === "SUCCEEDED" || st === "FAILED" || st === "CANCELLED") {
      if (st === "COMPLETED" || st === "SUCCEEDED") {
        void roverQuery.refetch();
      }
      setRoverJobId(null);
      setActiveJobId(null);
    }
  }, [roverJobId, roverJobQuery.data?.status, roverQuery, setActiveJobId]);

  const [viewMode, setViewMode] = useState<"3d" | "2d">("3d");
  const [cameraMode, setCameraMode] = useState<RoverCameraMode>("overview");
  const [active3DOverlayId, setActive3DOverlayId] = useState<string>("orthomosaic");
  const [verticalExaggeration, setVerticalExaggeration] = useState<number>(2.0);
  const [showHazardOverlay, setShowHazardOverlay] = useState(true);
  const [showSlopeOverlay, setShowSlopeOverlay] = useState(false);
  const [showBoulders, setShowBoulders] = useState(true);
  const [cameraCommand, setCameraCommand] = useState<{ kind: string; seq: number } | null>(null);

  const handleToggleHazardOverlay = (checked: boolean) => {
    setShowHazardOverlay(checked);
    if (checked) {
      setShowSlopeOverlay(false);
      setActive3DOverlayId("hazard_classification");
    } else {
      setActive3DOverlayId(showSlopeOverlay ? "terrain_slope" : "orthomosaic");
    }
  };

  const handleToggleSlopeOverlay = (checked: boolean) => {
    setShowSlopeOverlay(checked);
    if (checked) {
      setShowHazardOverlay(false);
      setActive3DOverlayId("terrain_slope");
    } else {
      setActive3DOverlayId(showHazardOverlay ? "hazard_classification" : "orthomosaic");
    }
  };

  const handleSelect3DOverlay = (layerId: string) => {
    setActive3DOverlayId(layerId);
    setShowHazardOverlay(layerId === "hazard_classification");
    setShowSlopeOverlay(layerId === "terrain_slope");
  };

  const roverProfiles = useMemo(
    () => (profilesQuery.data?.profiles ?? []).filter((p) => p.mission_kind === "rover"),
    [profilesQuery.data]
  );
  const activeRoverPreset =
    roverProfiles.find((p) => p.profile_id === selectedRoverProfileId) ?? roverProfiles[0];
  const presetExtras = activeRoverPreset as
    | (typeof activeRoverPreset & {
        require_terrain_evidence?: boolean;
        require_g1_validated_detector?: boolean;
      })
    | undefined;
  const requireTerrainEvidence = presetExtras?.require_terrain_evidence ?? true;
  const requireG1Validated = presetExtras?.require_g1_validated_detector ?? true;

  const [roverMaxSlopeDeg, setRoverMaxSlopeDeg] = useState<number | null>(null);
  const [roverClearanceM, setRoverClearanceM] = useState<number | null>(null);
  const [navMode, setNavMode] = useState<"exploratory" | "strict_scientific">("exploratory");
  const [unknownPolicy, setUnknownPolicy] = useState<"BLOCKED" | "PENALIZED_EXPLORATORY">("BLOCKED");
  const [recalculationCount, setRecalculationCount] = useState<number>(0);
  const [advancedOpen, setAdvancedOpen] = useState<boolean>(false);
  const [roverScaleMode, setRoverScaleMode] = useState<"enhanced" | "true">("enhanced");
  const viewportBoxRef = useRef<HTMLDivElement | null>(null);

  const allowExploratory = navMode === "exploratory";
  const effectiveRequireTerrain = allowExploratory ? false : requireTerrainEvidence;
  const effectiveUnknownPolicy: "BLOCKED" | "PENALIZED_EXPLORATORY" = allowExploratory
    ? "PENALIZED_EXPLORATORY"
    : unknownPolicy;

  const [playbackState, setPlaybackState] = useState<PlaybackState>("idle");
  const [progress, setProgress] = useState<number>(0);
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(1);
  const lastRafTsRef = useRef<number | null>(null);

  const [scenarioLabel, setScenarioLabel] = useState("");
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const rawLanding = landingQuery.data?.latest ?? landingQuery.data?.results?.[0] ?? null;
  const latestLanding: LandingOptimizationResult | null =
    rawLanding && "candidates" in rawLanding ? rawLanding : null;
  const landingCurrent = isLandingCandidateCurrent(latestLanding, activeAnalysis);
  const selectedCandidate = useMemo(
    () => (landingCurrent ? resolveSelectedLandingCandidate(latestLanding, selectedCandidateId) : null),
    [landingCurrent, latestLanding, selectedCandidateId]
  );

  useEffect(() => {
    if (!selectedCandidate?.center_px || selectedCandidate.center_px.length < 2) return;
    const nextStart: [number, number] = [
      Math.round(selectedCandidate.center_px[0]),
      Math.round(selectedCandidate.center_px[1]),
    ];
    if (!roverStartPx || roverStartPx[0] !== nextStart[0] || roverStartPx[1] !== nextStart[1]) {
      setRoverStartPx(nextStart);
    }
  }, [selectedCandidate, roverStartPx, setRoverStartPx]);

  const revisionMismatchWarning =
    qpRevisionId && activeAnalysis && qpRevisionId !== activeAnalysis.active_revision_id
      ? `Handoff revision (${qpRevisionId}) differs from active revision (${activeAnalysis.active_revision_id}).`
      : null;

  const submitRouteForDestination = (destPx: [number, number], isAutoRecalc = false) => {
    if (!effectiveAnalysisId || !selectedCandidate) return;
    const effectiveSlope = roverMaxSlopeDeg ?? activeRoverPreset?.max_slope_deg ?? 12.0;
    const effectiveClear = roverClearanceM ?? activeRoverPreset?.horizontal_clearance_m ?? 0.5;
    const useCustom =
      allowExploratory ||
      roverMaxSlopeDeg !== null ||
      roverClearanceM !== null ||
      effectiveUnknownPolicy !== (activeRoverPreset?.unknown_terrain_policy ?? "BLOCKED");

    const startPayload =
      Number.isFinite(selectedCandidate.evaluation.x_m) &&
      Number.isFinite(selectedCandidate.evaluation.y_m)
        ? { x_m: selectedCandidate.evaluation.x_m, y_m: selectedCandidate.evaluation.y_m }
        : {
            px: roverStartPx?.[0] ?? selectedCandidate.center_px[0],
            py: roverStartPx?.[1] ?? selectedCandidate.center_px[1],
          };

    if (isAutoRecalc || latestRover) {
      setRecalculationCount((c) => c + 1);
    }

    planRoverMut.mutate(
      {
        profile_id: useCustom ? null : activeRoverPreset?.profile_id ?? selectedRoverProfileId,
        custom_profile: useCustom
          ? {
              profile_id: activeRoverPreset?.profile_id ?? selectedRoverProfileId,
              display_name: activeRoverPreset?.display_name ?? "Custom Surface Rover",
              rover_width_m: activeRoverPreset?.rover_width_m ?? 1.2,
              rover_length_m: activeRoverPreset?.rover_length_m ?? 1.8,
              horizontal_clearance_m: effectiveClear,
              min_hazardous_obstacle_m: activeRoverPreset?.min_hazardous_obstacle_m ?? 2.0,
              max_slope_deg: effectiveSlope,
              max_roughness_m: activeRoverPreset?.max_roughness_m ?? 1.2,
              require_terrain_evidence: effectiveRequireTerrain,
              require_g1_validated_detector: allowExploratory ? false : requireG1Validated,
              unknown_terrain_policy: effectiveUnknownPolicy,
            }
          : null,
        start: startPayload,
        destination: { px: destPx[0], py: destPx[1] },
        allow_exploratory_mapped_only: allowExploratory,
        force_recompute: isAutoRecalc,
      },
      {
        onSuccess: (res) => {
          setRoverJobId(res.job_id);
          setActiveJobId(res.job_id);
        },
      }
    );
  };

  const handlePickPoint = (px: [number, number]) => {
    if (roverPickTarget !== "destination") return;
    const hadPriorRoute = Boolean(roverDestPx || latestRover);
    setRoverDestPx(px);
    setRoverPickTarget(null);
    setPlaybackState("idle");
    setProgress(0);
    setSavedNotice(null);
    if (effectiveAnalysisId) {
      pointInspectMut.mutate({
        layerId: "orthomosaic",
        px_x: px[0],
        px_y: px[1],
      });
      if (selectedCandidate) {
        submitRouteForDestination(px, hadPriorRoute);
      }
    }
  };

  const destinationValidation = useMemo(() => {
    if (!roverDestPx) return null;
    const matchingInspection =
      pointInspectMut.data &&
      pointInspectMut.data.analysis_id === effectiveAnalysisId &&
      Math.abs(pointInspectMut.data.imagery_pixel.col - roverDestPx[0]) <= 2 &&
      Math.abs(pointInspectMut.data.imagery_pixel.row - roverDestPx[1]) <= 2
        ? pointInspectMut.data
        : null;
    return validateDestinationSelection({
      px: roverDestPx,
      dataset: datasetMeta.data,
      inspection: matchingInspection,
      requireTerrainEvidence: effectiveRequireTerrain,
      unknownTerrainPolicy: effectiveUnknownPolicy,
    });
  }, [
    roverDestPx,
    pointInspectMut.data,
    effectiveAnalysisId,
    datasetMeta.data,
    effectiveRequireTerrain,
    effectiveUnknownPolicy,
  ]);

  const rawRover = roverQuery.data?.latest ?? roverQuery.data?.results?.[0] ?? null;
  const latestRover: RoverRouteResult | null =
    rawRover && "waypoints_px" in rawRover ? rawRover : null;
  const routeValidation = useMemo(
    () => isRoverRouteCurrentAndValid(latestRover, activeAnalysis),
    [latestRover, activeAnalysis]
  );
  const validRoute = routeValidation.valid ? latestRover : null;

  const timeline = useMemo(
    () => buildRoverRouteTimeline(validRoute, activeAnalysis, DEFAULT_ROVER_NOMINAL_SPEED_MPS),
    [validRoute, activeAnalysis]
  );

  useEffect(() => {
    setPlaybackState("idle");
    setProgress(0);
    lastRafTsRef.current = null;
  }, [validRoute?.result_id]);

  useEffect(() => {
    if (playbackState !== "playing" || !timeline) {
      lastRafTsRef.current = null;
      return;
    }
    let frameId = 0;
    const tick = (now: number) => {
      if (lastRafTsRef.current === null) {
        lastRafTsRef.current = now;
      }
      const dtSec = Math.max(0, Math.min(0.1, (now - lastRafTsRef.current) / 1000));
      lastRafTsRef.current = now;
      const denom = Math.max(0.5, timeline.estimatedTravelTimeSec);
      setProgress((prev) => {
        // Smooth acceleration at launch & natural deceleration at destination arrival
        const ease =
          prev < 0.08
            ? 0.35 + (prev / 0.08) * 0.65
            : prev > 0.90
            ? 0.28 + ((1 - prev) / 0.10) * 0.72
            : 1.0;
        const next = prev + ((dtSec * playbackSpeed) / denom) * ease;
        if (next >= 1) {
          setPlaybackState("completed");
          return 1;
        }
        return next;
      });
      frameId = window.requestAnimationFrame(tick);
    };
    frameId = window.requestAnimationFrame(tick);
    return () => {
      window.cancelAnimationFrame(frameId);
    };
  }, [playbackState, playbackSpeed, timeline]);

  const telemetry = useMemo(() => {
    if (!timeline || !validRoute) return null;
    return sampleRoverTelemetry(timeline, validRoute, progress);
  }, [timeline, validRoute, progress]);

  const roverProgressTrailPx = useMemo(() => {
    if (!timeline || !telemetry || telemetry.progress <= 0) return undefined;
    const trail = timeline.waypointsPx.slice(0, telemetry.currentSegmentIndex + 1);
    trail.push(telemetry.positionPx);
    return trail;
  }, [timeline, telemetry]);

  const effectiveRoverPx = useMemo<[number, number] | null>(() => {
    if (telemetry?.positionPx) return telemetry.positionPx;
    if (roverStartPx) return roverStartPx;
    if (selectedCandidate?.center_px && selectedCandidate.center_px.length >= 2) {
      return [Math.round(selectedCandidate.center_px[0]), Math.round(selectedCandidate.center_px[1])];
    }
    return null;
  }, [telemetry, roverStartPx, selectedCandidate]);

  const effectiveRoverHeadingRad = useMemo(() => {
    if (telemetry) return telemetry.headingRad;
    if (roverStartPx && roverDestPx) {
      return Math.atan2(roverDestPx[1] - roverStartPx[1], roverDestPx[0] - roverStartPx[0]);
    }
    return 0;
  }, [telemetry, roverStartPx, roverDestPx]);

  const roverWheelSpinRad = useMemo(
    () => (telemetry ? telemetry.distanceTraveledM * 6.5 : 0),
    [telemetry]
  );

  const roverSteerAngleRad = useMemo(() => {
    if (!timeline || !telemetry || timeline.waypointsPx.length < 3) return 0;
    const idx = telemetry.currentSegmentIndex;
    if (idx + 2 >= timeline.waypointsPx.length) return 0;
    const p0 = timeline.waypointsPx[idx];
    const p1 = timeline.waypointsPx[idx + 1];
    const p2 = timeline.waypointsPx[idx + 2];
    const h1 = Math.atan2(p1[1] - p0[1], p1[0] - p0[0]);
    const h2 = Math.atan2(p2[1] - p1[1], p2[0] - p1[0]);
    let diff = h2 - h1;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    return Math.max(-0.4, Math.min(0.4, diff * 0.5));
  }, [timeline, telemetry]);

  const suggestedAlternative = useMemo(() => {
    const raw = latestRover?.diagnostics?.suggested_alternative as
      | { px?: [number, number]; xy_m?: [number, number]; distance_from_requested_m?: number }
      | undefined;
    if (!raw || !Array.isArray(raw.px) || raw.px.length < 2) return null;
    return {
      px: [Math.round(raw.px[0]), Math.round(raw.px[1])] as [number, number],
      distanceM: typeof raw.distance_from_requested_m === "number" ? raw.distance_from_requested_m : null,
    };
  }, [latestRover]);

  const obstaclesAvoidedCount = useMemo(() => {
    const val = validRoute?.diagnostics?.obstacles_avoided_count;
    return typeof val === "number" ? val : 0;
  }, [validRoute]);

  const handleSelectCameraMode = (mode: RoverCameraMode) => {
    setCameraMode(mode);
    if (mode !== "overview" && viewMode !== "3d") {
      setViewMode("3d");
    }
  };

  const enabledLayers = useMemo(() => {
    const out: Record<string, boolean> = { orthomosaic: true };
    if (showHazardOverlay) out.hazard_classification = true;
    if (showSlopeOverlay) out.terrain_slope = true;
    return out;
  }, [showHazardOverlay, showSlopeOverlay]);

  const layerOpacities = useMemo(
    () => ({
      orthomosaic: 1.0,
      hazard_classification: 0.45,
      terrain_slope: 0.5,
    }),
    []
  );

  const handleComputeRoute = () => {
    if (!effectiveAnalysisId || !selectedCandidate || !roverDestPx) return;
    if (!allowExploratory && destinationValidation && !destinationValidation.valid) return;
    submitRouteForDestination(roverDestPx, Boolean(latestRover));
  };

  const handleApproveSuggestedAlternative = () => {
    if (!suggestedAlternative) return;
    setRoverDestPx(suggestedAlternative.px);
    setPlaybackState("idle");
    setProgress(0);
    submitRouteForDestination(suggestedAlternative.px, true);
  };

  const handleSaveScenario = (e: React.FormEvent) => {
    e.preventDefault();
    if (!effectiveAnalysisId || !selectedCandidate || !activeAnalysis) return;
    const label =
      scenarioLabel.trim() ||
      `Rover ${selectedCandidate.candidate_id} -> (${roverDestPx?.[0] ?? "?"},${roverDestPx?.[1] ?? "?"})`;
    const summaryNotes = JSON.stringify({
      kind: "rover_surface_simulation",
      candidate_id: selectedCandidate.candidate_id,
      revision_id: activeAnalysis.active_revision_id,
      hazard_version: activeAnalysis.hazard_version,
      start_px: roverStartPx,
      dest_px: roverDestPx,
      rover_profile_id: activeRoverPreset?.profile_id ?? selectedRoverProfileId,
      rover_result_id: validRoute?.result_id ?? latestRover?.result_id ?? null,
      route_length_m: timeline?.totalDistanceM ?? null,
      allow_exploratory_mapped_only: allowExploratory,
    });
    createScenarioMut.mutate(
      {
        label,
        profile_id: String((latestLanding?.profile as Record<string, unknown>)?.profile_id ?? "standard_lander_4m"),
        distribution: {},
        screening_mode: allowExploratory ? "exploratory_mapped_only" : "strict_scientific",
        stage_mode: "two_stage",
        notes: summaryNotes.slice(0, 500),
      },
      {
        onSuccess: (rec) => {
          setScenarioLabel("");
          setSavedNotice(`Saved scenario "${rec.label}" (${rec.scenario_id}) for revision ${rec.revision_id}.`);
          void scenariosQuery.refetch();
        },
      }
    );
  };

  const isPlanningJobActive = Boolean(roverJobId) || planRoverMut.isPending;
  const routeErrorDetail =
    planRoverMut.error instanceof LunarisApiError
      ? planRoverMut.error.detail
      : planRoverMut.error?.message ?? null;

  return (
    <AppShell
      title="Mission Simulator"
      subtitle="Autonomous Rover Traverse"
      topBarActions={
        <Link href="/mission">
          <Button size="xs" variant="ghost">
            <Compass className="h-3.5 w-3.5" />
            Mission Planner
          </Button>
        </Link>
      }
    >
      {!effectiveAnalysisId || !isCompleted ? (
        <div className="mx-auto max-w-2xl py-12">
          <EmptyState
            title="No completed analysis selected"
            description="Run or select a completed lunar analysis in Analysis Studio and choose a landing candidate in Mission Planner before simulating rover navigation."
            action={
              <div className="flex gap-2">
                <Link href="/analysis">
                  <Button size="sm" variant="secondary">
                    Open Analysis Studio
                  </Button>
                </Link>
                <Link href="/mission">
                  <Button size="sm" variant="primary">
                    Open Mission Planner
                  </Button>
                </Link>
              </div>
            }
          />
        </div>
      ) : !selectedCandidate ? (
        <div className="mx-auto max-w-2xl py-12">
          <EmptyState
            title={
              latestLanding && !landingCurrent
                ? "Landing candidate selection is stale"
                : "No landing site selected"
            }
            description={
              latestLanding && !landingCurrent
                ? `Landing result (${latestLanding.revision_id} · h${latestLanding.hazard_version}) does not match active analysis state (${activeAnalysis?.active_revision_id} · h${activeAnalysis?.hazard_version}). Re-run landing screening in Mission Planner.`
                : "Select a ranked landing candidate in Mission Planner to establish the rover's starting location."
            }
            action={
              <Link href="/mission">
                <Button size="sm" variant="primary">
                  Open Mission Planner
                </Button>
              </Link>
            }
          />
        </div>
      ) : (
        <div className="space-y-3">
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs text-[var(--text-secondary)]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
                <span className="font-medium text-[var(--text-primary)]">
                  {allowExploratory ? "Exploratory simulation" : "Strict scientific simulation"}
                </span>
                <span className="text-[var(--text-muted)]">·</span>
                <span>{datasetMeta.data?.has_dem ? "Measured DEM terrain" : "Approximate terrain (no DEM)"}</span>
                {experienceLevel === "professional" && (
                  <>
                    <span className="text-[var(--text-muted)]">·</span>
                    <span className="font-mono-tech text-[11px] text-[var(--status-amber-text)]">
                      G1 provisional
                    </span>
                  </>
                )}
                {revisionMismatchWarning && (
                  <span className="font-mono-tech text-[11px] text-amber-300">
                    · {revisionMismatchWarning}
                  </span>
                )}
              </div>
              <details className="group">
                <summary className="cursor-pointer list-none font-mono-tech text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
                  Simulation details
                </summary>
                <div className="mt-2 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  {allowExploratory
                    ? "Exploratory Navigation (mapped obstacles; DEM optional)."
                    : "Strict Scientific Navigation (DEM & terrain gates enforced)."}{" "}
                  Gate G1 status is <span className="font-mono-tech text-[var(--status-amber-text)]">NOT_PASSED</span>.
                  Kinematics assume a nominal{" "}
                  <span className="font-mono-tech">{DEFAULT_ROVER_NOMINAL_SPEED_MPS} m/s</span> traverse speed and do not
                  represent certified lunar surface traversability.
                </div>
              </details>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            {/* Dominant Interactive 3D / 2D Terrain & Bottom Mission Control Bar */}
            <div className="space-y-3 xl:col-span-8">
              <PanelCard>
                <SectionHeader
                  title="Lunar Surface Traverse"
                  subtitle={`${datasetMeta.data?.name ?? effectiveDatasetId} · ${
                    datasetMeta.data?.coordinate_system_mode === "lunar_georeferenced"
                      ? `${datasetMeta.data?.crs_id ?? "IAU_2015:30100"}`
                      : "Tier B Image-Local"
                  }${!datasetMeta.data?.has_dem ? " · Approx. 3D Relief" : ""}`}
                  action={
                    <div className="flex flex-wrap items-center gap-1">
                      <div
                        role="group"
                        aria-label="3D Camera Mode"
                        className="inline-flex rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-0.5"
                      >
                        {(
                          [
                            { id: "overview", label: "Overview", Icon: Mountain },
                            { id: "follow", label: "Follow Rover", Icon: Video },
                            { id: "pov", label: "Rover POV", Icon: Eye },
                          ] as const
                        ).map(({ id, label, Icon }) => {
                          const active = viewMode === "3d" && cameraMode === id;
                          return (
                            <button
                              key={id}
                              type="button"
                              aria-pressed={active}
                              onClick={() => handleSelectCameraMode(id)}
                              className={`inline-flex items-center gap-1 whitespace-nowrap rounded-[3px] border px-1.5 py-0.5 text-[11px] font-medium transition-colors duration-150 ${
                                active
                                  ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/15 font-semibold text-[var(--text-primary)] shadow-[0_0_8px_rgba(59,130,246,0.22)]"
                                  : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                              }`}
                            >
                              <Icon className="h-3 w-3 shrink-0" />
                              {label}
                            </button>
                          );
                        })}
                      </div>

                      <div
                        role="group"
                        aria-label="Viewport Mode"
                        className="inline-flex rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-0.5"
                      >
                        {(["3d", "2d"] as const).map((m) => (
                          <button
                            key={m}
                            type="button"
                            aria-pressed={viewMode === m}
                            onClick={() => setViewMode(m)}
                            className={`rounded-[3px] border px-1.5 py-0.5 font-mono-tech text-[11px] font-semibold uppercase transition-colors duration-150 ${
                              viewMode === m
                                ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/15 text-[var(--text-primary)]"
                                : "border-transparent text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                            }`}
                          >
                            {m.toUpperCase()}
                          </button>
                        ))}
                      </div>

                      <Button
                        size="xs"
                        variant="ghost"
                        aria-label="Fit map"
                        onClick={() => {
                          setCameraMode("overview");
                          setCameraCommand({ kind: "fit_analysis", seq: Date.now() });
                        }}
                      >
                        Fit
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        aria-label="Zoom in map"
                        onClick={() => {
                          setCameraMode("overview");
                          setCameraCommand({ kind: "zoom_in", seq: Date.now() });
                        }}
                      >
                        <ZoomIn className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        aria-label="Zoom out map"
                        onClick={() => {
                          setCameraMode("overview");
                          setCameraCommand({ kind: "zoom_out", seq: Date.now() });
                        }}
                      >
                        <ZoomOut className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        aria-label="Reset camera view"
                        onClick={() => {
                          setCameraMode("overview");
                          setCameraCommand({ kind: "reset", seq: Date.now() });
                        }}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        aria-label="Toggle fullscreen viewport"
                        onClick={() => {
                          if (!document.fullscreenElement) {
                            void viewportBoxRef.current?.requestFullscreen?.();
                          } else {
                            void document.exitFullscreen?.();
                          }
                        }}
                      >
                        <Maximize2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  }
                />
                <div className="p-3 space-y-2.5">
                  <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--text-secondary)]">
                    <span className="inline-flex items-center gap-1 font-medium text-[var(--text-primary)]">
                      <Layers className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                      Overlays:
                    </span>
                    <label className="inline-flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={showHazardOverlay}
                        onChange={(e) => handleToggleHazardOverlay(e.target.checked)}
                      />
                      Hazard Overlay
                    </label>
                    <label className="inline-flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={showSlopeOverlay}
                        onChange={(e) => handleToggleSlopeOverlay(e.target.checked)}
                      />
                      Terrain Slope
                    </label>
                    <label className="inline-flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={showBoulders}
                        onChange={(e) => setShowBoulders(e.target.checked)}
                      />
                      Mapped Boulders
                    </label>
                    <button
                      type="button"
                      onClick={() =>
                        setRoverScaleMode((m) => (m === "enhanced" ? "true" : "enhanced"))
                      }
                      className="rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      title="Visual rover size only; does not change actual collision footprint"
                    >
                      Rover Scale: {roverScaleMode === "enhanced" ? "Enhanced" : "True"}
                    </button>
                    <span className="ml-auto font-mono-tech text-[10px] text-[var(--text-tertiary)]">
                      {roverPickTarget === "destination"
                        ? "Click anywhere inside observed terrain to set destination"
                        : viewMode === "3d"
                        ? cameraMode === "overview"
                          ? "Drag to orbit • Shift-drag to pan • Scroll to zoom"
                          : cameraMode === "follow"
                          ? "Follow Rover chase camera locked to route heading"
                          : "Rover POV low mast forward camera"
                        : "2D Regional AOI view"}
                    </span>
                  </div>

                  <div
                    ref={viewportBoxRef}
                    className="relative h-[620px] w-full overflow-hidden rounded-[6px] border border-[var(--border-subtle)] bg-[#05070b]"
                  >
                    {viewMode === "3d" ? (
                      <LunarTerrain3DViewer
                        analysisId={effectiveAnalysisId}
                        terrainMeta={terrainMetaQuery.data}
                        terrainGrid={terrainGridQuery.data}
                        isLoading={terrainMetaQuery.isLoading || terrainGridQuery.isLoading}
                        error={
                          terrainGridQuery.error instanceof Error
                            ? terrainGridQuery.error.message
                            : terrainMetaQuery.error instanceof Error
                            ? terrainMetaQuery.error.message
                            : null
                        }
                        layers={layersQuery.data?.layers ?? []}
                        activeOverlayId={active3DOverlayId}
                        onChangeOverlayId={handleSelect3DOverlay}
                        verticalExaggeration={verticalExaggeration}
                        onChangeExaggeration={setVerticalExaggeration}
                        boulders={bouldersQuery.data?.features ?? []}
                        selectedBoulderId={null}
                        hoveredBoulderId={null}
                        showPolygons={showBoulders}
                        cameraCommand={cameraCommand}
                        activeInspectLayerId="orthomosaic"
                        landingResult={latestLanding}
                        selectedCandidateId={selectedCandidate.candidate_id}
                        roverResult={validRoute}
                        cameraMode={cameraMode}
                        roverStartPx={roverStartPx}
                        roverDestPx={roverDestPx}
                        roverCurrentPx={effectiveRoverPx}
                        roverHeadingRad={effectiveRoverHeadingRad}
                        roverVisitedWaypointCount={telemetry?.waypointsCompleted ?? 0}
                        roverProgressTrailPx={roverProgressTrailPx}
                        roverPickTarget={roverPickTarget === "destination" ? "destination" : null}
                        onPickRoverPointPx={handlePickPoint}
                        isAnimatingRover={playbackState === "playing"}
                        roverWheelSpinRad={roverWheelSpinRad}
                        roverSteerAngleRad={roverSteerAngleRad}
                        roverScaleMode={roverScaleMode}
                        isRecalculatingRoute={isPlanningJobActive && Boolean(latestRover)}
                        hudLayout="simulator"
                        suggestedAltPx={
                          latestRover && !latestRover.feasible ? suggestedAlternative?.px ?? null : null
                        }
                        onSelectBoulder={() => {}}
                        onSelectCell={() => {}}
                      />
                    ) : (
                      <Regional2DCanvas
                        analysisId={effectiveAnalysisId}
                        layers={layersQuery.data?.layers ?? []}
                        enabledLayers={enabledLayers}
                        layerOpacities={layerOpacities}
                        boulders={bouldersQuery.data?.features ?? []}
                        selectedBoulderId={null}
                        hoveredBoulderId={null}
                        showPolygons={showBoulders}
                        showCentroids={false}
                        activeInspectLayerId="orthomosaic"
                        cameraCommand={cameraCommand}
                        landingResult={latestLanding}
                        selectedCandidateId={selectedCandidate.candidate_id}
                        roverResult={validRoute}
                        roverStartPx={roverStartPx}
                        roverDestPx={roverDestPx}
                        roverPickTarget={roverPickTarget === "destination" ? "destination" : null}
                        roverCurrentPx={effectiveRoverPx}
                        roverHeadingRad={effectiveRoverHeadingRad}
                        roverVisitedWaypointCount={telemetry?.waypointsCompleted ?? 0}
                        roverProgressTrailPx={roverProgressTrailPx}
                        onPickRoverPointPx={handlePickPoint}
                        onSelectBoulder={() => {}}
                        onSelectCell={() => {}}
                      />
                    )}
                  </div>

                  {/* Dedicated Bottom Mission Control Bar */}
                  <div className="rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3 space-y-2.5">
                    <div className="h-[3px] w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
                      <div
                        className={`h-full transition-all duration-150 ${
                          playbackState === "playing" ? "lunaris-progress-live" : "bg-[var(--accent-primary)]"
                        }`}
                        style={{ width: `${Math.min(100, Math.max(0, progress * 100))}%` }}
                      />
                    </div>
                    <input
                      type="range"
                      aria-label="Rover traverse timeline"
                      min={0}
                      max={100}
                      step={0.5}
                      value={Math.round(progress * 1000) / 10}
                      disabled={!timeline}
                      onChange={(e) => {
                        const next = Number(e.target.value) / 100;
                        setProgress(next);
                        setPlaybackState(next >= 1 ? "completed" : "paused");
                      }}
                      className="w-full accent-[var(--accent-primary)]"
                    />

                    <div className="flex flex-wrap items-center gap-2">
                      <div
                        role="group"
                        aria-label="Navigation Mode"
                        className="inline-flex rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5"
                      >
                        <button
                          type="button"
                          aria-pressed={navMode === "exploratory"}
                          onClick={() => setNavMode("exploratory")}
                          className={`rounded-[3px] px-2 py-1 text-[11px] font-medium transition-colors ${
                            navMode === "exploratory"
                              ? "bg-[var(--accent-primary)]/20 font-semibold text-[#42d9f5]"
                              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          Exploratory
                        </button>
                        <button
                          type="button"
                          aria-pressed={navMode === "strict_scientific"}
                          onClick={() => setNavMode("strict_scientific")}
                          className={`rounded-[3px] px-2 py-1 text-[11px] font-medium transition-colors ${
                            navMode === "strict_scientific"
                              ? "bg-[var(--accent-primary)]/20 font-semibold text-[#f2d27f]"
                              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          Strict Scientific
                        </button>
                      </div>

                      <Button
                        size="sm"
                        variant={roverPickTarget === "destination" ? "primary" : "secondary"}
                        onClick={() =>
                          setRoverPickTarget(roverPickTarget === "destination" ? null : "destination")
                        }
                      >
                        <Crosshair className="h-3.5 w-3.5" />
                        {roverPickTarget === "destination" ? "Click Terrain…" : "Pick Destination"}
                      </Button>

                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={
                          !roverDestPx ||
                          isPlanningJobActive ||
                          (!allowExploratory && Boolean(destinationValidation && !destinationValidation.valid))
                        }
                        onClick={handleComputeRoute}
                      >
                        {isPlanningJobActive ? (
                          <>
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            Routing…
                          </>
                        ) : (
                          <>
                            <Navigation className="h-3.5 w-3.5" />
                            {latestRover ? "Recalculate" : "Compute Route"}
                          </>
                        )}
                      </Button>

                      <div className="h-5 w-px bg-[var(--border-subtle)]" />

                      {playbackState !== "playing" ? (
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={!timeline}
                          onClick={() => {
                            if (progress >= 1) setProgress(0);
                            setPlaybackState("playing");
                          }}
                        >
                          <Play className="h-3.5 w-3.5" />
                          {playbackState === "paused"
                            ? "Resume"
                            : playbackState === "completed"
                            ? "Replay"
                            : "Start"}
                        </Button>
                      ) : (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => setPlaybackState("paused")}
                        >
                          <Pause className="h-3.5 w-3.5" />
                          Pause
                        </Button>
                      )}

                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={!timeline}
                        onClick={() => {
                          setPlaybackState("idle");
                          setProgress(0);
                        }}
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Reset
                      </Button>

                      <label className="ml-auto flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
                        <span>Speed:</span>
                        <select
                          aria-label="Simulation playback speed"
                          value={playbackSpeed}
                          onChange={(e) => setPlaybackSpeed(Number(e.target.value))}
                          className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs text-[var(--text-primary)]"
                        >
                          {[1, 5, 10, 25, 50].map((v) => (
                            <option key={v} value={v}>
                              {v}×
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                  </div>
                </div>
              </PanelCard>
            </div>

            {/* Compact Right-Side Mission Telemetry & Controls */}
            <div className="space-y-3 xl:col-span-4">
              {routeErrorDetail && (
                <ErrorBanner title="Route Computation Error" detail={routeErrorDetail} />
              )}

              {latestRover && !routeValidation.valid && (
                <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs space-y-2">
                  <div className="flex items-center gap-2 font-semibold text-[var(--status-amber-text)]">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    <span>Route Unavailable ({latestRover.status})</span>
                  </div>
                  <p className="text-[11px] text-[var(--text-secondary)]">
                    {routeValidation.reason}
                  </p>
                  {latestRover.reason_codes.length > 0 && (
                    <p className="font-mono-tech text-[10px] text-amber-300">
                      Reasons: {latestRover.reason_codes.join(", ")}
                    </p>
                  )}
                  {suggestedAlternative && (
                    <div className="rounded border border-emerald-500/35 bg-emerald-500/10 p-2.5 space-y-2">
                      <p className="text-[11px] text-emerald-200">
                        Nearest reachable alternative at{" "}
                        <span className="font-mono-tech">
                          ({suggestedAlternative.px[0]}, {suggestedAlternative.px[1]}) px
                        </span>
                        {suggestedAlternative.distanceM !== null
                          ? ` (${suggestedAlternative.distanceM.toFixed(1)} m from requested)`
                          : ""}
                        .
                      </p>
                      <Button
                        size="xs"
                        variant="primary"
                        onClick={handleApproveSuggestedAlternative}
                        className="w-full"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        Approve &amp; Route to Alternative
                      </Button>
                    </div>
                  )}
                </div>
              )}

              <PanelCard>
                <SectionHeader
                  title="Mission Telemetry"
                  subtitle={
                    timeline && validRoute
                      ? experienceLevel === "professional"
                        ? `${validRoute.result_id} · ${
                            allowExploratory ? "Exploratory (Simulated)" : "Strict Scientific"
                          }`
                        : allowExploratory
                          ? "Exploratory Traverse (Simulated)"
                          : "Strict Scientific Traverse"
                      : "Pick a destination to compute telemetry"
                  }
                  action={
                    telemetry ? (
                      <span className="font-mono-tech text-xs text-[var(--accent-primary)]">
                        {telemetry.completed
                          ? "Mission Complete"
                          : playbackState === "playing"
                          ? "Traversing"
                          : playbackState === "paused"
                          ? "Paused"
                          : "Ready"}
                      </span>
                    ) : validRoute ? (
                      <AvailabilityBadge status={validRoute.status} />
                    ) : null
                  }
                />
                {timeline && telemetry && validRoute ? (
                  <div className="p-3 space-y-1">
                    <MetricRow
                      label="Route Distance (Calc)"
                      value={`${timeline.totalDistanceM.toFixed(2)} m`}
                      mono
                    />
                    <MetricRow
                      label="Distance Travelled"
                      value={`${telemetry.distanceTraveledM.toFixed(2)} m`}
                      mono
                    />
                    <MetricRow
                      label="Remaining Distance"
                      value={`${telemetry.remainingDistanceM.toFixed(2)} m`}
                      mono
                    />
                    <MetricRow
                      label="Est. Travel Time (Sim)"
                      value={`${formatDurationSeconds(timeline.estimatedTravelTimeSec)} @ ${timeline.nominalSpeedMps} m/s`}
                      mono
                    />
                    <MetricRow
                      label="Rover Speed (Sim)"
                      value={
                        playbackState === "playing"
                          ? `${(timeline.nominalSpeedMps * playbackSpeed).toFixed(2)} m/s (${playbackSpeed}×)`
                          : `${timeline.nominalSpeedMps.toFixed(2)} m/s (nominal)`
                      }
                      mono
                    />
                    <MetricRow
                      label="Obstacles Avoided"
                      value={`${obstaclesAvoidedCount}`}
                      mono
                    />
                    <MetricRow
                      label="Route Recalculations"
                      value={`${recalculationCount}`}
                      mono
                    />
                    <MetricRow
                      label="Mission Progress"
                      value={`${Math.round(telemetry.progress * 100)}%`}
                      mono
                    />
                    <MetricRow
                      label="Navigation Status"
                      value={
                        telemetry.completed
                          ? "Arrived (Complete)"
                          : allowExploratory
                          ? "Exploratory (Mapped-Only)"
                          : "Strict Scientific"
                      }
                      mono
                    />
                    <MetricRow
                      label="Current Waypoint"
                      value={`WP ${
                        telemetry.completed
                          ? telemetry.totalWaypoints
                          : Math.min(telemetry.currentSegmentIndex + 1, telemetry.totalWaypoints)
                      } / ${telemetry.totalWaypoints} (${telemetry.waypointsCompleted} done)`}
                      mono
                    />
                    <MetricRow
                      label="Terrain Elevation (DEM)"
                      value={
                        telemetry.currentElevationM !== null
                          ? `${telemetry.currentElevationM.toFixed(2)} m`
                          : "Unavailable (no DEM)"
                      }
                      mono
                    />
                    <MetricRow
                      label="Elevation Change (DEM)"
                      value={
                        timeline.elevationAvailable && timeline.elevationNetChangeM !== null
                          ? `${timeline.elevationNetChangeM >= 0 ? "+" : ""}${timeline.elevationNetChangeM.toFixed(2)} m (+${timeline.elevationGainM?.toFixed(1)} / -${timeline.elevationLossM?.toFixed(1)})`
                          : "Unavailable (no DEM)"
                      }
                      mono
                    />
                    <MetricRow
                      label="Current / Max Slope"
                      value={
                        timeline.maxSlopeDeg !== null
                          ? `${
                              telemetry.currentSegmentMaxSlopeDeg !== null
                                ? `${telemetry.currentSegmentMaxSlopeDeg.toFixed(2)}°`
                                : "—"
                            } / ${timeline.maxSlopeDeg.toFixed(2)}°`
                          : "Unavailable (no DEM)"
                      }
                      mono
                    />
                  </div>
                ) : (
                  <div className="p-3 text-xs text-[var(--text-secondary)]">
                    Select a destination on the lunar surface to compute an obstacle-avoiding A* path and inspect live traverse telemetry.
                  </div>
                )}
              </PanelCard>

              <PanelCard>
                <SectionHeader
                  title="Landing Site (Start)"
                  subtitle={
                    experienceLevel === "professional"
                      ? `${selectedCandidate.candidate_id} · Rank #${selectedCandidate.rank ?? "—"}`
                      : `Candidate Rank #${selectedCandidate.rank ?? "—"}`
                  }
                  action={
                    <AvailabilityBadge
                      status={
                        selectedCandidate.screening_classification ===
                        "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY"
                          ? "LIMITED"
                          : "SUPPORTED"
                      }
                    />
                  }
                />
                <div className="p-3 space-y-1">
                  {experienceLevel === "professional" && (
                    <MetricRow label="Analysis ID" value={activeAnalysis?.analysis_id ?? "—"} mono />
                  )}
                  <MetricRow
                    label="Start Pixel"
                    value={
                      roverStartPx
                        ? `(${roverStartPx[0]}, ${roverStartPx[1]}) px`
                        : `(${Math.round(selectedCandidate.center_px[0])}, ${Math.round(selectedCandidate.center_px[1])}) px`
                    }
                    mono
                  />
                  <MetricRow
                    label="Destination"
                    value={roverDestPx ? `(${roverDestPx[0]}, ${roverDestPx[1]}) px` : "Not selected"}
                    mono
                  />
                  {destinationValidation?.blockingReasons.map((r, i) => (
                    <div
                      key={i}
                      className="rounded border border-red-500/40 bg-red-500/10 px-2.5 py-1.5 text-[11px] text-red-300"
                    >
                      {r}
                    </div>
                  ))}
                </div>
              </PanelCard>

              <PanelCard>
                <SectionHeader
                  title="Scenario Persistence"
                  subtitle="Save candidate, destination, route & revision"
                />
                <form onSubmit={handleSaveScenario} className="p-3 space-y-2.5 text-xs">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      aria-label="Scenario label"
                      placeholder="e.g. Apollo 17 North Traverse"
                      value={scenarioLabel}
                      onChange={(e) => setScenarioLabel(e.target.value)}
                      className="min-w-0 flex-1 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                    />
                    <Button
                      type="submit"
                      size="sm"
                      variant="secondary"
                      disabled={createScenarioMut.isPending}
                    >
                      <Save className="h-3.5 w-3.5" />
                      Save
                    </Button>
                  </div>
                  {savedNotice && (
                    <div className="flex items-center gap-1.5 text-[11px] text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                      <span>{savedNotice}</span>
                    </div>
                  )}
                  {(scenariosQuery.data?.scenarios?.length ?? 0) > 0 && (
                    <div className="max-h-32 space-y-1.5 overflow-y-auto pt-1">
                      <SectionHeader title="Saved Scenarios" />
                      {scenariosQuery.data!.scenarios.slice(0, 5).map((sc) => {
                        const isStale =
                          sc.revision_id !== activeAnalysis?.active_revision_id ||
                          sc.hazard_version !== activeAnalysis?.hazard_version;
                        return (
                          <div
                            key={sc.scenario_id}
                            className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-[11px]"
                          >
                            <span className="truncate font-medium text-[var(--text-primary)]">
                              {sc.label}
                            </span>
                            <span
                              className={`ml-2 shrink-0 font-mono-tech text-[10px] ${
                                isStale ? "text-amber-300" : "text-[var(--text-tertiary)]"
                              }`}
                            >
                              {sc.revision_id}
                              {isStale ? " (stale)" : ""}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </form>
              </PanelCard>

              {/* Collapsible Advanced Scientific & Profile Details */}
              <PanelCard>
                <button
                  type="button"
                  onClick={() => setAdvancedOpen((v) => !v)}
                  className="flex w-full items-center justify-between px-3.5 py-2.5 text-left text-xs font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
                >
                  <span>Advanced Scientific &amp; Rover Parameters</span>
                  <ChevronDown
                    className={`h-4 w-4 text-[var(--text-tertiary)] transition-transform ${
                      advancedOpen ? "rotate-180" : ""
                    }`}
                  />
                </button>
                {advancedOpen && (
                  <div className="border-t border-[var(--border-subtle)] p-3 space-y-3 text-xs">
                    <label className="block space-y-1">
                      <span className="text-[var(--text-secondary)]">Rover Profile</span>
                      <select
                        aria-label="Rover Profile"
                        value={activeRoverPreset?.profile_id ?? selectedRoverProfileId}
                        onChange={(e) => setSelectedRoverProfileId(e.target.value)}
                        className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                      >
                        {roverProfiles.map((p) => (
                          <option key={p.profile_id} value={p.profile_id}>
                            {p.display_name}
                          </option>
                        ))}
                      </select>
                    </label>

                    <div className="grid grid-cols-2 gap-2">
                      <label className="space-y-1">
                        <span className="text-[var(--text-secondary)]">Max Slope (°)</span>
                        <input
                          type="number"
                          step="0.5"
                          min={1}
                          max={45}
                          value={roverMaxSlopeDeg ?? activeRoverPreset?.max_slope_deg ?? 12}
                          onChange={(e) => setRoverMaxSlopeDeg(Number(e.target.value))}
                          className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 font-mono-tech text-xs text-[var(--text-primary)]"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[var(--text-secondary)]">Clearance (m)</span>
                        <input
                          type="number"
                          step="0.1"
                          min={0}
                          max={10}
                          value={roverClearanceM ?? activeRoverPreset?.horizontal_clearance_m ?? 0.5}
                          onChange={(e) => setRoverClearanceM(Number(e.target.value))}
                          className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 font-mono-tech text-xs text-[var(--text-primary)]"
                        />
                      </label>
                    </div>

                    <label className="block space-y-1">
                      <span className="text-[var(--text-secondary)]">Unknown Terrain Policy (Strict Mode)</span>
                      <select
                        aria-label="Unknown Terrain Policy"
                        value={unknownPolicy}
                        onChange={(e) =>
                          setUnknownPolicy(e.target.value as "BLOCKED" | "PENALIZED_EXPLORATORY")
                        }
                        className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                      >
                        <option value="BLOCKED">BLOCKED (Abstain on unknown cells)</option>
                        <option value="PENALIZED_EXPLORATORY">
                          PENALIZED_EXPLORATORY (High cost penalty)
                        </option>
                      </select>
                    </label>

                    {validRoute && (
                      <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
                        <MetricRow
                          label="Min Obstacle Clearance"
                          value={
                            timeline?.minClearanceM !== null && timeline?.minClearanceM !== undefined
                              ? `${timeline.minClearanceM.toFixed(2)} m`
                              : "Unavailable"
                          }
                          mono
                        />
                        <MetricRow
                          label="Segment Validation"
                          value={`${validRoute.segment_checks.filter((s) => s.valid).length}/${validRoute.segment_checks.length} valid`}
                          mono
                        />
                        {validRoute.scientific_limitations.map((lim, i) => (
                          <p key={i} className="text-[10px] text-[var(--text-tertiary)]">
                            • {lim}
                          </p>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </PanelCard>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
