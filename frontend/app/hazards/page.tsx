"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Box,
  ChevronDown,
  Flame,
  Layers,
  Maximize2,
  Minimize2,
  RotateCcw,
  ShieldCheck,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { BoulderCataloguePanel } from "@/components/hazards/BoulderCataloguePanel";
import { BoulderInspectorCard } from "@/components/hazards/BoulderInspectorCard";
import { BoulderIntelligenceCharts } from "@/components/hazards/BoulderIntelligenceCharts";
import { AppShell } from "@/components/shell/AppShell";
import { EmptyState, ErrorBanner } from "@/components/ui/Primitives";
import { resolveFeaturePixelGeometry } from "@/components/viewer/Regional2DCanvas";
import Regional2DCanvas from "@/components/viewer/Regional2DCanvas";
import LunarTerrain3DViewer from "@/components/viewer/LunarTerrain3DViewer";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useAnalysisDetailQuery,
  useAnalysisStatusQuery,
  useBoulderDetailQuery,
  useBoulderSpatialQuery,
  useDatasetMetadataQuery,
  useEvidenceSummaryQuery,
  useHazardSummaryQuery,
  useLayersQuery,
  useTerrainGridQuery,
  useTerrainMetadataQuery,
} from "@/hooks/useLunarisQueries";
import {
  buildAreaHistogram,
  buildConfidenceHistogram,
  buildSizeHistogram,
  computeBoulderSummaryMetrics,
  type HistogramBin,
} from "@/lib/hazards/boulderAnalytics";
import { useWorkspaceStore } from "@/stores/workspaceStore";
import type { SpatialBoulderFeature } from "@/types/lunaris";

function MetricPill({
  label,
  value,
  sub,
  accentClass = "text-[var(--text-primary)]",
}: {
  label: string;
  value: string;
  sub?: string;
  accentClass?: string;
}) {
  return (
    <div className="flex flex-col justify-between rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/80 px-3 py-2">
      <span className="truncate font-mono-tech text-[9px] tracking-[0.12em] text-[var(--text-muted)] uppercase">
        {label}
      </span>
      <div className="mt-0.5 flex items-baseline gap-1.5">
        <span className={`font-mono-tech text-[15px] font-semibold tabular-nums ${accentClass}`}>
          {value}
        </span>
        {sub && (
          <span className="truncate font-mono-tech text-[10px] text-[var(--text-muted)]">
            {sub}
          </span>
        )}
      </div>
    </div>
  );
}

function BoulderIntelligenceInner() {
  const searchParams = useSearchParams();
  const { effectiveAnalysisId, effectiveDatasetId } = useActiveSession();
  const {
    selectedBoulderId,
    selectBoulder,
    selectCell,
    setActiveAnalysisId,
    setActiveDatasetId,
    experienceLevel,
  } = useWorkspaceStore();

  const urlAnalysisId = searchParams.get("analysis_id");
  const effectiveId = urlAnalysisId ?? effectiveAnalysisId;
  const detail = useAnalysisDetailQuery(effectiveId);

  useEffect(() => {
    if (urlAnalysisId && urlAnalysisId !== effectiveAnalysisId) {
      setActiveAnalysisId(urlAnalysisId);
    }
  }, [urlAnalysisId, effectiveAnalysisId, setActiveAnalysisId]);

  useEffect(() => {
    if (urlAnalysisId && detail.data?.dataset_id) {
      setActiveDatasetId(detail.data.dataset_id);
    }
  }, [urlAnalysisId, detail.data?.dataset_id, setActiveDatasetId]);

  const [hoveredBoulderId, setHoveredBoulderId] = useState<string | null>(null);
  const [verticalExaggeration, setVerticalExaggeration] = useState(2.2);

  const [viewportMode, setViewportMode] = useState<"2d" | "3d">("2d");
  const [showSegmentation, setShowSegmentation] = useState(true);
  const [showDensityHeatmap, setShowDensityHeatmap] = useState(false);
  const [heatmapOpacity, setHeatmapOpacity] = useState(0.58);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [inspectorCollapsed, setInspectorCollapsed] = useState(false);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [activeBin, setActiveBin] = useState<HistogramBin | null>(null);
  const [cameraCommand, setCameraCommand] = useState<{ kind: string; seq: number } | null>(null);
  const [focusCommand, setFocusCommand] = useState<{
    centerPx: [number, number];
    seq: number;
  } | null>(null);

  const statusQuery = useAnalysisStatusQuery(effectiveId);
  const isCompleted =
    statusQuery.data?.execution_state === "COMPLETED" ||
    statusQuery.data?.execution_state === "COMPLETED_WITH_LIMITATIONS";

  const dataset = useDatasetMetadataQuery(effectiveDatasetId);
  const layersQuery = useLayersQuery(effectiveAnalysisId, isCompleted);
  const terrainMeta = useTerrainMetadataQuery(effectiveAnalysisId, isCompleted);
  const terrainGrid = useTerrainGridQuery(
    isCompleted && Boolean(dataset.data?.has_dem) ? effectiveId : null
  );
  const hazardSummary = useHazardSummaryQuery(effectiveAnalysisId, isCompleted);
  const evidenceSummary = useEvidenceSummaryQuery(effectiveAnalysisId, isCompleted);

  const spatialQuery = useBoulderSpatialQuery(
    effectiveAnalysisId,
    { minConfidence: null, minDiameterM: null, geometryMode: "simplified" },
    isCompleted
  );

  const boulderDetail = useBoulderDetailQuery(
    effectiveAnalysisId,
    isCompleted ? selectedBoulderId : null
  );

  const boulders: SpatialBoulderFeature[] = useMemo(() => {
    return (
      spatialQuery.data?.features ??
      spatialQuery.data?.feature_collection?.features ??
      []
    );
  }, [spatialQuery.data]);

  const layers = useMemo(() => layersQuery.data?.layers ?? [], [layersQuery.data]);
  const orthoLayer = useMemo(
    () => layers.find((l) => l.layer_id === "orthomosaic"),
    [layers]
  );

  // Reset transient selection/bin filter when switching analysis
  useEffect(() => {
    setActiveBin(null);
    setFocusCommand(null);
  }, [effectiveAnalysisId]);

  const summary = useMemo(
    () =>
      computeBoulderSummaryMetrics(
        boulders,
        spatialQuery.data?.total_matched,
        hazardSummary.data,
        evidenceSummary.data,
        dataset.data
      ),
    [boulders, spatialQuery.data?.total_matched, hazardSummary.data, evidenceSummary.data, dataset.data]
  );

  const sizeBins = useMemo(() => buildSizeHistogram(boulders), [boulders]);
  const confidenceBins = useMemo(() => buildConfidenceHistogram(boulders), [boulders]);
  const areaBins = useMemo(() => buildAreaHistogram(boulders), [boulders]);

  const highlightedBoulderIds = useMemo(() => {
    if (!activeBin || activeBin.boulderIds.length === 0) return null;
    return new Set(activeBin.boulderIds);
  }, [activeBin]);

  const selectedFeature = useMemo(
    () => boulders.find((b) => b.properties.boulder_id === selectedBoulderId) ?? null,
    [boulders, selectedBoulderId]
  );

  const focusOnFeature = useCallback(
    (feat: SpatialBoulderFeature) => {
      const widthPx = dataset.data?.width_px ?? 1024;
      const heightPx = dataset.data?.height_px ?? 1024;
      const { centroidPx } = resolveFeaturePixelGeometry(
        feat,
        orthoLayer?.bounds_lonlat_deg,
        widthPx,
        heightPx
      );
      if (centroidPx) {
        setFocusCommand({ centerPx: centroidPx, seq: Date.now() });
      }
    },
    [dataset.data?.width_px, dataset.data?.height_px, orthoLayer?.bounds_lonlat_deg]
  );

  const handleSelectBoulderById = useCallback(
    (boulderId: string | null) => {
      selectBoulder(boulderId);
      if (!boulderId) return;
      setInspectorCollapsed(false);
      const feat = boulders.find((b) => b.properties.boulder_id === boulderId);
      if (feat) {
        focusOnFeature(feat);
      }
    },
    [selectBoulder, boulders, focusOnFeature]
  );

  const handleSelectBoulderFeature = useCallback(
    (feat: SpatialBoulderFeature) => {
      selectBoulder(feat.properties.boulder_id);
      setInspectorCollapsed(false);
      focusOnFeature(feat);
    },
    [selectBoulder, focusOnFeature]
  );

  const handleToggleBin = useCallback((bin: HistogramBin) => {
    setActiveBin((prev) => (prev?.id === bin.id ? null : bin));
  }, []);

  const enabledLayers = useMemo(
    () => ({
      orthomosaic: true,
      boulder_density: showDensityHeatmap,
    }),
    [showDensityHeatmap]
  );

  const layerOpacities = useMemo(
    () => ({
      orthomosaic: 1.0,
      boulder_density: heatmapOpacity,
    }),
    [heatmapOpacity]
  );

  const isLoading =
    detail.isLoading ||
    (isCompleted && (spatialQuery.isLoading || layersQuery.isLoading));

  const calibrationStatus = String(
    evidenceSummary.data?.ai_evidence?.calibration_status ?? "INSUFFICIENT_EVIDENCE"
  );
  const hasDem = Boolean(dataset.data?.has_dem && terrainMeta.data?.available);

  return (
    <AppShell
      title="Boulder Intelligence"
      subtitle="Boulder Size, Density & Surface Hazards"
    >
      <div className="space-y-3">
        {(detail.isError || spatialQuery.isError) && (
          <ErrorBanner
            title="Failed to Load Boulder Analysis"
            detail={
              (detail.error as Error)?.message ??
              (spatialQuery.error as Error)?.message ??
              "Could not retrieve boulder spatial records."
            }
          />
        )}

        {!effectiveAnalysisId ? (
          <EmptyState
            title="No Active Analysis Selected"
            description="Select or run an analysis in Analysis Studio to inspect detected boulders, distributions, and spatial density."
          />
        ) : !isCompleted && !detail.isLoading ? (
          <EmptyState
            title="Analysis In Progress"
            description={`Current state: ${statusQuery.data?.execution_state ?? "PENDING"}. Boulder intelligence populates once inference completes.`}
          />
        ) : (
          <>
            {/* Top Summary Metrics & Scientific Limitation Pill */}
            <div className="flex flex-col gap-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5 font-mono-tech text-[11px] text-[var(--text-secondary)]">
                  <span className="font-medium text-[var(--text-primary)]">
                    {dataset.data?.name ?? effectiveDatasetId ?? "Active Observation"}
                  </span>
                  <span className="text-[var(--text-muted)]">·</span>
                  <span>
                    {dataset.data?.gsd_m_per_px
                      ? `${dataset.data.gsd_m_per_px.toFixed(2)} m/px`
                      : "Unscaled px"}
                  </span>
                  <span className="text-[var(--text-muted)]">·</span>
                  <span className="text-[var(--text-muted)]">
                    {hasDem ? "Measured DEM" : "Approximate relief · No DEM"}
                  </span>
                </div>

                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setEvidenceOpen((v) => !v)}
                    aria-expanded={evidenceOpen}
                    className="inline-flex items-center gap-1.5 rounded-[5px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 font-mono-tech text-[10px] text-[var(--text-primary)] transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)]"
                  >
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
                    <span>
                      {experienceLevel === "professional" ? "G1 · Provisional" : "Provisional AI Screening"}
                    </span>
                    <ChevronDown
                      className={`h-3 w-3 text-[var(--text-muted)] transition-transform ${evidenceOpen ? "rotate-180" : ""}`}
                    />
                  </button>

                  {evidenceOpen && (
                    <div className="absolute top-full right-0 z-40 mt-1.5 w-[min(340px,calc(100vw-2rem))] rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-3 text-[11px] shadow-2xl">
                      <div className="mb-1.5 flex items-center gap-1.5 font-mono-tech text-[10px] font-semibold text-amber-300 uppercase">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Measurement &amp; Model Limitations ({calibrationStatus})
                      </div>
                      <ul className="space-y-1.5 text-[var(--text-secondary)]">
                        <li>
                          • <strong>Model Confidence ≠ Validated Accuracy:</strong> Confidence
                          scores reflect detector probabilities, not ground-truth F1/recall.
                        </li>
                        <li>
                          • <strong>Boulder Heights:</strong> Shown only when scientifically
                          supported; single-image detections without valid stereo/DEM relief omit
                          height.
                        </li>
                        <li>
                          • <strong>Observed Area:</strong>{" "}
                          {summary.observedAreaM2
                            ? `${Math.round(summary.observedAreaM2).toLocaleString()} m²`
                            : "Unavailable"}
                          .
                        </li>
                      </ul>
                    </div>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
                <MetricPill
                  label="Total Boulders"
                  value={isLoading ? "..." : summary.totalBoulders.toLocaleString()}
                  accentClass="text-sky-300"
                />
                <MetricPill
                  label="Largest Boulder"
                  value={
                    summary.largestDiameterM !== null
                      ? `${summary.largestDiameterM.toFixed(2)} m`
                      : "—"
                  }
                  sub="equiv. Ø"
                  accentClass="text-amber-300"
                />
                <MetricPill
                  label="Smallest Boulder"
                  value={
                    summary.smallestDiameterM !== null
                      ? `${summary.smallestDiameterM.toFixed(2)} m`
                      : "—"
                  }
                  sub="equiv. Ø"
                />
                <MetricPill
                  label="Mean / Median Size"
                  value={
                    summary.meanDiameterM !== null
                      ? `${summary.meanDiameterM.toFixed(2)} m`
                      : "—"
                  }
                  sub={
                    summary.medianDiameterM !== null
                      ? `med ${summary.medianDiameterM.toFixed(2)} m`
                      : undefined
                  }
                />
                <MetricPill
                  label="Avg Model Confidence"
                  value={
                    summary.avgConfidence !== null
                      ? `${(summary.avgConfidence * 100).toFixed(1)}%`
                      : "—"
                  }
                  sub="model score"
                  accentClass="text-violet-300"
                />
                <MetricPill
                  label="Boulder Density"
                  value={
                    summary.densityPer100m2 !== null
                      ? `${summary.densityPer100m2.toFixed(2)}`
                      : "—"
                  }
                  sub="/ 100 m²"
                  accentClass="text-emerald-300"
                />
              </div>
            </div>

            {/* Main Split Workspace: Dominant Terrain Viewport + Charts | Inspector + Catalogue */}
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-[minmax(0,1fr)_390px] xl:grid-cols-[minmax(0,1fr)_420px]">
              {/* Left Column: Dominant Interactive Surface + Interactive Charts */}
              <div className="flex min-w-0 flex-col gap-3">
                <div
                  className={`flex flex-col overflow-hidden rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] ${
                    isFullscreen ? "fixed inset-3 z-50" : ""
                  }`}
                >
                  {/* Compact Viewport Toolbar */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)]/70 bg-[var(--bg-elevated)]/80 px-3 py-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <div
                        role="group"
                        aria-label="Viewport Mode"
                        className="inline-flex rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-0.5"
                      >
                        <button
                          type="button"
                          aria-pressed={viewportMode === "2d"}
                          onClick={() => setViewportMode("2d")}
                          className={`inline-flex items-center gap-1 rounded-[3px] px-2 py-1 font-mono-tech text-[11px] font-medium transition-colors ${
                            viewportMode === "2d"
                              ? "bg-[var(--accent-primary)]/20 text-[var(--text-primary)]"
                              : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          <Layers className="h-3 w-3" />
                          Regional 2D
                        </button>
                        <button
                          type="button"
                          aria-pressed={viewportMode === "3d"}
                          onClick={() => setViewportMode("3d")}
                          className={`inline-flex items-center gap-1 rounded-[3px] px-2 py-1 font-mono-tech text-[11px] font-medium transition-colors ${
                            viewportMode === "3d"
                              ? "bg-[var(--accent-primary)]/20 text-[var(--text-primary)]"
                              : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                          }`}
                        >
                          <Box className="h-3 w-3" />
                          Terrain 3D
                        </button>
                      </div>

                      <button
                        type="button"
                        aria-pressed={showSegmentation}
                        onClick={() => setShowSegmentation((v) => !v)}
                        className={`rounded-[4px] border px-2 py-1 font-mono-tech text-[10px] transition-colors ${
                          showSegmentation
                            ? "border-amber-400/50 bg-amber-500/15 text-amber-200"
                            : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-muted)]"
                        }`}
                      >
                        Segmentation
                      </button>

                      <button
                        type="button"
                        aria-pressed={showDensityHeatmap}
                        onClick={() => setShowDensityHeatmap((v) => !v)}
                        className={`inline-flex items-center gap-1 rounded-[4px] border px-2 py-1 font-mono-tech text-[10px] transition-colors ${
                          showDensityHeatmap
                            ? "border-rose-400/50 bg-rose-500/15 text-rose-200"
                            : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-muted)]"
                        }`}
                      >
                        <Flame className="h-3 w-3" />
                        Density Heatmap
                      </button>

                      {showDensityHeatmap && (
                        <label className="flex items-center gap-1.5 font-mono-tech text-[10px] text-[var(--text-muted)]">
                          <span>Opacity</span>
                          <input
                            type="range"
                            min={0.15}
                            max={1}
                            step={0.05}
                            value={heatmapOpacity}
                            onChange={(e) => setHeatmapOpacity(Number(e.target.value))}
                            className="h-1 w-16 accent-rose-400"
                          />
                        </label>
                      )}
                    </div>

                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() =>
                          setCameraCommand({ kind: "fit_analysis", seq: Date.now() })
                        }
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 font-mono-tech text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        Fit
                      </button>
                      <button
                        type="button"
                        aria-label="Zoom in"
                        onClick={() => setCameraCommand({ kind: "zoom_in", seq: Date.now() })}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        <ZoomIn className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Zoom out"
                        onClick={() => setCameraCommand({ kind: "zoom_out", seq: Date.now() })}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        <ZoomOut className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Reset camera"
                        onClick={() => setCameraCommand({ kind: "reset", seq: Date.now() })}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label={isFullscreen ? "Exit fullscreen" : "Fullscreen viewport"}
                        onClick={() => setIsFullscreen((v) => !v)}
                        className="rounded border border-[var(--border-subtle)] bg-[var(--bg-well)] p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      >
                        {isFullscreen ? (
                          <Minimize2 className="h-3.5 w-3.5" />
                        ) : (
                          <Maximize2 className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                  </div>

                  {/* Dominant Canvas */}
                  <div
                    className={`relative w-full bg-[#060911] ${
                      isFullscreen ? "flex-1" : "h-[450px] xl:h-[500px]"
                    }`}
                  >
                    {viewportMode === "2d" ? (
                      <Regional2DCanvas
                        analysisId={effectiveAnalysisId}
                        layers={layers}
                        enabledLayers={enabledLayers}
                        layerOpacities={layerOpacities}
                        boulders={boulders}
                        selectedBoulderId={selectedBoulderId}
                        hoveredBoulderId={hoveredBoulderId}
                        highlightedBoulderIds={highlightedBoulderIds}
                        showPolygons={showSegmentation}
                        showCentroids={showSegmentation}
                        activeInspectLayerId={
                          showDensityHeatmap ? "boulder_density" : "orthomosaic"
                        }
                        cameraCommand={cameraCommand}
                        focusCandidateCommand={focusCommand}
                        onSelectBoulder={handleSelectBoulderById}
                        onSelectCell={(cell) => selectCell(cell)}
                      />
                    ) : (
                      <LunarTerrain3DViewer
                        analysisId={effectiveAnalysisId}
                        terrainMeta={terrainMeta.data}
                        terrainGrid={terrainGrid.data}
                        isLoading={Boolean(terrainMeta.isLoading || terrainGrid.isLoading)}
                        layers={layers}
                        activeOverlayId={showDensityHeatmap ? "boulder_density" : "orthomosaic"}
                        onChangeOverlayId={(layerId) =>
                          setShowDensityHeatmap(layerId === "boulder_density")
                        }
                        verticalExaggeration={verticalExaggeration}
                        onChangeExaggeration={setVerticalExaggeration}
                        boulders={boulders}
                        selectedBoulderId={selectedBoulderId}
                        hoveredBoulderId={hoveredBoulderId}
                        showPolygons={showSegmentation}
                        activeInspectLayerId={
                          showDensityHeatmap ? "boulder_density" : "orthomosaic"
                        }
                        cameraCommand={cameraCommand}
                        hudLayout="simulator"
                        onSelectBoulder={handleSelectBoulderById}
                        onSelectCell={(cell) => selectCell(cell)}
                      />
                    )}
                  </div>
                </div>

                {/* Interactive Distributions */}
                <BoulderIntelligenceCharts
                  sizeBins={sizeBins}
                  confidenceBins={confidenceBins}
                  areaBins={areaBins}
                  activeBin={activeBin}
                  onToggleBin={handleToggleBin}
                  onClearBin={() => setActiveBin(null)}
                />
              </div>

              {/* Right Column: Collapsible Boulder Inspector + Searchable Catalogue */}
              <div className="flex min-h-0 flex-col gap-3">
                <BoulderInspectorCard
                  selectedFeature={selectedFeature}
                  detail={boulderDetail.data}
                  isLoadingDetail={boulderDetail.isLoading}
                  isCollapsed={inspectorCollapsed}
                  onToggleCollapse={() => setInspectorCollapsed((v) => !v)}
                  onFocusBoulder={() => {
                    if (selectedFeature) focusOnFeature(selectedFeature);
                  }}
                  onClearSelection={() => selectBoulder(null)}
                />

                <BoulderCataloguePanel
                  boulders={boulders}
                  selectedBoulderId={selectedBoulderId}
                  highlightedBoulderIds={highlightedBoulderIds}
                  onSelectBoulder={handleSelectBoulderFeature}
                  onHoverBoulder={setHoveredBoulderId}
                />
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

export default function BoulderIntelligencePage() {
  return (
    <Suspense
      fallback={
        <AppShell title="Boulder Intelligence" subtitle="Loading boulder workspace...">
          <div className="p-6 text-xs text-[var(--text-muted)]">
            Initializing Boulder Intelligence...
          </div>
        </AppShell>
      }
    >
      <BoulderIntelligenceInner />
    </Suspense>
  );
}
