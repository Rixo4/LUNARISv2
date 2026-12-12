"use client";

import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Command,
  Compass,
  Crosshair,
  Globe,
  HelpCircle,
  Layers,
  Map as MapIcon,
  Maximize2,
  Minimize2,
  Moon,
  Mountain,
  PanelBottomClose,
  PanelBottomOpen,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Play,
  Presentation,
  RotateCcw,
  Settings,
  ShieldAlert,
  Sun,
  Target,
  Upload,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { CommandPalette, type PaletteCommand } from "@/components/command/CommandPalette";
import { KeyboardShortcutsModal } from "@/components/command/KeyboardShortcutsModal";
import { GuidedDemoOverlay, type GuidedStepSpec } from "@/components/demo/GuidedDemoOverlay";
import { DatasetUploadModal } from "@/components/datasets/DatasetUploadModal";
import { ConnectionAndGateBar } from "@/components/feedback/ConnectionAndGateBar";
import { HazardControlsPanel } from "@/components/hazards/HazardControlsPanel";
import { JobsAndExportsPanel } from "@/components/jobs/JobsAndExportsPanel";
import { LayerManagerPanel } from "@/components/layers/LayerManagerPanel";
import { MissionNavigatorPanel } from "@/components/mission/MissionNavigatorPanel";
import { HumanVerificationPanel } from "@/components/reviews/HumanVerificationPanel";
import { BoulderCatalogueTable } from "@/components/scientific/BoulderCatalogueTable";
import { BoulderInspector } from "@/components/scientific/BoulderInspector";
import { CellInspectorPanel } from "@/components/scientific/CellInspectorPanel";
import { EvidenceDashboardPanel } from "@/components/scientific/EvidenceDashboardPanel";
import { Button, ErrorBanner, HazardClassBadge } from "@/components/ui/Primitives";
import { CesiumDynamicHost } from "@/components/viewer/CesiumDynamicHost";
import LunarTerrain3DViewer from "@/components/viewer/LunarTerrain3DViewer";
import Regional2DCanvas, { resolveFeaturePixelGeometry } from "@/components/viewer/Regional2DCanvas";
import {
  useAnalysesQuery,
  useAnalysisDetailQuery,
  useAnalysisStatusQuery,
  useBoulderDetailQuery,
  useBoulderSpatialQuery,
  useCancelJobMutation,
  useCompareScenariosMutation,
  useComparisonResultsQuery,
  useCreateExportMutation,
  useCreateScenarioMutation,
  useDatasetMetadataQuery,
  useDatasetsQuery,
  useEvidenceSummaryQuery,
  useExportsQuery,
  useHazardRecalculateMutation,
  useHazardSummaryQuery,
  useHealthQuery,
  useJobEventsQuery,
  useJobStatusQuery,
  useLayersQuery,
  useLandingResultsQuery,
  useDuplicateScenarioMutation,
  useHeightClearanceMutation,
  useMissionAssessMutation,
  useMissionCapabilitiesQuery,
  useMissionProfilesQuery,
  useMissionReportMutation,
  useModelDetailQuery,
  useModelsQuery,
  useOptimizeLandingMutation,
  usePlanRoverMutation,
  usePointInspectMutation,
  useReadinessQuery,
  useRestoreRevisionMutation,
  useRevisionsQuery,
  useRoverResultsQuery,
  useScenariosQuery,
  useSimulateTouchdownMutation,
  useSimulationResultsQuery,
  useStartAnalysisMutation,
  useSubmitReviewMutation,
  useTerrainGridQuery,
  useTerrainMetadataQuery,
} from "@/hooks/useLunarisQueries";
import { DEFAULT_BACKEND_URL, lunarisApi, LunarisApiError } from "@/lib/api/client";
import { formatLunarLonLat, shortHash } from "@/lib/utilities/format";
import {
  useWorkspaceStore,
  type ReducedMotionPref,
  type RightPanelTab,
  type SelectedCellTarget,
} from "@/stores/workspaceStore";

function WorkspaceInner() {
  const searchParams = useSearchParams();
  const {
    activeDatasetId,
    activeAnalysisId,
    activeJobId,
    selectedModelId,
    selectedInferenceProfile,
    selectedExecutionMode,
    globeMode,
    renderView,
    verticalExaggeration,
    activeTerrainOverlayId,
    cameraCommand,
    cameraReadout,
    selectedBoulderId,
    hoveredBoulderId,
    enabledLayers,
    layerOpacities,
    activeInspectLayerId,
    boulderFilters,
    hazardDraft,
    missionDraft,
    polygonDraft,
    navigatorMode,
    selectedLanderProfileId,
    landingScreeningMode,
    selectedCandidateId,
    activeBaselineOverlay,
    selectedRoverProfileId,
    roverStartPx,
    roverDestPx,
    roverPickTarget,
    theme,
    reducedMotionPref,
    presentationMode,
    commandPaletteOpen,
    shortcutsModalOpen,
    guidedDemo,
    leftPanelCollapsed,
    rightPanelCollapsed,
    bottomPanelCollapsed,
    leftPanelWidth,
    rightPanelWidth,
    activeRightTab,
    setActiveDatasetId,
    setActiveAnalysisId,
    setActiveJobId,
    setModelAndProfile,
    setGlobeMode,
    setRenderView,
    setVerticalExaggeration,
    setActiveTerrainOverlayId,
    dispatchCameraCommand,
    setCameraReadout,
    selectBoulder,
    setHoveredBoulder,
    selectCell,
    toggleLayer,
    setLayerOpacity,
    setActiveInspectLayerId,
    updateBoulderFilters,
    updateHazardDraft,
    resetHazardDraft,
    updateMissionDraft,
    startPolygonDraft,
    setPolygonPoints,
    undoPolygonEdit,
    redoPolygonEdit,
    setSelectedVertexIndex,
    cancelPolygonDraft,
    toggleTheme,
    setReducedMotionPref,
    togglePresentationMode,
    setPresentationMode,
    setCommandPaletteOpen,
    setShortcutsModalOpen,
    startGuidedDemo,
    setGuidedDemoStep,
    toggleGuidedDemoPause,
    exitGuidedDemo,
    selectedSimCandidateId,
    selectedSampleIndex,
    togglePanel,
    setPanelWidth,
    setActiveRightTab,
    setNavigatorMode,
    setSelectedLanderProfileId,
    setLandingScreeningMode,
    setSelectedCandidateId,
    setActiveBaselineOverlay,
    setSelectedRoverProfileId,
    setRoverStartPx,
    setRoverDestPx,
    setRoverPickTarget,
    setSelectedSimCandidateId,
    setSelectedSampleIndex,
    resetWorkspacePreferences,
  } = useWorkspaceStore();

  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [authTokenInput, setAuthTokenInput] = useState("");
  const [reuseCachedDetections, setReuseCachedDetections] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [cursor2D, setCursor2D] = useState<{
    pxX: number;
    pxY: number;
    lonDeg: number | null;
    latDeg: number | null;
  } | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute("data-reduced-motion", reducedMotionPref);
  }, [reducedMotionPref]);

  const effectiveReducedMotion =
    reducedMotionPref === "reduce" ||
    (reducedMotionPref === "system" &&
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  const health = useHealthQuery();
  const readiness = useReadinessQuery();
  const models = useModelsQuery();
  const datasets = useDatasetsQuery();
  const analyses = useAnalysesQuery();

  const demoAppliedRef = useRef(false);
  const justCreatedAnalysisRef = useRef<string | null>(null);

  // Launch guided Apollo 17 tour cleanly once when `?tour=1` is passed
  useEffect(() => {
    if (searchParams.get("tour") === "1" && !guidedDemo.active) {
      startGuidedDemo();
    }
    if (searchParams.get("action") === "new-analysis") {
      setUploadModalOpen(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // Auto-select latest completed analysis for active dataset cleanly without overriding new jobs
  useEffect(() => {
    if (!analyses.data || analyses.data.length === 0) return;

    const isDemoParam = searchParams.get("demo") === "apollo17" && !demoAppliedRef.current;
    if (isDemoParam) {
      demoAppliedRef.current = true;
      setActiveDatasetId("apollo17");
      const demoAn =
        analyses.data.find(
          (a) =>
            a.dataset_id === "apollo17" &&
            (a.execution_state === "COMPLETED" || a.execution_state === "COMPLETED_WITH_LIMITATIONS")
        ) ?? analyses.data.find((a) => a.dataset_id === "apollo17");
      if (demoAn) {
        setActiveAnalysisId(demoAn.analysis_id);
      }
      return;
    }

    if (activeAnalysisId && justCreatedAnalysisRef.current === activeAnalysisId) {
      return;
    }

    const activeRow = analyses.data.find((a) => a.analysis_id === activeAnalysisId);
    const belongsToActiveDs = Boolean(activeRow && activeRow.dataset_id === activeDatasetId);
    if (!belongsToActiveDs) {
      const completed =
        analyses.data.find(
          (a) =>
            a.dataset_id === activeDatasetId &&
            (a.execution_state === "COMPLETED" || a.execution_state === "COMPLETED_WITH_LIMITATIONS")
        ) ?? analyses.data.find((a) => a.dataset_id === activeDatasetId);
      setActiveAnalysisId(completed?.analysis_id ?? null);
    }
  }, [analyses.data, activeAnalysisId, activeDatasetId, searchParams, setActiveDatasetId, setActiveAnalysisId]);

  const startAnalysisMut = useStartAnalysisMutation();
  const statusQuery = useAnalysisStatusQuery(activeAnalysisId, startAnalysisMut.isPending);
  const effectiveState = statusQuery.data?.execution_state;
  const isCompleted =
    effectiveState === "COMPLETED" || effectiveState === "COMPLETED_WITH_LIMITATIONS";

  // Automatically track latest job_id on the active analysis so SSE / reconnection survives navigation
  useEffect(() => {
    const serverJob = statusQuery.data?.latest_job_id ?? null;
    if (serverJob && !activeJobId) {
      setActiveJobId(serverJob);
    }
  }, [statusQuery.data?.latest_job_id, activeJobId, setActiveJobId]);

  const datasetMeta = useDatasetMetadataQuery(activeDatasetId);
  const modelDetail = useModelDetailQuery(selectedModelId);
  const analysisDetail = useAnalysisDetailQuery(activeAnalysisId);
  const layersQuery = useLayersQuery(activeAnalysisId, isCompleted);
  const hazardSummaryQuery = useHazardSummaryQuery(activeAnalysisId, isCompleted);
  const evidenceQuery = useEvidenceSummaryQuery(activeAnalysisId, isCompleted);
  const bouldersSpatialQuery = useBoulderSpatialQuery(activeAnalysisId, boulderFilters, isCompleted);
  const boulderDetailQuery = useBoulderDetailQuery(activeAnalysisId, selectedBoulderId);
  const revisionsQuery = useRevisionsQuery(activeAnalysisId, isCompleted);
  const exportsQuery = useExportsQuery(activeAnalysisId, isCompleted);
  const missionProfilesQuery = useMissionProfilesQuery();
  const landingResultsQuery = useLandingResultsQuery(activeAnalysisId, isCompleted);
  const roverResultsQuery = useRoverResultsQuery(activeAnalysisId, isCompleted);
  const simulationResultsQuery = useSimulationResultsQuery(activeAnalysisId, isCompleted);
  const scenariosQuery = useScenariosQuery(activeAnalysisId, isCompleted);
  const comparisonResultsQuery = useComparisonResultsQuery(activeAnalysisId, isCompleted);
  const missionCapabilitiesQuery = useMissionCapabilitiesQuery(activeAnalysisId, isCompleted);
  const jobStatusQuery = useJobStatusQuery(activeJobId, Boolean(activeJobId));
  const isJobTerminal = ["COMPLETED", "SUCCEEDED", "FAILED", "CANCELLED"].includes(
    jobStatusQuery.data?.status ?? ""
  );
  const jobEventsQuery = useJobEventsQuery(activeJobId, Boolean(activeJobId), isJobTerminal);

  // Auto-refresh analysis & Stage 06 mission queries when an attached background job finishes
  useEffect(() => {
    const js = jobStatusQuery.data?.status;
    if (js === "COMPLETED" || js === "SUCCEEDED") {
      void statusQuery.refetch();
      void layersQuery.refetch();
      void hazardSummaryQuery.refetch();
      void bouldersSpatialQuery.refetch();
      void revisionsQuery.refetch();
      void exportsQuery.refetch();
      void landingResultsQuery.refetch();
      void roverResultsQuery.refetch();
      void simulationResultsQuery.refetch();
      void scenariosQuery.refetch();
      void comparisonResultsQuery.refetch();
      void missionCapabilitiesQuery.refetch();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobStatusQuery.data?.status, jobStatusQuery.data?.updated_utc]);

  // Tier B (non-georeferenced) imagery automatically enforces 2D Image-Local Canvas
  const isGeoreferenced = datasetMeta.data?.coordinate_system_mode !== "image_local";
  const effectiveRenderView = isGeoreferenced ? renderView : "regional2d";

  const terrainMetaQuery = useTerrainMetadataQuery(
    activeAnalysisId,
    isCompleted && (effectiveRenderView === "terrain3d" || isGeoreferenced)
  );
  const terrainGridQuery = useTerrainGridQuery(
    activeAnalysisId,
    2,
    isCompleted && effectiveRenderView === "terrain3d" && Boolean(terrainMetaQuery.data?.available)
  );

  const hazardRecalcMut = useHazardRecalculateMutation(activeAnalysisId);
  const missionAssessMut = useMissionAssessMutation(activeAnalysisId);
  const optimizeLandingMut = useOptimizeLandingMutation(activeAnalysisId);
  const planRoverMut = usePlanRoverMutation(activeAnalysisId);
  const simulateMut = useSimulateTouchdownMutation(activeAnalysisId);
  const createScenarioMut = useCreateScenarioMutation(activeAnalysisId);
  const duplicateScenarioMut = useDuplicateScenarioMutation(activeAnalysisId);
  const compareMut = useCompareScenariosMutation(activeAnalysisId);
  const heightCheckMut = useHeightClearanceMutation(activeAnalysisId);
  const missionReportMut = useMissionReportMutation(activeAnalysisId);
  const pointInspectMut = usePointInspectMutation(activeAnalysisId);
  const cancelJobMut = useCancelJobMutation();
  const submitReviewMut = useSubmitReviewMutation(activeAnalysisId);
  const restoreRevMut = useRestoreRevisionMutation(activeAnalysisId);
  const createExportMut = useCreateExportMutation(activeAnalysisId);

  // Trigger a fresh analysis run automatically if Apollo 17 demo is opened with zero analyses in DB
  useEffect(() => {
    if (
      analyses.data &&
      analyses.data.length === 0 &&
      health.data?.status === "ok" &&
      !startAnalysisMut.isPending &&
      !startAnalysisMut.isSuccess
    ) {
      startAnalysisMut.mutate(
        {
          dataset_id: "apollo17",
          model_id: "lunaris-v3-exp-c-yolo26s-seg",
          inference_profile: "regional_scan",
          execution_mode: "research",
          reuse_cached_detections: true,
          is_demonstration: true,
        },
        {
          onSuccess: (accepted) => {
            setActiveAnalysisId(accepted.analysis_id);
          },
        }
      );
    }
  }, [analyses.data, health.data?.status, startAnalysisMut, setActiveAnalysisId]);

  const layers = useMemo(() => layersQuery.data?.layers ?? [], [layersQuery.data]);
  const boulders = useMemo(
    () =>
      bouldersSpatialQuery.data?.features ??
      bouldersSpatialQuery.data?.feature_collection?.features ??
      [],
    [bouldersSpatialQuery.data]
  );

  const handleSelectCell = (cell: SelectedCellTarget) => {
    selectCell(cell);
    selectBoulder(null);
    pointInspectMut.mutate({
      layerId: cell.layerId || activeInspectLayerId,
      lon_deg: cell.lonDeg ?? undefined,
      lat_deg: cell.latDeg ?? undefined,
      px_x: cell.lonDeg === null ? cell.pxX : undefined,
      px_y: cell.latDeg === null ? cell.pxY : undefined,
    });
  };

  const handleStartNewAnalysis = () => {
    startAnalysisMut.mutate(
      {
        dataset_id: activeDatasetId,
        model_id: selectedModelId,
        inference_profile: selectedInferenceProfile,
        execution_mode: selectedExecutionMode,
        reuse_cached_detections: reuseCachedDetections,
        hazard_configuration: hazardDraft,
        mission_requirements: missionDraft,
        is_demonstration: activeDatasetId === "apollo17" && reuseCachedDetections,
      },
      {
        onSuccess: (accepted) => {
          justCreatedAnalysisRef.current = accepted.analysis_id;
          setActiveAnalysisId(accepted.analysis_id);
          setActiveJobId(accepted.job_id);
          setActiveRightTab("jobs");
        },
      }
    );
  };

  const toggleFullscreen = async () => {
    try {
      if (!document.fullscreenElement) {
        await document.documentElement.requestFullscreen();
        setIsFullscreen(true);
      } else {
        await document.exitFullscreen();
        setIsFullscreen(false);
      }
    } catch {
      // Ignore environments restricting fullscreen
    }
  };

  const beginPanelResize = (side: "left" | "right", startX: number, initialWidth: number) => {
    const onMove = (e: MouseEvent) => {
      const dx = e.clientX - startX;
      setPanelWidth(side, side === "left" ? initialWidth + dx : initialWidth - dx);
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  // Guided 16-Step Apollo 17 Scientific Walkthrough (TASK 07)
  const guidedSteps: GuidedStepSpec[] = useMemo(
    () => [
      {
        id: 1,
        title: "LUNARIS V3.1 Objective & Honest Gates",
        narrative:
          "LUNARIS maps boulder hazards on the lunar surface with explicit scale, resolution, and G1/G2 gate transparency—never blending unknown terrain into false safety.",
        highlightNote: "Notice G1: NOT_PASSED (EXP-C fallback) remains visibly anchored.",
        onEnter: () => {
          setRenderView("globe");
          setGlobeMode("discovery");
          setActiveRightTab("intelligence");
        },
      },
      {
        id: 2,
        title: "Locate Apollo 17 Taurus-Littrow on the Moon Sphere",
        narrative:
          "The CesiumJS globe operates strictly on IAU_2015:30100 (R = 1,737,400 m spherical Moon), positioning the 504x504 m AOI at 20.19 deg N, 30.77 deg E.",
        highlightNote: "Discovery Mode frames the Taurus-Littrow AOI offline with 0 CDN calls.",
        onEnter: () => {
          setRenderView("globe");
          dispatchCameraCommand("fly_apollo17");
        },
      },
      {
        id: 3,
        title: "Open Registered 0.6 m/px Regional Imagery",
        narrative:
          "Switch to the 2D Regional Canvas to inspect pixel-aligned NAC imagery via lunaris-local-pyramid-v1 with a true lunar metric scale bar.",
        highlightNote: "Viewport switched to 2D Regional Canvas (840x840 px at 0.60 m/px).",
        onEnter: () => {
          setRenderView("regional2d");
          dispatchCameraCommand("fit_analysis");
        },
      },
      {
        id: 4,
        title: "Inspect Mapped Boulder Polygons",
        narrative:
          "Vector boundaries overlay directly in image space, sortable by Feret diameter, equivalent circular diameter, and raw detection confidence.",
        highlightNote: "Displaying mapped Apollo 17 candidate footprints.",
        onEnter: () => {
          updateBoulderFilters({ showPolygons: true });
          setActiveRightTab("intelligence");
        },
      },
      {
        id: 5,
        title: "Select an Individual Boulder Candidate",
        narrative:
          "Select candidate orthomosaic_b0001 to query exact backend physical geometry rather than client-approximated area.",
        highlightNote: "Selected orthomosaic_b0001 across 2D Canvas & Inspector.",
        onEnter: () => {
          if (boulders[0]) selectBoulder(boulders[0].properties.boulder_id);
        },
      },
      {
        id: 6,
        title: "Audit Measurements & Missing Vertical Height",
        narrative:
          "Feret and circular diameter come from calibrated lunar GSD, while vertical photometry height remains honestly null where solar acquisition geometry is unavailable.",
        highlightNote: "Height shows 'Unavailable (solar geometry missing)', never 0.",
        onEnter: () => {
          setActiveRightTab("intelligence");
        },
      },
      {
        id: 7,
        title: "Enable Hazard Classification Layer",
        narrative:
          "Categorical hazard masks use nearest-neighbor sharp edges so HIGH_MAPPED_HAZARD, CAUTION, and UNKNOWN never blur.",
        highlightNote: "Hazard layer & Terrain Slope visible in Left Layers drawer.",
        onEnter: () => {
          toggleLayer("hazard_classification", true);
        },
      },
      {
        id: 8,
        title: "Adjust Illustrative Hazard Thresholds",
        narrative:
          "Open Hazard Controls to tune illustrative caution/high cutoffs in real time—without re-executing the AI detector.",
        highlightNote: "Open Hazards tab -> Try Conservative or Permissive presets.",
        onEnter: () => {
          setActiveRightTab("hazards");
        },
      },
      {
        id: 9,
        title: "Observe Fast Backend Cache Recalculation",
        narrative:
          "Threshold changes recalculate grid hazards synchronously from persisted evidence caches in tens of milliseconds.",
        highlightNote: "Check Version hN badge and Cache HIT duration under Hazards.",
        onEnter: () => {
          setActiveRightTab("hazards");
        },
      },
      {
        id: 10,
        title: "Explain UNKNOWN & Unsupported Detectability",
        narrative:
          "Under G1 unpassed fallback, LOW_MAPPED_HAZARD stays blocked at 0% and objects below the 5 px (3.0 m) provisional floor remain UNKNOWN.",
        highlightNote: "Safe green zones are never fabricated over unvalidated detectability.",
        onEnter: () => {
          setActiveInspectLayerId("unknown_reason_mask");
        },
      },
      {
        id: 11,
        title: "Switch to DEM-Derived 3D Apollo 17 Terrain",
        narrative:
          "Drape registered imagery/slope/hazards directly over the 2.0 m/px lunar DEM elevation mesh with adjustable visual exaggeration.",
        highlightNote: "Viewport switched to DEM-Derived 3D Terrain (2.0 m/px).",
        onEnter: () => {
          setRenderView("terrain3d");
        },
      },
      {
        id: 12,
        title: "Compare Illustrative Rover vs Lander Screening",
        narrative:
          "Rover (0.5 m) returns UNSUPPORTED at 0.60 m/px GSD, demonstrating scale-aware mission compatibility reasoning.",
        highlightNote: "Open Mission tab -> Compare Rover vs Lander profiles.",
        onEnter: () => {
          setActiveRightTab("mission");
        },
      },
      {
        id: 13,
        title: "Demonstrate Audited Human Verification",
        narrative:
          "Open Review & Polygon Editor to submit clearly labeled demonstration-only adjudication without overwriting AI baseline records.",
        highlightNote: "Open Review tab (`is_demonstration_only` checked).",
        onEnter: () => {
          setRenderView("regional2d");
          setActiveRightTab("review");
        },
      },
      {
        id: 14,
        title: "Restore Baseline Revision Cleanly",
        narrative:
          "Revision History preserves every parent hash (`expected_parent_revision_id`) and supports audited restore to `rev_0000_ai_baseline`.",
        highlightNote: "Revision Timeline visible in lower Review panel.",
        onEnter: () => {
          setActiveRightTab("review");
        },
      },
      {
        id: 15,
        title: "Inspect 6-Domain Scientific Evidence Dashboard",
        narrative:
          "Audit source hashes, SFD diameter bins, model validation metrics, and explicit combined_accuracy_or_safety_pct = null.",
        highlightNote: "Open Intel tab -> Inspect 6-domain evidence cards.",
        onEnter: () => {
          setActiveRightTab("evidence");
        },
      },
      {
        id: 16,
        title: "Generate SHA-256 Verified Scientific Export",
        narrative:
          "Trigger `LUNARIS_ANALYSIS.zip` packaging with complete manifests, hazard rasters, revision audit, and checksum verification.",
        highlightNote: "Open Exports tab -> Click Generate Scientific Export.",
        onEnter: () => {
          setActiveRightTab("jobs");
        },
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [boulders]
  );

  // Command Palette Registry (TASK 04)
  const paletteCommands: PaletteCommand[] = useMemo(
    () => [
      {
        id: "open-apollo17",
        category: "Dataset",
        label: "Open Apollo 17 Demonstration",
        keywords: "demo region reset",
        run: () => {
          setActiveDatasetId("apollo17");
          setRenderView("globe");
          dispatchCameraCommand("fly_apollo17");
        },
      },
      {
        id: "start-guided-tour",
        category: "Demo",
        label: "Start Guided 16-Step Apollo 17 Tour",
        keywords: "walkthrough tutorial",
        run: () => startGuidedDemo(),
      },
      {
        id: "start-analysis",
        category: "Analysis",
        label: "Run Active Analysis Session",
        keywords: "inference scan execute",
        run: () => handleStartNewAnalysis(),
      },
      {
        id: "open-upload",
        category: "Dataset",
        label: "Upload New Lunar Dataset (Tier A / Tier B)",
        keywords: "geotiff png library",
        run: () => setUploadModalOpen(true),
      },
      {
        id: "view-globe",
        category: "Viewport",
        label: "Switch to 3D Lunar Globe",
        shortcut: "1",
        disabled: !isGeoreferenced,
        disabledReason: "Tier B image-local dataset lacks lunar georeferencing",
        run: () => setRenderView("globe"),
      },
      {
        id: "view-2d",
        category: "Viewport",
        label: "Switch to 2D Regional Canvas",
        shortcut: "2",
        run: () => setRenderView("regional2d"),
      },
      {
        id: "view-terrain3d",
        category: "Viewport",
        label: "Switch to DEM-Derived 3D Terrain",
        shortcut: "3",
        disabled: !isGeoreferenced || !terrainMetaQuery.data?.available,
        disabledReason: "Requires registered DEM raster (unavailable on Tier B / image-local)",
        run: () => setRenderView("terrain3d"),
      },
      {
        id: "fit-region",
        category: "Camera",
        label: "Fit Active Lunar Region",
        shortcut: "F",
        run: () => dispatchCameraCommand("fit_analysis"),
      },
      {
        id: "tab-catalogue",
        category: "Inspect",
        label: "Open Boulder Catalogue & Inspector",
        run: () => setActiveRightTab("intelligence"),
      },
      {
        id: "tab-intel",
        category: "Science",
        label: "Open Scientific Intelligence & Model Evidence",
        run: () => setActiveRightTab("evidence"),
      },
      {
        id: "tab-hazards",
        category: "Hazards",
        label: "Open Dynamic Hazard Controls",
        run: () => setActiveRightTab("hazards"),
      },
      {
        id: "tab-mission",
        category: "Mission",
        label: "Open Navigator: Landing & Footprint Optimization",
        run: () => {
          setActiveRightTab("mission");
          setNavigatorMode("LANDING");
        },
      },
      {
        id: "tab-rover",
        category: "Mission",
        label: "Open Navigator: LUNARIS Rover Pathfinder (A*)",
        run: () => {
          setActiveRightTab("mission");
          setNavigatorMode("ROVER");
        },
      },
      {
        id: "tab-review",
        category: "Review",
        label: "Open Human Verification & Revision Timeline",
        run: () => setActiveRightTab("review"),
      },
      {
        id: "tab-exports",
        category: "Exports",
        label: "Open Live Jobs & Scientific Exports",
        run: () => setActiveRightTab("jobs"),
      },
      {
        id: "toggle-hazard-layer",
        category: "Layers",
        label: "Toggle Hazard Classification Layer",
        run: () => toggleLayer("hazard_classification"),
      },
      {
        id: "toggle-density-layer",
        category: "Layers",
        label: "Toggle Moving-Window Boulder Density Layer",
        run: () => toggleLayer("boulder_density"),
      },
      {
        id: "toggle-slope-layer",
        category: "Layers",
        label: "Toggle Terrain Slope Layer",
        run: () => toggleLayer("terrain_slope"),
      },
      {
        id: "toggle-presentation",
        category: "View",
        label: presentationMode ? "Exit Presentation Mode" : "Enter Presentation Mode",
        run: () => togglePresentationMode(),
      },
      {
        id: "toggle-theme",
        category: "View",
        label: `Switch to ${theme === "dark" ? "Light" : "Dark"} Theme`,
        run: () => toggleTheme(),
      },
      {
        id: "reset-workspace",
        category: "Workspace",
        label: "Reset Workspace Layout & Preferences",
        run: () => resetWorkspacePreferences(),
      },
      {
        id: "open-shortcuts",
        category: "Help",
        label: "Open Keyboard Shortcuts Reference",
        shortcut: "?",
        run: () => setShortcutsModalOpen(true),
      },
      {
        id: "gated-solar",
        category: "Gated",
        label: "Run Shadow Height Photometry",
        disabled: true,
        disabledReason: "SOLAR_GEOMETRY_UNAVAILABLE: acquisition incidence/azimuth missing on Apollo 17 mosaic",
        run: () => {},
      },
      {
        id: "gated-e01",
        category: "Gated",
        label: "Select E01 GPU Retrained Detector",
        disabled: true,
        disabledReason: "Model checkpoint pending RTX 5070 GPU training & G1 validation",
        run: () => {},
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [isGeoreferenced, terrainMetaQuery.data?.available, presentationMode, theme]
  );

  // Global Keyboard Interaction System (TASK 05 — safely skips text fields!)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
        return;
      }

      if (e.key === "Escape") {
        if (commandPaletteOpen) {
          setCommandPaletteOpen(false);
          return;
        }
        if (shortcutsModalOpen) {
          setShortcutsModalOpen(false);
          return;
        }
        if (uploadModalOpen) {
          setUploadModalOpen(false);
          return;
        }
        if (settingsOpen) {
          setSettingsOpen(false);
          return;
        }
        if (polygonDraft.mode !== "idle") {
          cancelPolygonDraft();
          return;
        }
      }

      const target = e.target as HTMLElement | null;
      const isEditingInput =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);
      if (isEditingInput) return;

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        if (polygonDraft.mode !== "idle") {
          e.preventDefault();
          if (e.shiftKey) redoPolygonEdit();
          else undoPolygonEdit();
        }
        return;
      }

      if (e.ctrlKey || e.metaKey || e.altKey) return;

      if (e.key === "1" && isGeoreferenced) {
        setRenderView("globe");
      } else if (e.key === "2") {
        setRenderView("regional2d");
      } else if (e.key === "3" && isGeoreferenced && terrainMetaQuery.data?.available) {
        setRenderView("terrain3d");
      } else if (e.key.toLowerCase() === "f") {
        dispatchCameraCommand("fit_analysis");
      } else if (e.key === "?") {
        setShortcutsModalOpen(!shortcutsModalOpen);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    commandPaletteOpen,
    shortcutsModalOpen,
    uploadModalOpen,
    settingsOpen,
    polygonDraft.mode,
    isGeoreferenced,
    terrainMetaQuery.data?.available,
    setCommandPaletteOpen,
    setShortcutsModalOpen,
    cancelPolygonDraft,
    undoPolygonEdit,
    redoPolygonEdit,
    setRenderView,
    dispatchCameraCommand,
  ]);

  const missionCompatResult =
    missionAssessMut.data?.mission_compatibility ??
    ((analysisDetail.data?.manifest?.mission_compatibility as Record<string, unknown> | undefined) ?? null);

  return (
    <div
      className={`flex h-screen w-screen flex-col overflow-hidden bg-[var(--bg-canvas)] text-[var(--text-primary)] ${
        presentationMode ? "presentation-mode" : ""
      }`}
    >
      {/* TOP COMMAND BAR */}
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2">
        <div className="flex flex-wrap items-center gap-2.5">
          <Link href="/" className="flex items-center gap-2 hover:opacity-90">
            <div className="flex h-7 w-7 items-center justify-center rounded border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/10 text-[var(--accent-primary)]">
              <Moon className="h-4 w-4" />
            </div>
            <span className="font-display text-sm font-bold tracking-wide">LUNARIS V3.1</span>
          </Link>

          <div className="hidden h-4 w-px bg-[var(--border-subtle)] sm:block" />

          {/* Discovery / Exploration Toggle */}
          {!presentationMode && (
            <div className="flex rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 text-[11px]">
              <button
                type="button"
                onClick={() => setGlobeMode("discovery")}
                className={`rounded px-2 py-0.5 font-medium transition-colors ${
                  globeMode === "discovery"
                    ? "bg-[var(--accent-primary)] text-[#051018]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                Discovery
              </button>
              <button
                type="button"
                onClick={() => setGlobeMode("exploration")}
                className={`rounded px-2 py-0.5 font-medium transition-colors ${
                  globeMode === "exploration"
                    ? "bg-[var(--accent-secondary)] text-white"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                Exploration
              </button>
            </div>
          )}

          {/* 3D Globe / 2D Regional / 3D DEM Terrain Switcher */}
          <div className="flex rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 text-[11px]">
            <button
              type="button"
              disabled={!isGeoreferenced}
              title={
                isGeoreferenced
                  ? "CesiumJS Spherical Moon 3D View (Key 1)"
                  : "3D Globe disabled for Tier B non-georeferenced imagery"
              }
              onClick={() => setRenderView("globe")}
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-medium disabled:opacity-40 ${
                effectiveRenderView === "globe"
                  ? "bg-[var(--accent-primary)]/20 text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              <Globe className="h-3 w-3" />
              <span>Lunar Globe</span>
            </button>
            <button
              type="button"
              title="2D Pixel-Aligned Regional Inspection (Key 2)"
              onClick={() => setRenderView("regional2d")}
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-medium ${
                effectiveRenderView === "regional2d"
                  ? "bg-[var(--accent-primary)]/20 text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              <MapIcon className="h-3 w-3" />
              <span>2D Regional</span>
            </button>
            <button
              type="button"
              disabled={!isGeoreferenced || !terrainMetaQuery.data?.available}
              title={
                terrainMetaQuery.data?.available
                  ? "DEM-Derived 3D Apollo 17 Terrain Surface (Key 3)"
                  : "DEM 3D Terrain requires registered planar DEM elevation grid"
              }
              onClick={() => setRenderView("terrain3d")}
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-medium disabled:opacity-40 ${
                effectiveRenderView === "terrain3d"
                  ? "bg-[var(--accent-primary)]/20 text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)]"
              }`}
            >
              <Mountain className="h-3 w-3" />
              <span>3D Terrain</span>
            </button>
          </div>

          <span className="hidden font-mono-tech text-[11px] text-[var(--text-secondary)] 2xl:inline">
            Dataset: <strong className="text-[var(--text-primary)]">{activeDatasetId}</strong> • Analysis:{" "}
            <strong className="text-[var(--text-primary)]">{activeAnalysisId ?? "none"}</strong>
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <ConnectionAndGateBar
            health={health.data}
            readiness={readiness.data}
            isError={health.isError}
            isFetching={health.isFetching}
            hasCachedData={Boolean(analysisDetail.data)}
            onRefresh={() => {
              void health.refetch();
              void readiness.refetch();
            }}
          />

          <Button
            size="xs"
            variant="secondary"
            onClick={() => setCommandPaletteOpen(true)}
            aria-label="Open Command Palette"
            title="Global Command Palette (Ctrl+K)"
          >
            <Command className="h-3 w-3 text-[var(--accent-primary)]" />
            <span className="hidden sm:inline">Ctrl+K</span>
          </Button>

          <Button
            size="xs"
            variant={guidedDemo.active ? "primary" : "ghost"}
            onClick={() => (guidedDemo.active ? exitGuidedDemo() : startGuidedDemo())}
            aria-label="Toggle Guided Demonstration"
            title="16-step Apollo 17 Scientific Walkthrough"
          >
            <Compass className="h-3.5 w-3.5" />
            <span className="hidden md:inline">Tour</span>
          </Button>

          <Button
            size="xs"
            variant={presentationMode ? "primary" : "ghost"}
            onClick={togglePresentationMode}
            aria-label="Toggle Presentation Mode"
            title="High-visibility demonstration layout"
          >
            <Presentation className="h-3.5 w-3.5" />
            {presentationMode && <span className="text-[10px]">Presenting</span>}
          </Button>

          <Button
            size="xs"
            variant="ghost"
            onClick={() => setShortcutsModalOpen(true)}
            aria-label="Keyboard Shortcuts"
            title="Keyboard shortcuts (?)"
          >
            <HelpCircle className="h-3.5 w-3.5" />
          </Button>

          <Button size="xs" variant="ghost" onClick={toggleTheme} aria-label="Toggle theme" title="Dark / Light theme">
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </Button>
          <Button
            size="xs"
            variant="ghost"
            onClick={() => setSettingsOpen((o) => !o)}
            aria-label="Backend settings"
            title="Connection, Accessibility & Reset Settings"
          >
            <Settings className="h-3.5 w-3.5" />
          </Button>
          <Button size="xs" variant="ghost" onClick={() => void toggleFullscreen()} aria-label="Toggle fullscreen">
            {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </Button>
        </div>
      </header>

      {/* MAIN THREE-COLUMN MISSION CONTROL */}
      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* LEFT WORKSPACE PANEL */}
        {!leftPanelCollapsed && (
          <aside
            style={{ width: `${leftPanelWidth}px` }}
            className="flex max-w-[85vw] shrink-0 flex-col gap-3 overflow-y-auto border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
          >
            <div className="flex items-center justify-between">
              <span className="font-display text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
                Workspace &amp; Layers
              </span>
              <button
                type="button"
                aria-label="Collapse left panel"
                onClick={() => togglePanel("left")}
                className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            </div>

            {/* Dataset & Analysis Execution Box */}
            <div className="space-y-2.5 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/40 p-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold">Region Dataset</span>
                <Button size="xs" variant="secondary" onClick={() => setUploadModalOpen(true)}>
                  <Upload className="h-3 w-3" />
                  Upload
                </Button>
              </div>
              <select
                aria-label="Select dataset"
                value={activeDatasetId}
                onChange={(e) => {
                  const nextDs = e.target.value;
                  setActiveDatasetId(nextDs);
                  const matching = analyses.data?.find(
                    (a) => a.dataset_id === nextDs && (a.execution_state === "COMPLETED" || a.execution_state === "COMPLETED_WITH_LIMITATIONS")
                  );
                  setActiveAnalysisId(matching?.analysis_id ?? null);
                }}
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-xs"
              >
                {(datasets.data ?? [{ dataset_id: "apollo17", name: "Apollo 17 Taurus-Littrow AOI" }]).map((d) => (
                  <option key={d.dataset_id} value={d.dataset_id}>
                    {d.name} ({d.dataset_id})
                  </option>
                ))}
              </select>

              <label className="flex flex-col gap-1 text-[11px]">
                <span className="text-[var(--text-secondary)]">Active Analysis Session</span>
                <select
                  aria-label="Select analysis session"
                  value={activeAnalysisId ?? ""}
                  onChange={(e) => setActiveAnalysisId(e.target.value || null)}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                >
                  <option value="">-- Run or Select Analysis --</option>
                  {(analyses.data ?? [])
                    .filter((a) => a.dataset_id === activeDatasetId)
                    .map((a) => (
                      <option key={a.analysis_id} value={a.analysis_id}>
                        {a.analysis_id} ({a.inference_profile}, h{a.hazard_version})
                      </option>
                    ))}
                </select>
              </label>

              <label className="flex flex-col gap-1 text-[11px]">
                <span className="text-[var(--text-secondary)]">Detector Model</span>
                <select
                  aria-label="Select AI detector model"
                  value={selectedModelId}
                  onChange={(e) => setModelAndProfile(e.target.value, selectedInferenceProfile)}
                  className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
                >
                  {(models.data ?? []).map((m) => (
                    <option key={m.model_id} value={m.model_id} disabled={!m.checkpoint_available}>
                      {m.model_id} {!m.checkpoint_available ? "(Pending GPU Weights)" : "(Provisional Fallback)"}
                    </option>
                  ))}
                </select>
              </label>

              <div className="grid grid-cols-2 gap-2 text-[11px]">
                <label className="flex flex-col gap-1">
                  <span className="text-[var(--text-secondary)]">Profile</span>
                  <select
                    aria-label="Inference profile"
                    value={selectedInferenceProfile}
                    onChange={(e) =>
                      setModelAndProfile(
                        selectedModelId,
                        e.target.value as "quick_scan" | "regional_scan" | "precision_scan"
                      )
                    }
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-1 text-xs"
                  >
                    <option value="quick_scan">Quick Scan</option>
                    <option value="regional_scan">Regional Scan</option>
                    <option value="precision_scan">Precision Scan</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className="text-[var(--text-secondary)]">Mode</span>
                  <select
                    aria-label="Execution mode"
                    value={selectedExecutionMode}
                    onChange={(e) =>
                      setModelAndProfile(
                        selectedModelId,
                        selectedInferenceProfile,
                        e.target.value as "essential" | "scientific" | "research"
                      )
                    }
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-1 text-xs"
                  >
                    <option value="essential">Essential</option>
                    <option value="scientific">Scientific</option>
                    <option value="research">Research</option>
                  </select>
                </label>
              </div>

              <label className="flex items-center gap-2 text-[11px] text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={reuseCachedDetections}
                  onChange={(e) => setReuseCachedDetections(e.target.checked)}
                />
                <span>Reuse verified cached detections (fast)</span>
              </label>

              <Button
                variant="primary"
                size="sm"
                className="w-full"
                disabled={startAnalysisMut.isPending}
                onClick={handleStartNewAnalysis}
              >
                <Play className="h-3.5 w-3.5" />
                {startAnalysisMut.isPending ? "Submitting Job..." : "Run Analysis Session"}
              </Button>

              {startAnalysisMut.error && (
                <ErrorBanner
                  title="Analysis Submission Failed"
                  detail={
                    startAnalysisMut.error instanceof LunarisApiError
                      ? startAnalysisMut.error.detail
                      : startAnalysisMut.error.message
                  }
                />
              )}
            </div>

            {/* Dynamic Scientific Layer Registry */}
            {layers.length > 0 ? (
              <LayerManagerPanel
                layers={layers}
                enabledLayers={enabledLayers}
                layerOpacities={layerOpacities}
                activeInspectLayerId={activeInspectLayerId}
                boulderFilters={boulderFilters}
                onToggleLayer={toggleLayer}
                onSetOpacity={setLayerOpacity}
                onSetInspectLayer={setActiveInspectLayerId}
                onUpdateBoulderFilters={updateBoulderFilters}
              />
            ) : (
              <div className="rounded border border-[var(--border-subtle)] p-3 text-xs text-[var(--text-secondary)]">
                <Layers className="mb-1 h-4 w-4 text-[var(--accent-primary)]" />
                {statusQuery.data?.execution_state === "PENDING" || statusQuery.data?.execution_state === "RUNNING"
                  ? `Worker running phase: ${statusQuery.data.job_phase ?? "PROCESSING"} (${Math.round(
                      (statusQuery.data.progress_fraction ?? 0) * 100
                    )}%)`
                  : "Run or select a completed analysis to populate the 19-layer registry."}
              </div>
            )}
          </aside>
        )}

        {/* LEFT PANEL RESIZE HANDLE */}
        {!leftPanelCollapsed && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize left drawer"
            onMouseDown={(e) => beginPanelResize("left", e.clientX, leftPanelWidth)}
            className="hidden w-1 shrink-0 cursor-col-resize bg-transparent transition-colors hover:bg-[var(--accent-primary)]/50 md:block"
          />
        )}

        {/* CENTRAL DOMINANT VIEWPORT */}
        <main className="relative min-w-0 flex-1 overflow-hidden bg-[#06090f]">
          {leftPanelCollapsed && (
            <button
              type="button"
              aria-label="Expand left panel"
              onClick={() => togglePanel("left")}
              className="absolute left-3 top-3 z-20 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)]/90 p-1.5 text-[var(--text-primary)]"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          )}
          {rightPanelCollapsed && (
            <button
              type="button"
              aria-label="Expand right panel"
              onClick={() => togglePanel("right")}
              className="absolute right-2 top-14 z-20 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)]/90 p-1.5 text-[var(--text-primary)]"
            >
              <PanelRightOpen className="h-4 w-4" />
            </button>
          )}

          {effectiveRenderView === "globe" ? (
            <CesiumDynamicHost
              analysisId={activeAnalysisId}
              layers={layers}
              enabledLayers={enabledLayers}
              layerOpacities={layerOpacities}
              boulders={boulders}
              selectedBoulderId={selectedBoulderId}
              hoveredBoulderId={hoveredBoulderId}
              showPolygons={boulderFilters.showPolygons}
              showCentroids={boulderFilters.showCentroids}
              globeMode={globeMode}
              cameraCommand={cameraCommand}
              activeInspectLayerId={activeInspectLayerId}
              onSelectBoulder={(bid) => selectBoulder(bid)}
              onSelectCell={handleSelectCell}
              onCameraChange={setCameraReadout}
            />
          ) : effectiveRenderView === "terrain3d" ? (
            <LunarTerrain3DViewer
              analysisId={activeAnalysisId}
              terrainMeta={terrainMetaQuery.data}
              terrainGrid={terrainGridQuery.data}
              isLoading={terrainMetaQuery.isLoading || terrainGridQuery.isLoading}
              error={
                terrainGridQuery.error instanceof LunarisApiError
                  ? terrainGridQuery.error.detail
                  : terrainGridQuery.error?.message ?? null
              }
              layers={layers}
              activeOverlayId={activeTerrainOverlayId}
              onChangeOverlayId={setActiveTerrainOverlayId}
              verticalExaggeration={verticalExaggeration}
              onChangeExaggeration={setVerticalExaggeration}
              boulders={boulders}
              selectedBoulderId={selectedBoulderId}
              hoveredBoulderId={hoveredBoulderId}
              showPolygons={boulderFilters.showPolygons}
              cameraCommand={cameraCommand}
              activeInspectLayerId={activeInspectLayerId}
              landingResult={landingResultsQuery.data?.latest ?? null}
              selectedCandidateId={selectedCandidateId}
              roverResult={roverResultsQuery.data?.latest ?? null}
              simulationResult={simulationResultsQuery.data?.latest ?? null}
              selectedSimCandidateId={selectedSimCandidateId}
              onSelectBoulder={(bid) => selectBoulder(bid)}
              onSelectCell={handleSelectCell}
            />
          ) : (
            <Regional2DCanvas
              analysisId={activeAnalysisId}
              layers={layers}
              enabledLayers={enabledLayers}
              layerOpacities={layerOpacities}
              boulders={boulders}
              selectedBoulderId={selectedBoulderId}
              hoveredBoulderId={hoveredBoulderId}
              showPolygons={boulderFilters.showPolygons}
              showCentroids={boulderFilters.showCentroids}
              activeInspectLayerId={activeInspectLayerId}
              cameraCommand={cameraCommand}
              polygonDraft={polygonDraft}
              landingResult={landingResultsQuery.data?.latest ?? null}
              selectedCandidateId={selectedCandidateId}
              activeBaselineOverlay={activeBaselineOverlay}
              roverResult={roverResultsQuery.data?.latest ?? null}
              roverStartPx={roverStartPx}
              roverDestPx={roverDestPx}
              roverPickTarget={roverPickTarget}
              simulationResult={simulationResultsQuery.data?.latest ?? null}
              selectedSimCandidateId={selectedSimCandidateId}
              selectedSampleIndex={selectedSampleIndex}
              onSelectSampleIndex={setSelectedSampleIndex}
              onPickRoverPointPx={(px) => {
                if (roverPickTarget === "start") setRoverStartPx(px);
                else if (roverPickTarget === "destination") setRoverDestPx(px);
                setRoverPickTarget(null);
              }}
              onSelectLandingCandidate={(cid) => setSelectedCandidateId(cid)}
              onSetPolygonPoints={setPolygonPoints}
              onSelectVertex={setSelectedVertexIndex}
              onSelectBoulder={(bid) => selectBoulder(bid)}
              onSelectCell={handleSelectCell}
              onCursorReadout={setCursor2D}
            />
          )}

          {/* Backend Offline Overlay Notice */}
          {health.isError && (
            <div className="absolute left-1/2 top-14 z-20 w-full max-w-md -translate-x-1/2 px-3">
              <ErrorBanner
                title="Local Backend Unreachable (Preserving Cached UI State)"
                detail={`Start the backend via scripts/start_lunaris.ps1 (expected at ${DEFAULT_BACKEND_URL}). Retrying cleanly without losing your selected analysis.`}
                onRetry={() => {
                  void health.refetch();
                  void readiness.refetch();
                  if (activeAnalysisId) {
                    void statusQuery.refetch();
                    void analysisDetail.refetch();
                  }
                }}
              />
            </div>
          )}

          {/* Camera Controls Toolbar (top-right inside viewport) */}
          <div className="absolute right-3 top-3 z-10 flex flex-wrap items-center gap-1 rounded border border-[var(--border-subtle)] bg-[#080b12]/90 p-1 text-[11px] text-[#edf2f7]">
            {effectiveRenderView === "globe" && (
              <Button size="xs" variant="ghost" onClick={() => dispatchCameraCommand("global_context")}>
                <Globe className="h-3 w-3" />
                Global
              </Button>
            )}
            <Button size="xs" variant="ghost" onClick={() => dispatchCameraCommand("fly_apollo17")}>
              <Target className="h-3 w-3 text-[#42d9f5]" />
              Apollo 17
            </Button>
            <Button size="xs" variant="ghost" onClick={() => dispatchCameraCommand("fit_analysis")}>
              <Compass className="h-3 w-3" />
              Fit AOI
            </Button>
            <Button size="xs" variant="ghost" onClick={() => dispatchCameraCommand("zoom_in")} aria-label="Zoom in">
              <ZoomIn className="h-3 w-3" />
            </Button>
            <Button size="xs" variant="ghost" onClick={() => dispatchCameraCommand("zoom_out")} aria-label="Zoom out">
              <ZoomOut className="h-3 w-3" />
            </Button>
            <Button size="xs" variant="ghost" onClick={() => dispatchCameraCommand("reset")} aria-label="Reset camera">
              <RotateCcw className="h-3 w-3" />
            </Button>
          </div>

          {/* Coordinate & Mode HUD */}
          {effectiveRenderView !== "terrain3d" && (
            <div className="pointer-events-none absolute bottom-3 right-3 z-10 rounded border border-[var(--border-subtle)] bg-[#080b12]/90 px-2.5 py-1.5 font-mono-tech text-[10px] text-[#edf2f7]">
              {effectiveRenderView === "globe" ? (
                <span>
                  Camera: {formatLunarLonLat(cameraReadout.lonDeg, cameraReadout.latDeg)} • Alt{" "}
                  {cameraReadout.altitudeM ? `${Math.round(cameraReadout.altitudeM).toLocaleString()} m` : "?"}
                </span>
              ) : cursor2D ? (
                <span>
                  Pixel ({Math.round(cursor2D.pxX)}, {Math.round(cursor2D.pxY)}) •{" "}
                  {formatLunarLonLat(cursor2D.lonDeg, cursor2D.latDeg)}
                </span>
              ) : (
                <span>Move cursor over imagery to inspect coordinates</span>
              )}
            </div>
          )}
        </main>

        {/* RIGHT PANEL RESIZE HANDLE */}
        {!rightPanelCollapsed && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize right panel"
            onMouseDown={(e) => beginPanelResize("right", e.clientX, rightPanelWidth)}
            className="hidden w-1 shrink-0 cursor-col-resize bg-transparent transition-colors hover:bg-[var(--accent-primary)]/50 md:block"
          />
        )}

        {/* RIGHT SCIENTIFIC INTELLIGENCE PANEL */}
        {!rightPanelCollapsed && (
          <aside
            style={{ width: `${rightPanelWidth}px` }}
            className="flex max-w-[88vw] shrink-0 flex-col border-l border-[var(--border-subtle)] bg-[var(--bg-surface)]"
          >
            <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-2 py-2">
              <div className="flex flex-wrap gap-1 text-[11px]">
                {(
                  [
                    ["intelligence", "Inspect"],
                    ["evidence", "Intel"],
                    ["hazards", "Hazards"],
                    ["mission", "Mission"],
                    ["review", "Review"],
                    ["jobs", "Exports"],
                  ] as Array<[RightPanelTab, string]>
                ).map(([tabKey, label]) => (
                  <button
                    key={tabKey}
                    type="button"
                    onClick={() => setActiveRightTab(tabKey)}
                    className={`rounded px-2 py-1 font-medium transition-colors ${
                      activeRightTab === tabKey
                        ? "bg-[var(--accent-primary)]/18 text-[var(--accent-primary)]"
                        : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <button
                type="button"
                aria-label="Collapse right panel"
                onClick={() => togglePanel("right")}
                className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                <PanelRightClose className="h-4 w-4" />
              </button>
            </div>

            <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
              {activeRightTab === "intelligence" && (
                <>
                  <BoulderInspector detail={boulderDetailQuery.data} isLoading={boulderDetailQuery.isLoading} />
                  <CellInspectorPanel inspection={pointInspectMut.data} isPending={pointInspectMut.isPending} />
                  <BoulderCatalogueTable
                    boulders={boulders}
                    selectedBoulderId={selectedBoulderId}
                    hoveredBoulderId={hoveredBoulderId}
                    onSelectBoulder={(bid) => selectBoulder(bid)}
                    onHoverBoulder={(bid) => setHoveredBoulder(bid)}
                    onStartReview={(bid) => {
                      selectBoulder(bid);
                      setActiveRightTab("review");
                    }}
                  />
                </>
              )}

              {activeRightTab === "evidence" && (
                <EvidenceDashboardPanel
                  analysis={analysisDetail.data}
                  dataset={datasetMeta.data}
                  modelDetail={modelDetail.data}
                  modelsList={models.data ?? []}
                  boulders={boulders}
                  evidenceSummary={evidenceQuery.data}
                  theme={theme}
                />
              )}

              {activeRightTab === "hazards" && (
                <HazardControlsPanel
                  draft={hazardDraft}
                  summary={hazardSummaryQuery.data}
                  isPending={hazardRecalcMut.isPending}
                  error={
                    hazardRecalcMut.error instanceof LunarisApiError
                      ? hazardRecalcMut.error.detail
                      : hazardRecalcMut.error?.message
                  }
                  onUpdateDraft={updateHazardDraft}
                  onReset={resetHazardDraft}
                  onApply={(overrideCfg) => hazardRecalcMut.mutate(overrideCfg ?? hazardDraft)}
                />
              )}

              {activeRightTab === "mission" && (
                <MissionNavigatorPanel
                  analysisId={activeAnalysisId}
                  mode={navigatorMode}
                  onSetMode={setNavigatorMode}
                  profiles={missionProfilesQuery.data?.profiles ?? []}
                  selectedLanderProfileId={selectedLanderProfileId}
                  onSelectLanderProfileId={setSelectedLanderProfileId}
                  landingScreeningMode={landingScreeningMode}
                  onSetLandingScreeningMode={setLandingScreeningMode}
                  landingResult={landingResultsQuery.data?.latest ?? null}
                  selectedCandidateId={selectedCandidateId}
                  onSelectCandidateId={setSelectedCandidateId}
                  activeBaselineOverlay={activeBaselineOverlay}
                  onSetActiveBaselineOverlay={setActiveBaselineOverlay}
                  isSubmittingLanding={optimizeLandingMut.isPending}
                  landingError={
                    optimizeLandingMut.error instanceof LunarisApiError
                      ? optimizeLandingMut.error.detail
                      : optimizeLandingMut.error?.message
                  }
                  onRunLandingOptimization={(payload) =>
                    optimizeLandingMut.mutate(payload, {
                      onSuccess: (res) => {
                        setActiveJobId(res.job_id);
                      },
                    })
                  }
                  selectedRoverProfileId={selectedRoverProfileId}
                  onSelectRoverProfileId={setSelectedRoverProfileId}
                  roverStartPx={roverStartPx}
                  roverDestPx={roverDestPx}
                  roverPickTarget={roverPickTarget}
                  onSetRoverPickTarget={setRoverPickTarget}
                  roverResult={roverResultsQuery.data?.latest ?? null}
                  isSubmittingRover={planRoverMut.isPending}
                  roverError={
                    planRoverMut.error instanceof LunarisApiError
                      ? planRoverMut.error.detail
                      : planRoverMut.error?.message
                  }
                  onRunRoverRoute={(payload) =>
                    planRoverMut.mutate(payload, {
                      onSuccess: (res) => {
                        setActiveJobId(res.job_id);
                      },
                    })
                  }
                  onSwitchTo2D={() => {
                    if (isGeoreferenced && renderView === "globe") setRenderView("regional2d");
                  }}
                  compatDraft={missionDraft}
                  compatResult={missionCompatResult as Record<string, unknown> | null}
                  gsdMPerPx={datasetMeta.data?.gsd_m_per_px ?? null}
                  isCompatPending={missionAssessMut.isPending}
                  compatError={
                    missionAssessMut.error instanceof LunarisApiError
                      ? missionAssessMut.error.detail
                      : missionAssessMut.error?.message
                  }
                  onUpdateCompatDraft={updateMissionDraft}
                  onAssessCompat={(req) => missionAssessMut.mutate(req)}
                  simulationResult={simulationResultsQuery.data?.latest ?? null}
                  selectedSimCandidateId={selectedSimCandidateId}
                  onSelectSimCandidateId={setSelectedSimCandidateId}
                  selectedSampleIndex={selectedSampleIndex}
                  onSelectSampleIndex={setSelectedSampleIndex}
                  isSubmittingSimulation={simulateMut.isPending}
                  simulationError={
                    simulateMut.error instanceof LunarisApiError
                      ? simulateMut.error.detail
                      : simulateMut.error?.message
                  }
                  onRunSimulation={(payload) =>
                    simulateMut.mutate(payload, {
                      onSuccess: (res) => {
                        setActiveJobId(res.job_id);
                      },
                    })
                  }
                  scenarios={scenariosQuery.data?.scenarios ?? []}
                  comparisonResult={comparisonResultsQuery.data?.latest ?? null}
                  isCreatingScenario={createScenarioMut.isPending}
                  isSubmittingComparison={compareMut.isPending}
                  comparisonError={
                    compareMut.error instanceof LunarisApiError
                      ? compareMut.error.detail
                      : compareMut.error?.message ??
                        (createScenarioMut.error instanceof LunarisApiError
                          ? createScenarioMut.error.detail
                          : createScenarioMut.error?.message)
                  }
                  onCreateScenario={(payload) => createScenarioMut.mutate(payload)}
                  onDuplicateScenario={(scenarioId, label) =>
                    duplicateScenarioMut.mutate({ scenarioId, label })
                  }
                  onRunComparison={(payload) =>
                    compareMut.mutate(payload, {
                      onSuccess: (res) => {
                        setActiveJobId(res.job_id);
                      },
                    })
                  }
                  missionCapabilities={missionCapabilitiesQuery.data ?? null}
                  heightCheckResult={heightCheckMut.data ?? null}
                  isCheckingHeight={heightCheckMut.isPending}
                  heightError={
                    heightCheckMut.error instanceof LunarisApiError
                      ? heightCheckMut.error.detail
                      : heightCheckMut.error?.message
                  }
                  onCheckHeightClearance={(underbody_clearance_m, use_synthetic_fixture) =>
                    heightCheckMut.mutate({ underbody_clearance_m, use_synthetic_fixture })
                  }
                  missionReport={missionReportMut.data ?? null}
                  isFetchingReport={missionReportMut.isPending}
                  onFetchMissionReport={() => missionReportMut.mutate()}
                  theme={theme}
                />
              )}

              {activeRightTab === "review" && (
                <HumanVerificationPanel
                  analysisId={activeAnalysisId}
                  activeRevisionId={statusQuery.data?.active_revision_id ?? "rev_0000_ai_baseline"}
                  isDemonstration={Boolean(analysisDetail.data?.is_demonstration)}
                  selectedBoulderId={selectedBoulderId}
                  boulderFeatures={boulders}
                  revisions={revisionsQuery.data ?? []}
                  polygonDraft={polygonDraft}
                  isSubmitting={submitReviewMut.isPending}
                  isRestoring={restoreRevMut.isPending}
                  submitError={
                    submitReviewMut.error instanceof LunarisApiError
                      ? submitReviewMut.error.detail
                      : submitReviewMut.error?.message ??
                        (restoreRevMut.error instanceof LunarisApiError
                          ? restoreRevMut.error.detail
                          : restoreRevMut.error?.message)
                  }
                  onStartPolygonDraft={startPolygonDraft}
                  onUndoPolygon={undoPolygonEdit}
                  onRedoPolygon={redoPolygonEdit}
                  onCancelDraft={cancelPolygonDraft}
                  extractSelectedPolygonPx={(feat) => {
                    const ortho = layers.find((l) => l.layer_id === "orthomosaic");
                    const res = resolveFeaturePixelGeometry(
                      feat,
                      ortho?.bounds_lonlat_deg,
                      ortho?.width_px ?? 840,
                      ortho?.height_px ?? 840
                    );
                    return res.polyPx ?? [];
                  }}
                  onSubmitReview={(params) => {
                    const parentRev = statusQuery.data?.active_revision_id ?? "rev_0000_ai_baseline";
                    submitReviewMut.mutate(
                      {
                        expected_parent_revision_id: parentRev,
                        summary_reason: params.reason,
                        is_demonstration_only: params.isDemoOnly,
                        actions: [
                          {
                            action: params.action,
                            target_boulder_id: params.targetBoulderId ?? null,
                            polygon_px: params.action === "mark_unusable_area" ? null : params.polygonPx ?? null,
                            unusable_polygon_px: params.action === "mark_unusable_area" ? params.polygonPx ?? null : null,
                            reason: params.reason,
                            notes: params.notes,
                          },
                        ],
                      },
                      {
                        onSuccess: (res) => {
                          setActiveJobId(res.job_id);
                        },
                      }
                    );
                  }}
                  onRestoreRevision={(targetRevId, isDemoOnly) => {
                    const parentRev = statusQuery.data?.active_revision_id ?? "rev_0000_ai_baseline";
                    restoreRevMut.mutate(
                      {
                        revisionId: targetRevId,
                        body: {
                          expected_parent_revision_id: parentRev,
                          reason: `Restore baseline/target revision ${targetRevId}`,
                          is_demonstration_only: isDemoOnly,
                        },
                      },
                      {
                        onSuccess: (res) => {
                          setActiveJobId(res.job_id);
                        },
                      }
                    );
                  }}
                  onRefreshRevisions={() => {
                    void statusQuery.refetch();
                    void revisionsQuery.refetch();
                  }}
                />
              )}

              {activeRightTab === "jobs" && (
                <JobsAndExportsPanel
                  analysisId={activeAnalysisId}
                  activeJobId={activeJobId}
                  jobStatus={jobStatusQuery.data}
                  jobEvents={jobEventsQuery.data ?? []}
                  exportsData={exportsQuery.data}
                  isCreatingExport={createExportMut.isPending}
                  exportError={
                    createExportMut.error instanceof LunarisApiError
                      ? createExportMut.error.detail
                      : createExportMut.error?.message
                  }
                  onCancelJob={(jid) => cancelJobMut.mutate(jid)}
                  onTriggerExport={() =>
                    createExportMut.mutate(
                      { create_zip: true, include_visualizations: true },
                      {
                        onSuccess: (res) => {
                          setActiveJobId(res.job_id);
                        },
                      }
                    )
                  }
                  onRefreshExports={() => void exportsQuery.refetch()}
                />
              )}
            </div>
          </aside>
        )}
      </div>

      {/* BOTTOM CONTROL & SCIENTIFIC STATUS BAR */}
      <footer className="shrink-0 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-[11px]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => togglePanel("bottom")}
              aria-label="Toggle bottom status drawer"
              className="inline-flex items-center gap-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              {bottomPanelCollapsed ? <PanelBottomOpen className="h-3.5 w-3.5" /> : <PanelBottomClose className="h-3.5 w-3.5" />}
              <span className="font-display font-semibold uppercase tracking-wider">Hazard Legend</span>
            </button>
            <HazardClassBadge hazardClass="LOW_MAPPED_HAZARD" />
            <HazardClassBadge hazardClass="CAUTION" />
            <HazardClassBadge hazardClass="HIGH_MAPPED_HAZARD" />
            <HazardClassBadge hazardClass="UNKNOWN" />
            <span className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] px-1.5 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)]">
              <span className="nodata-pattern inline-block h-2.5 w-2.5 rounded-sm border border-[var(--border-strong)]" />
              NODATA
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3 font-mono-tech text-[10px] text-[var(--text-secondary)]">
            <span>Model: {selectedModelId === "lunaris-v3-exp-c-yolo26s-seg" ? "EXP-C (Provisional)" : shortHash(selectedModelId, 16)}</span>
            <span>Native GSD: {datasetMeta.data?.gsd_m_per_px ? `${datasetMeta.data.gsd_m_per_px} m/px` : "N/A"}</span>
            <span>
              Inspect Target: <Crosshair className="inline h-3 w-3 text-[var(--accent-primary)]" /> {activeInspectLayerId}
            </span>
            {statusQuery.data && (
              <span>
                Revision: {statusQuery.data.active_revision_id} • h{statusQuery.data.hazard_version}
              </span>
            )}
          </div>
        </div>

        {!bottomPanelCollapsed && (
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)]/50 pt-1.5 text-[10px] text-[var(--text-secondary)]">
            <span className="flex items-center gap-1.5">
              <AlertTriangle className="h-3 w-3 text-[#f2d27f]" />
              Provisional scientific workstation outputs: Stage 02 G1 &amp; Stage 03 G2 gates NOT_PASSED; UNKNOWN denotes missing evidence or unsupported detectability, never safe terrain.
            </span>
            {!isGeoreferenced && (
              <span className="flex items-center gap-1 text-[#f2d27f]">
                <ShieldAlert className="h-3 w-3" />
                Image-Local Tier B Mode active (3D Lunar Globe &amp; lon/lat disabled)
              </span>
            )}
          </div>
        )}
      </footer>

      {/* Upload & Auth Modals */}
      <DatasetUploadModal
        open={uploadModalOpen}
        onClose={() => setUploadModalOpen(false)}
        onUploaded={(dsId) => {
          setActiveDatasetId(dsId);
          setActiveAnalysisId(null);
        }}
      />

      {settingsOpen && (
        <div
          role="dialog"
          aria-label="Backend Settings"
          className="fixed right-4 top-12 z-50 w-80 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-xs shadow-xl"
        >
          <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
            <span className="font-display font-semibold">Workspace &amp; Auth Settings</span>
            <button type="button" onClick={() => setSettingsOpen(false)} className="text-[var(--text-secondary)]">
              Close
            </button>
          </div>
          <div className="mt-2.5 space-y-2.5">
            <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
              Backend URL: {DEFAULT_BACKEND_URL}
            </div>
            <label className="flex flex-col gap-1 text-[11px]">
              <span className="text-[var(--text-secondary)]">Bearer Token (optional for LOCAL_DEMO)</span>
              <input
                type="password"
                placeholder="Paste Supabase JWT or API token"
                value={authTokenInput}
                onChange={(e) => {
                  setAuthTokenInput(e.target.value);
                  lunarisApi.setAuthToken(e.target.value.trim() || null);
                }}
                className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 font-mono-tech text-xs"
              />
            </label>
            <label className="flex flex-col gap-1 text-[11px]">
              <span className="text-[var(--text-secondary)]">Motion Preference</span>
              <select
                aria-label="Motion preference"
                value={reducedMotionPref}
                onChange={(e) => setReducedMotionPref(e.target.value as ReducedMotionPref)}
                className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-xs"
              >
                <option value="system">Follow System Setting</option>
                <option value="reduce">Always Reduced Motion</option>
                <option value="normal">Standard Restrained Motion</option>
              </select>
            </label>
            <div className="flex items-center justify-between border-t border-[var(--border-subtle)] pt-2">
              <Button
                size="xs"
                variant="secondary"
                onClick={() => {
                  resetWorkspacePreferences();
                  setSettingsOpen(false);
                }}
              >
                <RotateCcw className="h-3 w-3" />
                Reset Workspace UI
              </Button>
              {presentationMode && (
                <Button size="xs" variant="primary" onClick={() => setPresentationMode(false)}>
                  Exit Present
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      <CommandPalette
        open={commandPaletteOpen}
        commands={paletteCommands}
        reducedMotion={effectiveReducedMotion}
        onClose={() => setCommandPaletteOpen(false)}
      />

      <KeyboardShortcutsModal
        open={shortcutsModalOpen}
        onClose={() => setShortcutsModalOpen(false)}
      />

      <GuidedDemoOverlay
        active={guidedDemo.active}
        paused={guidedDemo.paused}
        stepIndex={guidedDemo.stepIndex}
        steps={guidedSteps}
        onPrev={() => {
          const next = Math.max(0, guidedDemo.stepIndex - 1);
          setGuidedDemoStep(next);
          guidedSteps[next]?.onEnter();
        }}
        onNext={() => {
          const next = Math.min(guidedSteps.length - 1, guidedDemo.stepIndex + 1);
          setGuidedDemoStep(next);
          guidedSteps[next]?.onEnter();
        }}
        onTogglePause={toggleGuidedDemoPause}
        onExit={exitGuidedDemo}
      />
    </div>
  );
}

export default function WorkspacePage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-screen items-center justify-center bg-[#080b12] font-mono-tech text-xs text-[#93a4b8]">
          Loading LUNARIS Mission Control Workspace...
        </div>
      }
    >
      <WorkspaceInner />
    </Suspense>
  );
}
