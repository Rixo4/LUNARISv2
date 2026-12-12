"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Compass,
  Layers,
  Maximize2,
  Minimize2,
  Mountain,
  RotateCcw,
  ShieldAlert,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { LayerManagerPanel } from "@/components/layers/LayerManagerPanel";
import { BoulderInspector } from "@/components/scientific/BoulderInspector";
import { CellInspectorPanel } from "@/components/scientific/CellInspectorPanel";
import { Button, StatTile } from "@/components/ui/Primitives";
import LunarTerrain3DViewer from "@/components/viewer/LunarTerrain3DViewer";
import Regional2DCanvas from "@/components/viewer/Regional2DCanvas";
import { useActiveSession } from "@/hooks/useActiveSession";
import {
  useAnalysisStatusQuery,
  useBoulderDetailQuery,
  useBoulderSpatialQuery,
  useDatasetMetadataQuery,
  useLayersQuery,
  usePointInspectMutation,
  useTerrainGridQuery,
  useTerrainMetadataQuery,
} from "@/hooks/useLunarisQueries";
import { lunarisApi } from "@/lib/api/client";
import { formatLunarLonLat } from "@/lib/utilities/format";
import { useWorkspaceStore, type ViewportRenderMode } from "@/stores/workspaceStore";

export default function LunarExplorerPage() {
  const qc = useQueryClient();
  const { effectiveAnalysisId, effectiveDatasetId } = useActiveSession();
  const {
    globeMode,
    setGlobeMode,
    renderView,
    setRenderView,
    verticalExaggeration,
    setVerticalExaggeration,
    activeTerrainOverlayId,
    setActiveTerrainOverlayId,
    selectedBoulderId,
    hoveredBoulderId,
    selectBoulder,
    selectedCell,
    selectCell,
    enabledLayers,
    layerOpacities,
    activeInspectLayerId,
    toggleLayer,
    setLayerOpacity,
    setActiveInspectLayerId,
    boulderFilters,
    updateBoulderFilters,
    setInspectorOpen,
    cameraCommand,
    dispatchCameraCommand,
    cameraReadout,
    setCameraReadout,
    setExperienceLevel,
    experienceLevel,
  } = useWorkspaceStore();

  const [layerPopoverOpen, setLayerPopoverOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [cursorReadout, setCursorReadout] = useState<{
    pxX: number;
    pxY: number;
    lonDeg: number | null;
    latDeg: number | null;
  } | null>(null);

  const statusQuery = useAnalysisStatusQuery(effectiveAnalysisId);
  const isCompleted =
    statusQuery.data?.execution_state === "COMPLETED" ||
    statusQuery.data?.execution_state === "COMPLETED_WITH_LIMITATIONS" ||
    Boolean(effectiveAnalysisId);

  const dataset = useDatasetMetadataQuery(effectiveDatasetId);
  const layers = useLayersQuery(effectiveAnalysisId, isCompleted);
  const spatial = useBoulderSpatialQuery(effectiveAnalysisId, boulderFilters, isCompleted);
  const boulderDetail = useBoulderDetailQuery(effectiveAnalysisId, selectedBoulderId);
  const pointInspect = usePointInspectMutation(effectiveAnalysisId);

  const isGeoreferenced = dataset.data?.coordinate_system_mode !== "image_local";
  const effectiveRenderView: "regional2d" | "terrain3d" =
    renderView === "terrain3d" ? "terrain3d" : "regional2d";

  const terrainMeta = useTerrainMetadataQuery(
    effectiveAnalysisId,
    isCompleted && effectiveRenderView === "terrain3d"
  );
  const terrainGrid = useTerrainGridQuery(
    effectiveAnalysisId,
    2,
    isCompleted && effectiveRenderView === "terrain3d" && Boolean(terrainMeta.data?.available)
  );

  const demUploadMut = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return lunarisApi.uploadDatasetDem(effectiveDatasetId, fd);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["dataset-meta", effectiveDatasetId] });
      void qc.invalidateQueries({ queryKey: ["terrain-meta", effectiveAnalysisId] });
      void qc.invalidateQueries({ queryKey: ["terrain-grid", effectiveAnalysisId] });
      void qc.invalidateQueries({ queryKey: ["layers", effectiveAnalysisId] });
    },
  });

  // Escape exits immersive fullscreen cleanly
  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  const handleSelectCell = (cell: Parameters<typeof selectCell>[0]) => {
    selectCell(cell);
    selectBoulder(null);
    if (cell) {
      setInspectorOpen(true);
      pointInspect.mutate({
        layerId: activeInspectLayerId,
        row: cell.row,
        col: cell.col,
        lon_deg: cell.lonDeg ?? undefined,
        lat_deg: cell.latDeg ?? undefined,
        px_x: cell.pxX,
        px_y: cell.pxY,
      });
    }
  };

  const inspectorNode =
    selectedBoulderId || boulderDetail.isLoading ? (
      <div className="space-y-3">
        <BoulderInspector detail={boulderDetail.data} isLoading={boulderDetail.isLoading} />
        <div className="flex gap-2">
          <Link href="/analysis" className="flex-1">
            <Button size="xs" variant="secondary" className="w-full">
              Open Catalogue
            </Button>
          </Link>
        </div>
      </div>
    ) : selectedCell || pointInspect.data || pointInspect.isPending ? (
      <CellInspectorPanel inspection={pointInspect.data} isPending={pointInspect.isPending} />
    ) : (
      <div className="space-y-4">
        <StatTile
          label="Active AOI"
          value={dataset.data?.name ?? effectiveDatasetId}
          hint={isGeoreferenced ? "IAU_2015:30100 · Spherical Moon" : "Tier B Image-Local"}
        />
        <StatTile
          label="Mapped Candidates"
          value={spatial.data?.features?.length ?? "—"}
          mono
          tone="cyan"
          hint="Click any boulder polygon or terrain cell to inspect."
        />
        <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs text-[var(--text-secondary)]">
          Missing measurements (such as boulder heights when solar geometry is unavailable) remain explicitly marked{" "}
          <span className="font-mono-tech text-[var(--text-primary)]">null</span>.
        </div>
      </div>
    );

  const explorerBody = (
    <div
      className={
        fullscreen
          ? "fixed inset-0 z-50 h-screen w-screen overflow-hidden bg-[#05070b]"
          : "relative h-full w-full overflow-hidden bg-[#05070b]"
      }
    >
      {/* Active Geospatial / Visualization Engine */}
      {effectiveRenderView === "regional2d" && (
        <Regional2DCanvas
          analysisId={effectiveAnalysisId}
          layers={layers.data?.layers ?? []}
          enabledLayers={enabledLayers}
          layerOpacities={layerOpacities}
          boulders={spatial.data?.features ?? []}
          selectedBoulderId={selectedBoulderId}
          hoveredBoulderId={hoveredBoulderId}
          showPolygons={boulderFilters.showPolygons}
          showCentroids={boulderFilters.showCentroids}
          activeInspectLayerId={activeInspectLayerId}
          cameraCommand={cameraCommand}
          onSelectBoulder={(id) => {
            selectBoulder(id);
            if (id) setInspectorOpen(true);
          }}
          onSelectCell={handleSelectCell}
          onCursorReadout={setCursorReadout}
        />
      )}

      {effectiveRenderView === "terrain3d" && (
        <LunarTerrain3DViewer
          analysisId={effectiveAnalysisId}
          terrainMeta={terrainMeta.data}
          terrainGrid={terrainGrid.data}
          isLoading={terrainMeta.isLoading || terrainGrid.isLoading}
          error={
            terrainGrid.error instanceof Error
              ? terrainGrid.error.message
              : terrainMeta.error instanceof Error
                ? terrainMeta.error.message
                : null
          }
          layers={layers.data?.layers ?? []}
          activeOverlayId={activeTerrainOverlayId}
          onChangeOverlayId={setActiveTerrainOverlayId}
          verticalExaggeration={verticalExaggeration}
          onChangeExaggeration={setVerticalExaggeration}
          boulders={spatial.data?.features ?? []}
          selectedBoulderId={selectedBoulderId}
          hoveredBoulderId={hoveredBoulderId}
          showPolygons={boulderFilters.showPolygons}
          cameraCommand={cameraCommand}
          activeInspectLayerId={activeInspectLayerId}
          onUploadDem={(file) => demUploadMut.mutate(file)}
          isUploadingDem={demUploadMut.isPending}
          demUploadError={demUploadMut.error instanceof Error ? demUploadMut.error.message : null}
          onSelectBoulder={(id) => {
            selectBoulder(id);
            if (id) setInspectorOpen(true);
          }}
          onSelectCell={handleSelectCell}
        />
      )}

      {/* Eclipse Floating Mode Switcher (Regional 2D & Terrain 3D only) */}
      <div className="glass-hud absolute top-4 left-1/2 z-20 flex -translate-x-1/2 items-center gap-1 rounded-md p-1 shadow-xl">
        <button
          type="button"
          onClick={() => setRenderView("regional2d")}
          className={`rounded-[4px] px-3 py-1.5 text-xs font-medium transition-colors ${
            effectiveRenderView === "regional2d"
              ? "bg-[var(--accent-primary)] font-semibold text-white shadow-[0_0_10px_rgba(59,130,246,0.3)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          Regional 2D
        </button>
        <button
          type="button"
          onClick={() => setRenderView("terrain3d")}
          className={`inline-flex items-center gap-1.5 rounded-[4px] px-3 py-1.5 text-xs font-medium transition-colors ${
            effectiveRenderView === "terrain3d"
              ? "bg-[var(--accent-primary)] font-semibold text-white shadow-[0_0_10px_rgba(59,130,246,0.3)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          <Mountain className="h-3.5 w-3.5" />
          Terrain 3D
        </button>
      </div>

      {/* Top-Left Compact Controls (Layers) */}
      <div className="absolute top-4 left-4 z-20 flex items-center gap-2">
        <button
          type="button"
          onClick={() => setLayerPopoverOpen((v) => !v)}
          className={`glass-hud inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            layerPopoverOpen
              ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/15 text-[var(--text-primary)] shadow-[0_0_8px_rgba(59,130,246,0.25)]"
              : "text-[var(--text-primary)] hover:border-[var(--accent-primary)]/60"
          }`}
        >
          <Layers className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          Layers
        </button>
      </div>

      {/* Top-Right Compact Camera & Fullscreen HUD */}
      <div className="glass-hud absolute top-4 right-4 z-20 flex items-center divide-x divide-[var(--border-subtle)] rounded-md p-0.5">
        <button
          type="button"
          title="Fit Region"
          aria-label="Fit Region"
          onClick={() => dispatchCameraCommand("fit_analysis")}
          className="h-7 rounded-l-[3px] px-2 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
        >
          Fit
        </button>
        <button
          type="button"
          title="Zoom In"
          aria-label="Zoom In"
          onClick={() => dispatchCameraCommand("zoom_in")}
          className="inline-flex h-7 w-7 items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
        >
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          title="Zoom Out"
          aria-label="Zoom Out"
          onClick={() => dispatchCameraCommand("zoom_out")}
          className="inline-flex h-7 w-7 items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
        >
          <ZoomOut className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          title="Reset View"
          aria-label="Reset View"
          onClick={() => dispatchCameraCommand("reset")}
          className="inline-flex h-7 w-7 items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          title={fullscreen ? "Exit Fullscreen (Esc)" : "Fullscreen Explorer"}
          aria-label="Toggle Fullscreen"
          onClick={() => setFullscreen((v) => !v)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-r-[3px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
        >
          {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* Contextual Layer Manager Popover */}
      {layerPopoverOpen && (
        <div className="glass-hud absolute top-16 left-4 z-30 max-h-[72vh] w-80 overflow-y-auto rounded-md p-2 shadow-2xl">
          <LayerManagerPanel
            layers={layers.data?.layers ?? []}
            enabledLayers={enabledLayers}
            layerOpacities={layerOpacities}
            activeInspectLayerId={activeInspectLayerId}
            boulderFilters={boulderFilters}
            onToggleLayer={(id) => toggleLayer(id)}
            onSetOpacity={setLayerOpacity}
            onSetInspectLayer={setActiveInspectLayerId}
            onUpdateBoulderFilters={updateBoulderFilters}
          />
        </div>
      )}

      {/* Bottom-Left Coordinate Readout */}
      <div className="glass-hud font-mono-tech absolute bottom-4 left-4 z-20 rounded-lg px-3 py-1.5 text-[11px] text-[var(--text-primary)]">
        {effectiveRenderView === "regional2d" && cursorReadout
          ? `px (${Math.round(cursorReadout.pxX)}, ${Math.round(cursorReadout.pxY)}) · ${formatLunarLonLat(cursorReadout.lonDeg, cursorReadout.latDeg)}`
          : formatLunarLonLat(cameraReadout.lonDeg, cameraReadout.latDeg)}
      </div>

      {/* Bottom-Right Hazard Legend (+ optional Exit Presentation) */}
      <div className="absolute right-4 bottom-4 z-20 flex flex-wrap items-center justify-end gap-2">
        <div
          aria-label="Hazard legend"
          className="glass-hud font-mono-tech flex flex-wrap items-center gap-2.5 rounded-lg px-3 py-1.5 text-[11px] text-[var(--text-primary)]"
        >
          <span className="text-[var(--hazard-low)]">● Low</span>
          <span className="text-[var(--hazard-caution)]">▲ Caution</span>
          <span className="text-[var(--hazard-high)]">◆ High</span>
          <span className="text-[var(--hazard-unknown)]">? Unknown</span>
        </div>
        {experienceLevel === "presentation" && (
          <button
            type="button"
            onClick={() => setExperienceLevel("professional")}
            className="glass-hud rounded-lg px-3 py-1.5 text-xs font-medium text-[var(--text-primary)]"
          >
            Exit Presentation
          </button>
        )}
      </div>
    </div>
  );

  if (fullscreen) {
    return explorerBody;
  }

  return (
    <AppShell
      title="Lunar Explorer"
      subtitle="Globe, 2D Regional & 3D DEM Terrain"
      noPadding
      inspectorTitle={
        boulderDetail.data?.record?.boulder_id ??
        (pointInspect.data ? `Cell [${pointInspect.data.grid_cell.row}, ${pointInspect.data.grid_cell.col}]` : "Explorer Telemetry")
      }
      inspectorSubtitle={boulderDetail.data ? "Physical Boulder Measurements" : effectiveDatasetId}
      inspectorContent={inspectorNode}
      topBarActions={
        <div className="flex items-center gap-1.5">
          <Link href="/hazards">
            <Button size="xs" variant="ghost">
              <ShieldAlert className="h-3.5 w-3.5" />
              Hazards
            </Button>
          </Link>
          <Link href="/mission">
            <Button size="xs" variant="ghost">
              <Compass className="h-3.5 w-3.5" />
              Mission
            </Button>
          </Link>
        </div>
      }
    >
      {explorerBody}
    </AppShell>
  );
}
