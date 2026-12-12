"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Compass,
  Cpu,
  FileText,
  Layers,
  LayoutDashboard,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { AssessmentOverviewView } from "@/components/hazards/AssessmentOverviewView";
import { HazardMapExplorerView } from "@/components/hazards/HazardMapExplorerView";
import { HazardPresentView } from "@/components/hazards/HazardPresentView";
import { HazardReportsView } from "@/components/hazards/HazardReportsView";
import { MissionImplicationsView } from "@/components/hazards/MissionImplicationsView";
import { ScenarioIntelligenceView } from "@/components/hazards/ScenarioIntelligenceView";
import { ScientificEvidenceView } from "@/components/hazards/ScientificEvidenceView";
import { CellInspectorPanel } from "@/components/scientific/CellInspectorPanel";
import { AppShell } from "@/components/shell/AppShell";
import { EmptyState, ErrorBanner } from "@/components/ui/Primitives";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useAnalysisDetailQuery,
  useAnalysisStatusQuery,
  useBoulderDetailQuery,
  useBoulderSpatialQuery,
  useComparisonResultsQuery,
  useDatasetMetadataQuery,
  useEvidenceSummaryQuery,
  useHazardRecalculateMutation,
  useHazardReportQuery,
  useHazardSummaryQuery,
  useHeightClearanceMutation,
  useLandingResultsQuery,
  useLayersQuery,
  useMissionCapabilitiesQuery,
  useMissionReportMutation,
  useModelDetailQuery,
  useModelsQuery,
  usePointInspectMutation,
  useRoverResultsQuery,
  useSimulationResultsQuery,
  useTerrainMetadataQuery,
} from "@/hooks/useLunarisQueries";
import {
  buildBoulderInspectionBrief,
  buildCellInspectionBrief,
  type FeatureInspectionBrief,
} from "@/lib/hazards/featureInspection";
import { synthesizeHazardIntelligence } from "@/lib/hazards/hazardIntelligenceModel";
import { buildClientScientificHazardReport } from "@/lib/hazards/scientificReportBuilder";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export type HazardViewId =
  | "overview"
  | "map"
  | "scenarios"
  | "evidence"
  | "implications"
  | "reports";

const VIEW_TABS: Array<{
  id: HazardViewId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: "overview", label: "Assessment Overview", icon: LayoutDashboard },
  { id: "map", label: "Interactive Map Explorer", icon: Layers },
  { id: "scenarios", label: "Scenario Intelligence", icon: Sparkles },
  { id: "evidence", label: "Scientific Evidence", icon: Cpu },
  { id: "implications", label: "Mission Implications", icon: Compass },
  { id: "reports", label: "Reports & Recommendations", icon: FileText },
];

function HazardIntelligenceInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { effectiveAnalysisId, effectiveDatasetId } = useActiveSession();

  const {
    boulderFilters,
    updateBoulderFilters,
    hazardDraft,
    updateHazardDraft,
    resetHazardDraft,
    missionDraft,
    selectedModelId,
    selectedBoulderId,
    hoveredBoulderId,
    selectBoulder,
    selectCell,
    enabledLayers,
    toggleLayer,
    layerOpacities,
    setLayerOpacity,
    activeInspectLayerId,
    setActiveInspectLayerId,
    setInspectorOpen,
    experienceLevel,
    presentationMode,
    setExperienceLevel,
    setPresentationMode,
    theme,
  } = useWorkspaceStore();

  const [activeView, setActiveView] = useState<HazardViewId>("overview");
  const [settingsOpen, setSettingsOpen] = useState<boolean>(false);
  const [inspectionFocus, setInspectionFocus] = useState<"boulder" | "cell" | null>(null);

  useEffect(() => {
    const viewParam = searchParams.get("view");
    const tabParam = searchParams.get("tab");
    if (
      viewParam === "overview" ||
      viewParam === "map" ||
      viewParam === "scenarios" ||
      viewParam === "evidence" ||
      viewParam === "implications" ||
      viewParam === "reports"
    ) {
      setActiveView(viewParam);
    } else if (tabParam === "mapping") {
      setActiveView("map");
    } else if (tabParam === "evidence") {
      setActiveView("evidence");
    }
  }, [searchParams]);

  const setViewAndUrl = (next: HazardViewId) => {
    setActiveView(next);
    router.replace(`/hazards?view=${next}`, { scroll: false });
  };

  const detail = useAnalysisDetailQuery(effectiveAnalysisId);
  const statusQuery = useAnalysisStatusQuery(effectiveAnalysisId);
  const isCompleted =
    statusQuery.data?.execution_state === "COMPLETED" ||
    statusQuery.data?.execution_state === "COMPLETED_WITH_LIMITATIONS";
  const dataset = useDatasetMetadataQuery(effectiveDatasetId);
  const layers = useLayersQuery(effectiveAnalysisId, isCompleted);
  const terrainMeta = useTerrainMetadataQuery(effectiveAnalysisId, isCompleted);
  const models = useModelsQuery();
  const modelDetail = useModelDetailQuery(detail.data?.model_id ?? selectedModelId);
  const spatial = useBoulderSpatialQuery(effectiveAnalysisId, boulderFilters, isCompleted);
  const boulderDetail = useBoulderDetailQuery(
    effectiveAnalysisId,
    isCompleted ? selectedBoulderId : null
  );
  const hazardSummary = useHazardSummaryQuery(effectiveAnalysisId, isCompleted);
  const evidenceSummary = useEvidenceSummaryQuery(effectiveAnalysisId, isCompleted);
  const capabilities = useMissionCapabilitiesQuery(effectiveAnalysisId, isCompleted);
  const landingResults = useLandingResultsQuery(effectiveAnalysisId, isCompleted);
  const roverResults = useRoverResultsQuery(effectiveAnalysisId, isCompleted);
  const simResults = useSimulationResultsQuery(effectiveAnalysisId, isCompleted);
  const compResults = useComparisonResultsQuery(effectiveAnalysisId, isCompleted);
  const hazardReportQuery = useHazardReportQuery(effectiveAnalysisId, isCompleted);

  const recalc = useHazardRecalculateMutation(effectiveAnalysisId);
  const pointInspect = usePointInspectMutation(effectiveAnalysisId);
  const heightCheck = useHeightClearanceMutation(effectiveAnalysisId);
  const missionReport = useMissionReportMutation(effectiveAnalysisId);

  const synthesisInput = useMemo(
    () => ({
      analysis: detail.data,
      dataset: dataset.data,
      hazardSummary: hazardSummary.data,
      evidenceSummary: evidenceSummary.data,
      terrainMeta: terrainMeta.data,
      layers: layers.data?.layers ?? [],
      boulders: spatial.data?.features ?? [],
      modelDetail: modelDetail.data,
      modelsList: models.data ?? [],
      capabilities: capabilities.data,
      landingLatest: landingResults.data?.latest ?? null,
      roverLatest: roverResults.data?.latest ?? null,
      missionCriticalDiameterM: missionDraft.min_hazardous_diameter_m ?? 2.0,
    }),
    [
      detail.data,
      dataset.data,
      hazardSummary.data,
      evidenceSummary.data,
      terrainMeta.data,
      layers.data,
      spatial.data,
      modelDetail.data,
      models.data,
      capabilities.data,
      landingResults.data,
      roverResults.data,
      missionDraft.min_hazardous_diameter_m,
    ]
  );

  const synthesis = useMemo(
    () => synthesizeHazardIntelligence(synthesisInput),
    [synthesisInput]
  );

  const fallbackReport = useMemo(
    () => buildClientScientificHazardReport(synthesisInput, synthesis),
    [synthesisInput, synthesis]
  );

  const activeReport = hazardReportQuery.data ?? fallbackReport;
  const isReportBackendBacked = Boolean(hazardReportQuery.data);

  const activeInspectionBrief: FeatureInspectionBrief | null = useMemo(() => {
    const g1Passed = synthesis.stats.g1Passed;
    if (inspectionFocus === "cell" && pointInspect.data) {
      return buildCellInspectionBrief(pointInspect.data, dataset.data, g1Passed);
    }
    if (boulderDetail.data && selectedBoulderId) {
      return buildBoulderInspectionBrief(boulderDetail.data, dataset.data, g1Passed);
    }
    if (pointInspect.data) {
      return buildCellInspectionBrief(pointInspect.data, dataset.data, g1Passed);
    }
    return null;
  }, [inspectionFocus, pointInspect.data, boulderDetail.data, selectedBoulderId, dataset.data, synthesis.stats.g1Passed]);

  const handleSelectBoulder = (boulderId: string | null) => {
    selectBoulder(boulderId);
    if (boulderId) {
      setInspectionFocus("boulder");
    }
  };

  const handleInspectCell = (
    layerId: string,
    cell: { row: number; col: number; lonDeg: number | null; latDeg: number | null; pxX: number; pxY: number }
  ) => {
    selectCell({ ...cell, layerId });
    setInspectionFocus("cell");
    if (experienceLevel === "professional") {
      setInspectorOpen(true);
    }
    pointInspect.mutate({
      layerId,
      row: cell.row,
      col: cell.col,
      lon_deg: cell.lonDeg ?? undefined,
      lat_deg: cell.latDeg ?? undefined,
      px_x: cell.pxX,
      px_y: cell.pxY,
    });
  };

  const handleInspectScenarioOnMap = (layerIds: string[], featureId?: string) => {
    for (const lid of layerIds) {
      if (lid === "boulder_polygons") {
        updateBoulderFilters({ showPolygons: true });
      } else if (lid !== "boulder_centroids") {
        toggleLayer(lid, true);
      }
    }
    const primaryRaster = layerIds.find(
      (id) =>
        id !== "boulder_polygons" &&
        id !== "boulder_centroids" &&
        (layers.data?.layers ?? []).some((l) => l.layer_id === id && l.layer_type !== "vector")
    );
    if (primaryRaster) {
      setActiveInspectLayerId(primaryRaster);
    }
    if (featureId) {
      selectBoulder(featureId);
      setInspectionFocus("boulder");
    }
    setViewAndUrl("map");
  };

  const isPresentation = presentationMode || experienceLevel === "presentation";
  useEffect(() => {
    if (isPresentation) {
      setInspectorOpen(false);
    }
  }, [isPresentation, setInspectorOpen]);

  const revId = hazardSummary.data?.revision_id ?? detail.data?.active_revision_id ?? "rev_0000";
  const hver = hazardSummary.data?.hazard_version ?? detail.data?.hazard_version ?? 1;

  const isLoadingCore =
    Boolean(effectiveAnalysisId) &&
    (detail.isLoading || (isCompleted && (hazardSummary.isLoading || evidenceSummary.isLoading)));

  return (
    <AppShell
      title="Hazard Intelligence"
      subtitle="Scientific Hazard Assessment, Map Explorer & Evidence"
      inspectorTitle="Technical Cell Inspector"
      inspectorSubtitle={effectiveDatasetId}
      inspectorContent={
        <CellInspectorPanel inspection={pointInspect.data} isPending={pointInspect.isPending} />
      }
    >
      <div className="mx-auto max-w-[1480px] space-y-4">
        {!effectiveAnalysisId && (
          <EmptyState
            title="No Active Analysis Selected"
            description="Run or select an analysis in Analysis Studio to review hazard findings, interactive maps, and scientific reports."
          />
        )}

        {effectiveAnalysisId && statusQuery.data && !isCompleted && (
          <ErrorBanner
            title={`Analysis State: ${statusQuery.data.execution_state}`}
            detail="Hazard Intelligence displays results once the active analysis finishes executing."
          />
        )}

        {effectiveAnalysisId && isCompleted && isLoadingCore && (
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 text-xs text-[var(--text-secondary)]">
            Loading scientific hazard assessment, spatial layers, and validation evidence…
          </div>
        )}

        {effectiveAnalysisId && isCompleted && !isLoadingCore && isPresentation && (
          <HazardPresentView
            analysisId={effectiveAnalysisId}
            revisionId={revId}
            hazardVersion={hver}
            synthesis={synthesis}
            layers={layers.data?.layers ?? []}
            boulders={spatial.data?.features ?? []}
            layerOpacities={layerOpacities}
            onOpenReport={() => {
              setPresentationMode(false);
              setExperienceLevel("professional");
              setViewAndUrl("reports");
            }}
            onExitPresent={() => {
              setPresentationMode(false);
              setExperienceLevel("professional");
            }}
          />
        )}

        {effectiveAnalysisId && isCompleted && !isLoadingCore && !isPresentation && (
          <>
            {/* Primary 6-Experience Instrumentation Tab Strip */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div
                role="tablist"
                aria-label="Hazard Intelligence views"
                className="inline-flex min-h-[38px] flex-wrap items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1"
              >
                {VIEW_TABS.map((item) => {
                  const Icon = item.icon;
                  const active = activeView === item.id;
                  return (
                    <button
                      key={item.id}
                      role="tab"
                      aria-selected={active}
                      type="button"
                      onClick={() => setViewAndUrl(item.id)}
                      className={`inline-flex items-center gap-1.5 rounded-[4px] border px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
                        active
                          ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/12 font-semibold text-[var(--text-primary)]"
                          : "border-transparent bg-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {active && <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-primary)]" />}
                      <Icon className="h-3.5 w-3.5" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </div>

              <div className="hidden items-center gap-2 font-mono-tech text-[11px] text-[var(--text-muted)] xl:flex">
                <ShieldAlert className="h-3.5 w-3.5 text-[var(--status-amber-text)]" />
                <span>
                  Mode: <strong className="text-[var(--text-primary)]">{experienceLevel}</strong> · G1{" "}
                  <strong className="text-[var(--status-amber-text)]">
                    {synthesis.stats.g1Passed ? "PASSED" : "NOT_PASSED"}
                  </strong>
                </span>
              </div>
            </div>

            {activeView === "overview" && (
              <AssessmentOverviewView
                synthesis={synthesis}
                experienceLevel={experienceLevel}
                analysisId={effectiveAnalysisId}
                revisionId={revId}
                hazardVersion={hver}
                onNavigateView={setViewAndUrl}
              />
            )}

            {activeView === "map" && (
              <HazardMapExplorerView
                analysisId={effectiveAnalysisId}
                synthesis={synthesis}
                experienceLevel={experienceLevel}
                rawLayers={layers.data?.layers ?? []}
                boulders={spatial.data?.features ?? []}
                enabledLayers={enabledLayers}
                layerOpacities={layerOpacities}
                activeInspectLayerId={activeInspectLayerId}
                selectedBoulderId={selectedBoulderId}
                hoveredBoulderId={hoveredBoulderId}
                showPolygons={boulderFilters.showPolygons}
                showCentroids={boulderFilters.showCentroids}
                landingResult={landingResults.data?.latest ?? null}
                roverResult={roverResults.data?.latest ?? null}
                inspectionBrief={activeInspectionBrief}
                inspectionLoading={boulderDetail.isLoading || pointInspect.isPending}
                hazardDraft={hazardDraft}
                hazardSummary={hazardSummary.data}
                recalcPending={recalc.isPending}
                recalcError={recalc.error instanceof Error ? recalc.error.message : null}
                settingsOpen={settingsOpen}
                onToggleSettingsOpen={() => setSettingsOpen((v) => !v)}
                onToggleLayer={(id) => toggleLayer(id)}
                onSetOpacity={setLayerOpacity}
                onSetInspectLayer={setActiveInspectLayerId}
                onTogglePolygons={() => updateBoulderFilters({ showPolygons: !boulderFilters.showPolygons })}
                onToggleCentroids={() => updateBoulderFilters({ showCentroids: !boulderFilters.showCentroids })}
                onSelectBoulder={handleSelectBoulder}
                onSelectCell={handleInspectCell}
                onUpdateDraft={updateHazardDraft}
                onResetDraft={resetHazardDraft}
                onApplyDraft={(overrideCfg) => recalc.mutate(overrideCfg ?? hazardDraft)}
              />
            )}

            {activeView === "scenarios" && (
              <ScenarioIntelligenceView
                synthesis={synthesis}
                onInspectScenarioOnMap={handleInspectScenarioOnMap}
              />
            )}

            {activeView === "evidence" && (
              <ScientificEvidenceView
                analysisId={effectiveAnalysisId}
                synthesis={synthesis}
                experienceLevel={experienceLevel}
                analysis={detail.data}
                dataset={dataset.data}
                modelDetail={modelDetail.data}
                modelsList={models.data ?? []}
                boulders={spatial.data?.features ?? []}
                evidenceSummary={evidenceSummary.data}
                capabilitiesData={capabilities.data}
                heightCheckResult={heightCheck.data}
                isCheckingHeight={heightCheck.isPending}
                heightError={heightCheck.error instanceof Error ? heightCheck.error.message : null}
                onCheckHeightClearance={(underbodyM, useSyntheticFixture) =>
                  heightCheck.mutate({ underbody_clearance_m: underbodyM, use_synthetic_fixture: useSyntheticFixture })
                }
                missionReport={missionReport.data}
                isFetchingReport={missionReport.isPending}
                onFetchMissionReport={() => missionReport.mutate()}
                comparisonResult={compResults.data?.latest ?? null}
                simulationResult={simResults.data?.latest ?? null}
                theme={theme}
              />
            )}

            {activeView === "implications" && (
              <MissionImplicationsView synthesis={synthesis} />
            )}

            {activeView === "reports" && (
              <HazardReportsView
                report={activeReport}
                isBackendBacked={isReportBackendBacked}
                isLoading={hazardReportQuery.isLoading}
              />
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

export default function HazardIntelligencePage() {
  return (
    <Suspense fallback={<div className="p-8 text-xs text-[var(--text-secondary)]">Loading Hazard Intelligence...</div>}>
      <HazardIntelligenceInner />
    </Suspense>
  );
}
