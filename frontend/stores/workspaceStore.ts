import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  HazardConfigurationInput,
  MissionRequirementsInput,
  NavigatorMissionMode,
} from "@/types/lunaris";

export type GlobeMode = "discovery" | "exploration";
export type ViewportRenderMode = "globe" | "regional2d" | "terrain3d";
export type AppTheme = "dark" | "light";
export type ExperienceLevel = "guided" | "professional" | "presentation";
export type RightPanelTab = "intelligence" | "evidence" | "hazards" | "mission" | "review" | "jobs";
export type ReducedMotionPref = "system" | "reduce" | "normal";
export type CameraCommandKind =
  | "fly_apollo17"
  | "global_context"
  | "fit_analysis"
  | "top_down"
  | "reset"
  | "zoom_in"
  | "zoom_out";

export interface SelectedCellTarget {
  row: number;
  col: number;
  lonDeg: number | null;
  latDeg: number | null;
  pxX: number;
  pxY: number;
  layerId: string;
}

export interface CameraReadoutState {
  lonDeg: number | null;
  latDeg: number | null;
  altitudeM: number | null;
}

export interface PolygonDraftState {
  mode: "idle" | "draw_new" | "edit_selected";
  actionKind: "add_missed_boulder" | "edit_polygon" | "mark_unusable_area";
  targetBoulderId: string | null;
  pointsPx: Array<[number, number]>;
  undoStack: Array<Array<[number, number]>>;
  redoStack: Array<Array<[number, number]>>;
  selectedVertexIndex: number | null;
}

export interface GuidedDemoState {
  active: boolean;
  paused: boolean;
  stepIndex: number;
}

export const DEFAULT_HAZARD_CONFIG: HazardConfigurationInput = {
  config_version: "v3.1-default",
  mode: "terrain_inclusive",
  cell_size_m: 1.0,
  window_width_m: 10.0,
  window_height_m: 10.0,
  min_valid_coverage_fraction: 0.8,
  diameter_metric: "feret_max_m",
  diameter_low_upper_m: 2.0,
  diameter_high_above_m: 4.0,
  density_low_upper_per_100m2: 2.0,
  density_high_above_per_100m2: 5.0,
  slope_low_upper_deg: 5.0,
  slope_high_above_deg: 10.0,
  obstacle_buffer_m: 0.0,
  min_confidence: null,
  require_g1_validated_detector: true,
  async_if_rebuild_required: true,
};

export const DEFAULT_MISSION_REQUIREMENTS: MissionRequirementsInput = {
  mission_id: "apollo17_general_screening",
  display_name: "General Lunar Screening (Illustrative)",
  min_hazardous_diameter_m: 2.0,
  max_acceptable_slope_deg: 10.0,
  min_observation_coverage_fraction: 0.8,
  require_clear_visibility: true,
  min_required_recall: 0.85,
  require_terrain_products: true,
  require_obstacle_height: false,
  require_g1_validated_detector: true,
  is_illustrative_profile: true,
};

export interface BoulderDisplayFilters {
  minConfidence: number | null;
  minDiameterM: number | null;
  geometryMode: "simplified" | "full" | "centroid";
  showPolygons: boolean;
  showCentroids: boolean;
}

export interface WorkspaceState {
  // Active resource selections (authoritative payloads live in TanStack Query!)
  activeDatasetId: string;
  activeAnalysisId: string | null;
  activeJobId: string | null;
  selectedModelId: string;
  selectedInferenceProfile: "quick_scan" | "regional_scan" | "precision_scan";
  selectedExecutionMode: "essential" | "scientific" | "research";

  // Viewer & camera state
  globeMode: GlobeMode;
  renderView: ViewportRenderMode;
  verticalExaggeration: number;
  activeTerrainOverlayId: string;
  cameraCommand: { kind: CameraCommandKind; seq: number } | null;
  cameraReadout: CameraReadoutState;

  // Selections
  selectedBoulderId: string | null;
  hoveredBoulderId: string | null;
  selectedCell: SelectedCellTarget | null;

  // Layer display controls
  enabledLayers: Record<string, boolean>;
  layerOpacities: Record<string, number>;
  activeInspectLayerId: string;

  // Filters & drafts
  boulderFilters: BoulderDisplayFilters;
  hazardDraft: HazardConfigurationInput;
  missionDraft: MissionRequirementsInput;
  polygonDraft: PolygonDraftState;

  // Stage 06 Navigator State (LANDING / FOOTPRINT / ROVER)
  navigatorMode: NavigatorMissionMode;
  selectedLanderProfileId: string;
  landingScreeningMode: "strict_scientific" | "exploratory_mapped_only";
  selectedCandidateId: string | null;
  activeBaselineOverlay: "lunaris_exact_footprint" | "fixed_threshold" | "centre_point";
  selectedRoverProfileId: string;
  roverStartPx: [number, number] | null;
  roverDestPx: [number, number] | null;
  roverPickTarget: "start" | "destination" | null;
  selectedSimCandidateId: string | null;
  selectedSampleIndex: number | null;

  // Panel layout, theme & immersion
  theme: AppTheme;
  reducedMotionPref: ReducedMotionPref;
  presentationMode: boolean;
  experienceLevel: ExperienceLevel;
  sidebarCompact: boolean;
  inspectorOpen: boolean;
  commandPaletteOpen: boolean;
  shortcutsModalOpen: boolean;
  guidedDemo: GuidedDemoState;
  leftPanelCollapsed: boolean;
  rightPanelCollapsed: boolean;
  bottomPanelCollapsed: boolean;
  leftPanelWidth: number;
  rightPanelWidth: number;
  activeRightTab: RightPanelTab;

  // Actions
  setActiveDatasetId: (datasetId: string) => void;
  setActiveAnalysisId: (analysisId: string | null) => void;
  setActiveJobId: (jobId: string | null) => void;
  setModelAndProfile: (
    modelId: string,
    profile: "quick_scan" | "regional_scan" | "precision_scan",
    mode?: "essential" | "scientific" | "research"
  ) => void;
  setGlobeMode: (mode: GlobeMode) => void;
  setRenderView: (view: ViewportRenderMode) => void;
  setVerticalExaggeration: (exag: number) => void;
  setActiveTerrainOverlayId: (layerId: string) => void;
  dispatchCameraCommand: (kind: CameraCommandKind) => void;
  setCameraReadout: (readout: CameraReadoutState) => void;
  selectBoulder: (boulderId: string | null) => void;
  setHoveredBoulder: (boulderId: string | null) => void;
  selectCell: (cell: SelectedCellTarget | null) => void;
  toggleLayer: (layerId: string, enabled?: boolean) => void;
  setLayerOpacity: (layerId: string, opacity: number) => void;
  setActiveInspectLayerId: (layerId: string) => void;
  updateBoulderFilters: (patch: Partial<BoulderDisplayFilters>) => void;
  updateHazardDraft: (patch: Partial<HazardConfigurationInput>) => void;
  resetHazardDraft: () => void;
  updateMissionDraft: (patch: Partial<MissionRequirementsInput>) => void;
  startPolygonDraft: (params: {
    mode: "draw_new" | "edit_selected";
    actionKind: "add_missed_boulder" | "edit_polygon" | "mark_unusable_area";
    targetBoulderId?: string | null;
    initialPoints?: Array<[number, number]>;
  }) => void;
  setPolygonPoints: (points: Array<[number, number]>, recordHistory?: boolean) => void;
  undoPolygonEdit: () => void;
  redoPolygonEdit: () => void;
  setSelectedVertexIndex: (idx: number | null) => void;
  cancelPolygonDraft: () => void;
  setTheme: (theme: AppTheme) => void;
  toggleTheme: () => void;
  setReducedMotionPref: (pref: ReducedMotionPref) => void;
  setPresentationMode: (enabled: boolean) => void;
  togglePresentationMode: () => void;
  setCommandPaletteOpen: (open: boolean) => void;
  setShortcutsModalOpen: (open: boolean) => void;
  startGuidedDemo: () => void;
  setGuidedDemoStep: (stepIndex: number) => void;
  toggleGuidedDemoPause: () => void;
  exitGuidedDemo: () => void;
  togglePanel: (panel: "left" | "right" | "bottom") => void;
  setPanelWidth: (panel: "left" | "right", width: number) => void;
  setActiveRightTab: (tab: RightPanelTab) => void;
  setNavigatorMode: (mode: NavigatorMissionMode) => void;
  setSelectedLanderProfileId: (id: string) => void;
  setLandingScreeningMode: (mode: "strict_scientific" | "exploratory_mapped_only") => void;
  setSelectedCandidateId: (id: string | null) => void;
  setActiveBaselineOverlay: (method: "lunaris_exact_footprint" | "fixed_threshold" | "centre_point") => void;
  setSelectedRoverProfileId: (id: string) => void;
  setRoverStartPx: (pt: [number, number] | null) => void;
  setRoverDestPx: (pt: [number, number] | null) => void;
  setRoverPickTarget: (target: "start" | "destination" | null) => void;
  setSelectedSimCandidateId: (id: string | null) => void;
  setSelectedSampleIndex: (idx: number | null) => void;
  setExperienceLevel: (level: ExperienceLevel) => void;
  toggleSidebarCompact: () => void;
  setInspectorOpen: (open: boolean) => void;
  resetWorkspacePreferences: () => void;
}

const INITIAL_POLYGON_DRAFT: PolygonDraftState = {
  mode: "idle",
  actionKind: "add_missed_boulder",
  targetBoulderId: null,
  pointsPx: [],
  undoStack: [],
  redoStack: [],
  selectedVertexIndex: null,
};

export const useWorkspaceStore = create<WorkspaceState>()(
  persist(
    (set) => ({
      activeDatasetId: "apollo17",
      activeAnalysisId: null,
      activeJobId: null,
      selectedModelId: "lunaris-v3-exp-c-yolo26s-seg",
      selectedInferenceProfile: "regional_scan",
      selectedExecutionMode: "scientific",

      globeMode: "discovery",
      renderView: "globe",
      verticalExaggeration: 2.0,
      activeTerrainOverlayId: "orthomosaic",
      cameraCommand: null,
      cameraReadout: { lonDeg: 30.77, latDeg: 20.19, altitudeM: 4500 },

      selectedBoulderId: null,
      hoveredBoulderId: null,
      selectedCell: null,

      enabledLayers: {
        orthomosaic: true,
        hazard_classification: true,
        boulder_polygons: true,
        boulder_centroids: false,
        terrain_slope: false,
        visibility_proxy: false,
      },
      layerOpacities: {
        orthomosaic: 1.0,
        hazard_classification: 0.62,
        boulder_density: 0.72,
        rock_abundance: 0.72,
        obstacle_clearance: 0.72,
        terrain_slope: 0.65,
        dem_elevation: 0.65,
        visibility_proxy: 0.65,
        observation_coverage: 0.55,
        detectability_status: 0.65,
        mission_compatibility: 0.65,
        unknown_reason_mask: 0.65,
      },
      activeInspectLayerId: "hazard_classification",

      boulderFilters: {
        minConfidence: null,
        minDiameterM: null,
        geometryMode: "simplified",
        showPolygons: true,
        showCentroids: false,
      },
      hazardDraft: { ...DEFAULT_HAZARD_CONFIG },
      missionDraft: { ...DEFAULT_MISSION_REQUIREMENTS },
      polygonDraft: { ...INITIAL_POLYGON_DRAFT },

      navigatorMode: "LANDING",
      selectedLanderProfileId: "heavy_lander_8m",
      landingScreeningMode: "strict_scientific",
      selectedCandidateId: null,
      activeBaselineOverlay: "lunaris_exact_footprint",
      selectedRoverProfileId: "standard_rover_illustrative",
      roverStartPx: [140, 420],
      roverDestPx: [680, 380],
      roverPickTarget: null,
      selectedSimCandidateId: null,
      selectedSampleIndex: null,
      experienceLevel: "professional",
      sidebarCompact: false,
      inspectorOpen: false,

      theme: "dark",
      reducedMotionPref: "system",
      presentationMode: false,
      commandPaletteOpen: false,
      shortcutsModalOpen: false,
      guidedDemo: { active: false, paused: false, stepIndex: 0 },
      leftPanelCollapsed: false,
      rightPanelCollapsed: false,
      bottomPanelCollapsed: false,
      leftPanelWidth: 316,
      rightPanelWidth: 392,
      activeRightTab: "intelligence",

      setActiveDatasetId: (datasetId) =>
        set({
          activeDatasetId: datasetId,
          selectedBoulderId: null,
          selectedCell: null,
          selectedCandidateId: null,
          roverDestPx: null,
          roverPickTarget: null,
          polygonDraft: { ...INITIAL_POLYGON_DRAFT },
        }),
      setActiveAnalysisId: (analysisId) =>
        set({
          activeAnalysisId: analysisId,
          selectedBoulderId: null,
          selectedCell: null,
          selectedCandidateId: null,
          roverDestPx: null,
          roverPickTarget: null,
          polygonDraft: { ...INITIAL_POLYGON_DRAFT },
        }),
      setActiveJobId: (activeJobId) => set({ activeJobId }),
      setModelAndProfile: (modelId, profile, mode) =>
        set((s) => ({
          selectedModelId: modelId,
          selectedInferenceProfile: profile,
          selectedExecutionMode: mode ?? s.selectedExecutionMode,
        })),
      setGlobeMode: (globeMode) => set({ globeMode }),
      setRenderView: (renderView) => set({ renderView }),
      setVerticalExaggeration: (verticalExaggeration) =>
        set({ verticalExaggeration: Math.max(0.5, Math.min(5.0, verticalExaggeration)) }),
      setActiveTerrainOverlayId: (activeTerrainOverlayId) => set({ activeTerrainOverlayId }),
      dispatchCameraCommand: (kind) =>
        set((s) => ({ cameraCommand: { kind, seq: (s.cameraCommand?.seq ?? 0) + 1 } })),
      setCameraReadout: (cameraReadout) => set({ cameraReadout }),
      selectBoulder: (selectedBoulderId) =>
        set((s) => ({
          selectedBoulderId,
          activeRightTab:
            selectedBoulderId && s.activeRightTab !== "review" ? "intelligence" : s.activeRightTab,
        })),
      setHoveredBoulder: (hoveredBoulderId) => set({ hoveredBoulderId }),
      selectCell: (selectedCell) =>
        set((s) => ({
          selectedCell,
          activeRightTab: selectedCell ? "intelligence" : s.activeRightTab,
        })),
      toggleLayer: (layerId, enabled) =>
        set((s) => ({
          enabledLayers: {
            ...s.enabledLayers,
            [layerId]: enabled !== undefined ? enabled : !s.enabledLayers[layerId],
          },
        })),
      setLayerOpacity: (layerId, opacity) =>
        set((s) => ({
          layerOpacities: {
            ...s.layerOpacities,
            [layerId]: Math.max(0, Math.min(1, opacity)),
          },
        })),
      setActiveInspectLayerId: (activeInspectLayerId) => set({ activeInspectLayerId }),
      updateBoulderFilters: (patch) =>
        set((s) => ({ boulderFilters: { ...s.boulderFilters, ...patch } })),
      updateHazardDraft: (patch) =>
        set((s) => ({ hazardDraft: { ...s.hazardDraft, ...patch } })),
      resetHazardDraft: () => set({ hazardDraft: { ...DEFAULT_HAZARD_CONFIG } }),
      updateMissionDraft: (patch) =>
        set((s) => ({ missionDraft: { ...s.missionDraft, ...patch } })),
      startPolygonDraft: ({ mode, actionKind, targetBoulderId = null, initialPoints = [] }) =>
        set({
          renderView: "regional2d",
          activeRightTab: "review",
          polygonDraft: {
            mode,
            actionKind,
            targetBoulderId,
            pointsPx: initialPoints.slice(0, 512).map((p) => [p[0], p[1]]),
            undoStack: [],
            redoStack: [],
            selectedVertexIndex: null,
          },
        }),
      setPolygonPoints: (points, recordHistory = true) =>
        set((s) => {
          const capped = points.slice(0, 512).map((p): [number, number] => [p[0], p[1]]);
          const undoStack = recordHistory
            ? [...s.polygonDraft.undoStack.slice(-24), s.polygonDraft.pointsPx]
            : s.polygonDraft.undoStack;
          return {
            polygonDraft: {
              ...s.polygonDraft,
              pointsPx: capped,
              undoStack,
              redoStack: recordHistory ? [] : s.polygonDraft.redoStack,
            },
          };
        }),
      undoPolygonEdit: () =>
        set((s) => {
          if (s.polygonDraft.undoStack.length === 0) return s;
          const prev = s.polygonDraft.undoStack[s.polygonDraft.undoStack.length - 1];
          return {
            polygonDraft: {
              ...s.polygonDraft,
              pointsPx: prev,
              undoStack: s.polygonDraft.undoStack.slice(0, -1),
              redoStack: [...s.polygonDraft.redoStack.slice(-24), s.polygonDraft.pointsPx],
            },
          };
        }),
      redoPolygonEdit: () =>
        set((s) => {
          if (s.polygonDraft.redoStack.length === 0) return s;
          const next = s.polygonDraft.redoStack[s.polygonDraft.redoStack.length - 1];
          return {
            polygonDraft: {
              ...s.polygonDraft,
              pointsPx: next,
              undoStack: [...s.polygonDraft.undoStack.slice(-24), s.polygonDraft.pointsPx],
              redoStack: s.polygonDraft.redoStack.slice(0, -1),
            },
          };
        }),
      setSelectedVertexIndex: (idx) =>
        set((s) => ({ polygonDraft: { ...s.polygonDraft, selectedVertexIndex: idx } })),
      cancelPolygonDraft: () => set({ polygonDraft: { ...INITIAL_POLYGON_DRAFT } }),
      setTheme: (theme) => set({ theme }),
      toggleTheme: () => set((s) => ({ theme: s.theme === "dark" ? "light" : "dark" })),
      setReducedMotionPref: (reducedMotionPref) => set({ reducedMotionPref }),
      setPresentationMode: (presentationMode) =>
        set((s) => ({
          presentationMode,
          leftPanelCollapsed: presentationMode ? true : s.leftPanelCollapsed,
          rightPanelCollapsed: presentationMode ? false : s.rightPanelCollapsed,
        })),
      togglePresentationMode: () =>
        set((s) => {
          const next = !s.presentationMode;
          return {
            presentationMode: next,
            leftPanelCollapsed: next,
            rightPanelCollapsed: false,
          };
        }),
      setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
      setShortcutsModalOpen: (shortcutsModalOpen) => set({ shortcutsModalOpen }),
      startGuidedDemo: () =>
        set({
          guidedDemo: { active: true, paused: false, stepIndex: 0 },
          activeDatasetId: "apollo17",
        }),
      setGuidedDemoStep: (stepIndex) =>
        set((s) => ({
          guidedDemo: {
            ...s.guidedDemo,
            stepIndex: Math.max(0, Math.min(15, stepIndex)),
          },
        })),
      toggleGuidedDemoPause: () =>
        set((s) => ({
          guidedDemo: { ...s.guidedDemo, paused: !s.guidedDemo.paused },
        })),
      exitGuidedDemo: () =>
        set({ guidedDemo: { active: false, paused: false, stepIndex: 0 } }),
      togglePanel: (panel) =>
        set((s) => {
          if (panel === "left") return { leftPanelCollapsed: !s.leftPanelCollapsed };
          if (panel === "right") return { rightPanelCollapsed: !s.rightPanelCollapsed };
          return { bottomPanelCollapsed: !s.bottomPanelCollapsed };
        }),
      setPanelWidth: (panel, width) =>
        set(() => {
          const clamped = Math.max(260, Math.min(540, Math.round(width)));
          return panel === "left" ? { leftPanelWidth: clamped } : { rightPanelWidth: clamped };
        }),
      setActiveRightTab: (activeRightTab) => set({ activeRightTab }),
      setNavigatorMode: (navigatorMode) => set({ navigatorMode, roverPickTarget: null }),
      setSelectedLanderProfileId: (selectedLanderProfileId) => set({ selectedLanderProfileId }),
      setLandingScreeningMode: (landingScreeningMode) => set({ landingScreeningMode }),
      setSelectedCandidateId: (selectedCandidateId) => set({ selectedCandidateId }),
      setActiveBaselineOverlay: (activeBaselineOverlay) => set({ activeBaselineOverlay }),
      setSelectedRoverProfileId: (selectedRoverProfileId) => set({ selectedRoverProfileId }),
      setRoverStartPx: (roverStartPx) => set({ roverStartPx }),
      setRoverDestPx: (roverDestPx) => set({ roverDestPx }),
      setRoverPickTarget: (roverPickTarget) => set({ roverPickTarget }),
      setSelectedSimCandidateId: (selectedSimCandidateId) => set({ selectedSimCandidateId, selectedSampleIndex: null }),
      setSelectedSampleIndex: (selectedSampleIndex) => set({ selectedSampleIndex }),
      setExperienceLevel: (experienceLevel) =>
        set({
          experienceLevel,
          presentationMode: experienceLevel === "presentation",
          sidebarCompact: experienceLevel === "presentation",
        }),
      toggleSidebarCompact: () => set((s) => ({ sidebarCompact: !s.sidebarCompact })),
      setInspectorOpen: (inspectorOpen) => set({ inspectorOpen }),
      resetWorkspacePreferences: () =>
        set({
          theme: "dark",
          reducedMotionPref: "system",
          presentationMode: false,
          globeMode: "discovery",
          renderView: "globe",
          verticalExaggeration: 2.0,
          activeTerrainOverlayId: "orthomosaic",
          leftPanelCollapsed: false,
          rightPanelCollapsed: false,
          bottomPanelCollapsed: false,
          leftPanelWidth: 316,
          rightPanelWidth: 392,
          activeRightTab: "intelligence",
          hazardDraft: { ...DEFAULT_HAZARD_CONFIG },
          missionDraft: { ...DEFAULT_MISSION_REQUIREMENTS },
          polygonDraft: { ...INITIAL_POLYGON_DRAFT },
          navigatorMode: "LANDING",
          roverPickTarget: null,
        }),
    }),
    {
      name: "lunaris-command-workspace-v1",
      partialize: (state) => ({
        theme: state.theme,
        reducedMotionPref: state.reducedMotionPref,
        experienceLevel: state.experienceLevel,
        sidebarCompact: state.sidebarCompact,
        globeMode: state.globeMode,
        renderView: state.renderView,
        verticalExaggeration: state.verticalExaggeration,
        activeTerrainOverlayId: state.activeTerrainOverlayId,
        activeDatasetId: state.activeDatasetId,
        activeAnalysisId: state.activeAnalysisId,
        selectedCandidateId: state.selectedCandidateId,
        selectedRoverProfileId: state.selectedRoverProfileId,
        roverStartPx: state.roverStartPx,
        roverDestPx: state.roverDestPx,
        enabledLayers: state.enabledLayers,
        layerOpacities: state.layerOpacities,
        leftPanelCollapsed: state.leftPanelCollapsed,
        rightPanelCollapsed: state.rightPanelCollapsed,
        bottomPanelCollapsed: state.bottomPanelCollapsed,
        leftPanelWidth: state.leftPanelWidth,
        rightPanelWidth: state.rightPanelWidth,
      }),
      merge: (persisted, current) => {
        if (!persisted || typeof persisted !== "object") return current;
        const p = persisted as Partial<WorkspaceState>;
        return {
          ...current,
          theme: p.theme === "light" || p.theme === "dark" ? p.theme : current.theme,
          reducedMotionPref:
            p.reducedMotionPref === "reduce" ||
            p.reducedMotionPref === "normal" ||
            p.reducedMotionPref === "system"
              ? p.reducedMotionPref
              : current.reducedMotionPref,
          experienceLevel:
            p.experienceLevel === "guided" ||
            p.experienceLevel === "professional" ||
            p.experienceLevel === "presentation"
              ? p.experienceLevel
              : current.experienceLevel,
          sidebarCompact:
            typeof p.sidebarCompact === "boolean" ? p.sidebarCompact : current.sidebarCompact,
          globeMode: p.globeMode === "exploration" ? "exploration" : "discovery",
          renderView:
            p.renderView === "regional2d" || p.renderView === "terrain3d" || p.renderView === "globe"
              ? p.renderView
              : current.renderView,
          verticalExaggeration:
            typeof p.verticalExaggeration === "number" && Number.isFinite(p.verticalExaggeration)
              ? Math.max(0.5, Math.min(5.0, p.verticalExaggeration))
              : current.verticalExaggeration,
          activeTerrainOverlayId:
            typeof p.activeTerrainOverlayId === "string" && p.activeTerrainOverlayId
              ? p.activeTerrainOverlayId
              : current.activeTerrainOverlayId,
          activeDatasetId:
            typeof p.activeDatasetId === "string" && p.activeDatasetId
              ? p.activeDatasetId
              : current.activeDatasetId,
          activeAnalysisId:
            typeof p.activeAnalysisId === "string" || p.activeAnalysisId === null
              ? p.activeAnalysisId
              : current.activeAnalysisId,
          selectedCandidateId:
            typeof p.selectedCandidateId === "string" || p.selectedCandidateId === null
              ? p.selectedCandidateId
              : current.selectedCandidateId,
          selectedRoverProfileId:
            typeof p.selectedRoverProfileId === "string" && p.selectedRoverProfileId
              ? p.selectedRoverProfileId
              : current.selectedRoverProfileId,
          roverStartPx:
            Array.isArray(p.roverStartPx) &&
            p.roverStartPx.length === 2 &&
            typeof p.roverStartPx[0] === "number" &&
            typeof p.roverStartPx[1] === "number" &&
            Number.isFinite(p.roverStartPx[0]) &&
            Number.isFinite(p.roverStartPx[1])
              ? [p.roverStartPx[0], p.roverStartPx[1]]
              : p.roverStartPx === null
              ? null
              : current.roverStartPx,
          roverDestPx:
            Array.isArray(p.roverDestPx) &&
            p.roverDestPx.length === 2 &&
            typeof p.roverDestPx[0] === "number" &&
            typeof p.roverDestPx[1] === "number" &&
            Number.isFinite(p.roverDestPx[0]) &&
            Number.isFinite(p.roverDestPx[1])
              ? [p.roverDestPx[0], p.roverDestPx[1]]
              : p.roverDestPx === null
              ? null
              : current.roverDestPx,
          enabledLayers:
            p.enabledLayers && typeof p.enabledLayers === "object"
              ? { ...current.enabledLayers, ...p.enabledLayers }
              : current.enabledLayers,
          layerOpacities:
            p.layerOpacities && typeof p.layerOpacities === "object"
              ? { ...current.layerOpacities, ...p.layerOpacities }
              : current.layerOpacities,
          leftPanelCollapsed:
            typeof p.leftPanelCollapsed === "boolean" ? p.leftPanelCollapsed : current.leftPanelCollapsed,
          rightPanelCollapsed:
            typeof p.rightPanelCollapsed === "boolean" ? p.rightPanelCollapsed : current.rightPanelCollapsed,
          bottomPanelCollapsed:
            typeof p.bottomPanelCollapsed === "boolean"
              ? p.bottomPanelCollapsed
              : current.bottomPanelCollapsed,
          leftPanelWidth:
            typeof p.leftPanelWidth === "number" && Number.isFinite(p.leftPanelWidth)
              ? Math.max(260, Math.min(540, p.leftPanelWidth))
              : current.leftPanelWidth,
          rightPanelWidth:
            typeof p.rightPanelWidth === "number" && Number.isFinite(p.rightPanelWidth)
              ? Math.max(260, Math.min(540, p.rightPanelWidth))
              : current.rightPanelWidth,
        };
      },
    }
  )
);
