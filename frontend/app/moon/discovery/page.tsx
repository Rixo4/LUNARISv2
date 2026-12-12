"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  ChevronDown,
  ChevronRight,
  Compass,
  Eye,
  EyeOff,
  Focus,
  Grid,
  Layers,
  MapPin,
  Maximize2,
  Minimize2,
  Orbit,
  RefreshCw,
  RotateCcw,
  Search,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Primitives";
import type {
  DiscoveryIntelligencePayload,
  DiscoveryOverlayOpacities,
  DiscoveryOverlayToggles,
} from "@/components/viewer/DiscoveryGlobeViewer";
import { DiscoveryDynamicHost } from "@/components/viewer/DiscoveryDynamicHost";
import { DEFAULT_BACKEND_URL } from "@/lib/api/client";
import {
  isValidLonLatBounds,
  type RegisteredDiscoveryRecord,
  type UnregisteredDatasetRecord,
} from "@/lib/lunar/discoveryLocalization";
import { formatLunarLonLat } from "@/lib/utilities/format";
import { useDiscoveryStore } from "@/stores/discoveryStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

interface AtlasRegionSummary {
  dataset_id: string;
  dataset_name: string;
  analysis_id: string | null;
  revision_id: string | null;
  hazard_version: number | null;
  execution_state: string | null;
  method: string;
  status: string;
  confidence: number;
  crs_id: string;
  width_px: number | null;
  height_px: number | null;
  estimated_orientation_deg: number | null;
  estimated_gsd_m_per_px: number | null;
  bounds_lonlat_deg: number[] | null;
  footprint_polygon?: number[][] | null;
  center_lon_deg: number;
  center_lat_deg: number;
  preview_url: string | null;
  registered_utc: string;
  boulder_count: number;
  has_measured_dem: boolean;
  terrain_source: "measured_dem" | "ai_estimated" | "none";
}

interface AtlasApiResponse {
  total_analyzed_images: number;
  registered_regions_count: number;
  unregistered_images_count: number;
  total_unique_mapped_area_m2: number;
  total_unique_mapped_area_km2: number;
  lunar_surface_discovered_pct: number;
  total_detected_boulders: number;
  registered_regions: AtlasRegionSummary[];
  unregistered_images: Array<{
    dataset_id: string;
    name: string;
    tier: string | null;
    coordinate_system_mode: string | null;
    width_px: number | null;
    height_px: number | null;
    analysis_id: string | null;
    created_utc: string;
    reason: string;
    localization_status?: "rejected" | "awaiting_localization";
  }>;
}

export default function DiscoveryMoonPage() {
  const activeDatasetId = useWorkspaceStore((s) => s.activeDatasetId);
  const activeAnalysisId = useWorkspaceStore((s) => s.activeAnalysisId);
  const {
    registeredDiscoveries,
    unregisteredQueue,
    selectedDiscoveryId,
    showCoordinateGrid,
    cameraReadout,
    syncRegisteredDiscoveriesFromAtlas,
    setUnregisteredQueue,
    setSelectedDiscoveryId,
    toggleDiscoveryVisibility,
    setShowCoordinateGrid,
    setCameraReadout,
  } = useDiscoveryStore();

  const [atlasOpen, setAtlasOpen] = useState(true);
  const [overlayPopoverOpen, setOverlayPopoverOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [currentImageOnly, setCurrentImageOnly] = useState(false);
  const [blendingMode, setBlendingMode] = useState<"seamless" | "original">("seamless");
  const [showFootprints, setShowFootprints] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<string | null>(null);

  const [atlasStats, setAtlasStats] = useState<AtlasApiResponse | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [intelligenceByDataset, setIntelligenceByDataset] = useState<
    Record<string, DiscoveryIntelligencePayload>
  >({});
  const inFlightIntelRef = useRef<Set<string>>(new Set());

  const [overlayEnabled, setOverlayEnabled] = useState<DiscoveryOverlayToggles>({
    imagery: true,
    density: false,
    hazard: false,
    terrain: false,
    uncertainty: false,
  });
  const [overlayOpacities, setOverlayOpacities] = useState<DiscoveryOverlayOpacities>({
    imagery: 1.0,
    density: 0.65,
    hazard: 0.65,
    terrain: 0.65,
  });

  const [inspectedCoord, setInspectedCoord] = useState<{ lonDeg: number; latDeg: number } | null>(null);
  const [baseSource, setBaseSource] = useState<string>("Offline relief (NASA SVS)");
  const [cameraCommand, setCameraCommand] = useState<{
    kind: "reset" | "zoom_in" | "zoom_out";
    seq: number;
  } | null>(null);
  const [flyToDiscovery, setFlyToDiscovery] = useState<{
    record: RegisteredDiscoveryRecord;
    seq: number;
  } | null>(null);
  const prevRegIdsRef = useRef<Set<string> | null>(null);

  const syncDiscoveryAtlas = useCallback(async () => {
    setSyncing(true);
    setSyncNotice(null);
    try {
      const resp = await fetch(`${DEFAULT_BACKEND_URL}/v1/localization/atlas`);
      if (!resp.ok) throw new Error(`Atlas fetch failed (${resp.status})`);
      const atlasData = (await resp.json()) as AtlasApiResponse;
      setAtlasStats(atlasData);

      const registered: RegisteredDiscoveryRecord[] = [];
      for (const item of atlasData.registered_regions) {
        if (!isValidLonLatBounds(item.bounds_lonlat_deg)) continue;
        const [w, s, e, n] = item.bounds_lonlat_deg;
        registered.push({
          id: `disc_loc_${item.dataset_id}`,
          datasetId: item.dataset_id,
          datasetName: item.dataset_name,
          analysisId: item.analysis_id,
          previewUrl: item.preview_url ? `${DEFAULT_BACKEND_URL}${item.preview_url}` : null,
          registration: {
            crsId: item.crs_id || "IAU_2015:30100",
            projectionMode: "lunar_georeferenced",
            resolutionMPerPx: item.estimated_gsd_m_per_px,
            widthPx: item.width_px ?? 0,
            heightPx: item.height_px ?? 0,
            boundsLonLatDeg: [w, s, e, n],
            boundsProjectedM: null,
            orientationDeg: item.estimated_orientation_deg ?? 0,
            centerLonDeg: item.center_lon_deg,
            centerLatDeg: item.center_lat_deg,
            footprintGeoJson: {
              type: "Polygon",
              coordinates: [
                Array.isArray(item.footprint_polygon) && item.footprint_polygon.length >= 4
                  ? item.footprint_polygon
                  : [[w, s], [e, s], [e, n], [w, n], [w, s]],
              ],
            },
            source: item.method === "geotiff_orthomosaic" ? "analysis_orthomosaic_layer" : "ai_localized",
            methodLabel: item.method,
            confidence: item.confidence,
          },
          registeredAtUtc: item.registered_utc,
          visible: true,
        });
      }

      const unregistered: UnregisteredDatasetRecord[] = atlasData.unregistered_images.map((u) => ({
        datasetId: u.dataset_id,
        name: u.name,
        tier: u.tier ?? "tier_b_nongeoreferenced",
        coordinateSystemMode: u.coordinate_system_mode ?? "image_local",
        widthPx: u.width_px,
        heightPx: u.height_px,
        createdUtc: u.created_utc,
        reason: u.reason,
        localizationStatus: u.localization_status === "rejected" ? "failed" : "awaiting_localization",
      }));

      syncRegisteredDiscoveriesFromAtlas(registered);
      setUnregisteredQueue(unregistered);

      // Automatically fly ONLY when a genuinely new discovery is registered after initial load
      const nextIds = new Set(registered.map((r) => r.id));
      const prevIds = prevRegIdsRef.current;
      const newlyAdded =
        prevIds === null
          ? null
          : registered.find((r) => !prevIds.has(r.id)) ?? null;
      prevRegIdsRef.current = nextIds;

      if (newlyAdded) {
        setSelectedDiscoveryId(newlyAdded.id);
        setFlyToDiscovery({ record: newlyAdded, seq: Date.now() });
      } else if (prevIds === null && registered.length > 0) {
        const preferred =
          (activeAnalysisId ? registered.find((d) => d.analysisId === activeAnalysisId) : null) ??
          (activeDatasetId ? registered.find((d) => d.datasetId === activeDatasetId) : null) ??
          registered[0];
        if (preferred) setSelectedDiscoveryId(preferred.id);
      }
    } catch (err) {
      setSyncNotice(
        err instanceof Error ? err.message : "Backend unavailable — showing cached Discovery Atlas."
      );
    } finally {
      setSyncing(false);
    }
  }, [syncRegisteredDiscoveriesFromAtlas, setUnregisteredQueue, setSelectedDiscoveryId]);

  useEffect(() => {
    void syncDiscoveryAtlas();
    const onFocus = () => {
      void syncDiscoveryAtlas();
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [syncDiscoveryAtlas]);

  // Current analyzed image: matches activeAnalysisId / activeDatasetId if registered, else newest registered discovery
  const currentDiscoveryId = useMemo(() => {
    if (activeAnalysisId) {
      const byAnalysis = registeredDiscoveries.find((d) => d.analysisId === activeAnalysisId);
      if (byAnalysis) return byAnalysis.id;
    }
    if (activeDatasetId) {
      const match = registeredDiscoveries.find((d) => d.datasetId === activeDatasetId);
      if (match) return match.id;
    }
    return registeredDiscoveries[0]?.id ?? null;
  }, [activeAnalysisId, activeDatasetId, registeredDiscoveries]);

  const selectedRecord = currentImageOnly
    ? registeredDiscoveries.find((d) => d.id === currentDiscoveryId) ?? null
    : registeredDiscoveries.find((d) => d.id === selectedDiscoveryId) ??
      registeredDiscoveries.find((d) => d.id === currentDiscoveryId) ??
      null;

  const intelligence = selectedRecord
    ? (intelligenceByDataset[selectedRecord.datasetId] ?? null)
    : null;

  const ensureDatasetIntelligence = useCallback(
    (datasetIds: string[]) => {
      const missing = datasetIds.filter(
        (did) => did && !intelligenceByDataset[did] && !inFlightIntelRef.current.has(did)
      );
      if (missing.length === 0) return;
      for (const did of missing) {
        inFlightIntelRef.current.add(did);
        void fetch(
          `${DEFAULT_BACKEND_URL}/v1/localization/datasets/${encodeURIComponent(did)}/intelligence`
        )
          .then((r) => (r.ok ? r.json() : null))
          .then((data: DiscoveryIntelligencePayload | null) => {
            if (data) {
              setIntelligenceByDataset((prev) =>
                prev[did] ? prev : { ...prev, [did]: data }
              );
            }
          })
          .catch(() => {
            // Keep existing cached intelligence for other datasets
          })
          .finally(() => {
            inFlightIntelRef.current.delete(did);
          });
      }
    },
    [intelligenceByDataset]
  );

  const selectedAtlasDetail = useMemo(
    () =>
      atlasStats?.registered_regions.find(
        (r) => `disc_loc_${r.dataset_id}` === selectedRecord?.id
      ) ?? null,
    [atlasStats, selectedRecord]
  );

  useEffect(() => {
    if (!selectedRecord) return;
    ensureDatasetIntelligence([selectedRecord.datasetId]);
  }, [selectedRecord, ensureDatasetIntelligence]);

  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  const handleSelectAndFly = (record: RegisteredDiscoveryRecord) => {
    setSelectedDiscoveryId(record.id);
    setFlyToDiscovery({ record, seq: Date.now() });
  };

  const handleToggleCurrentOnly = () => {
    const next = !currentImageOnly;
    setCurrentImageOnly(next);
    if (next && currentDiscoveryId) {
      const rec = registeredDiscoveries.find((d) => d.id === currentDiscoveryId);
      if (rec) handleSelectAndFly(rec);
    }
  };

  const qLower = searchQuery.trim().toLowerCase();
  const filteredRegistered = useMemo(
    () =>
      registeredDiscoveries.filter((rec) => {
        if (!qLower) return true;
        return (
          rec.datasetName.toLowerCase().includes(qLower) ||
          rec.datasetId.toLowerCase().includes(qLower)
        );
      }),
    [registeredDiscoveries, qLower]
  );

  // Unlocated analyzed images (explicitly rejected or awaiting localization)
  const unlocatedAnalyzed = useMemo(
    () => unregisteredQueue.filter((u) => u.localizationStatus === "failed"),
    [unregisteredQueue]
  );

  const content = (
    <div
      className={
        fullscreen
          ? "fixed inset-0 z-50 h-screen w-screen overflow-hidden bg-[#05070c]"
          : "relative h-full w-full overflow-hidden bg-[#05070c]"
      }
    >
      <DiscoveryDynamicHost
        discoveries={registeredDiscoveries}
        selectedDiscoveryId={selectedRecord?.id ?? null}
        currentDiscoveryId={currentDiscoveryId}
        currentImageOnly={currentImageOnly}
        blendingMode={blendingMode}
        showFootprints={showFootprints}
        intelligence={intelligence}
        intelligenceByDataset={intelligenceByDataset}
        onViewportDatasetsChange={ensureDatasetIntelligence}
        overlayEnabled={overlayEnabled}
        overlayOpacities={overlayOpacities}
        showCoordinateGrid={showCoordinateGrid}
        cameraCommand={cameraCommand}
        flyToDiscovery={flyToDiscovery}
        onCameraChange={setCameraReadout}
        onBaseSourceChange={setBaseSource}
        onInspectCoordinate={setInspectedCoord}
        onSelectDiscovery={(id) => {
          const rec = registeredDiscoveries.find((d) => d.id === id);
          if (rec) handleSelectAndFly(rec);
        }}
      />

      {/* Top-Left Toolbar: Status, Current Image Only Toggle, Science Layers, 30° Grid, Sync */}
      <div className="absolute top-4 left-4 z-20 flex flex-wrap items-center gap-2">
        <div className="glass-hud flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium text-[var(--text-primary)]">
          <Orbit className="h-3.5 w-3.5 text-cyan-400" />
          <span>Discovery Mode</span>
          <span className="rounded-[3px] bg-cyan-500/15 px-1.5 py-0.5 font-mono-tech text-[10px] text-cyan-300">
            {registeredDiscoveries.length} mapped
          </span>
        </div>

        <button
          type="button"
          onClick={handleToggleCurrentOnly}
          aria-pressed={currentImageOnly}
          className={`glass-hud flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
            currentImageOnly
              ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/15 text-[var(--text-primary)] shadow-[0_0_8px_rgba(59,130,246,0.25)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          <Focus className="h-3.5 w-3.5" />
          <span>Current Image Only</span>
          <span className="rounded-[3px] bg-black/40 px-1 py-0.5 font-mono-tech text-[10px]">
            {currentImageOnly ? "ON" : "OFF"}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setBlendingMode((m) => (m === "seamless" ? "original" : "seamless"))}
          aria-pressed={blendingMode === "seamless"}
          title="Toggle between Seamless Blending and Original Imagery for scientific inspection"
          className={`glass-hud flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
            blendingMode === "seamless"
              ? "border border-emerald-400/50 bg-emerald-500/15 text-emerald-200"
              : "border border-amber-400/50 bg-amber-500/15 text-amber-200"
          }`}
        >
          <span>{blendingMode === "seamless" ? "Seamless Blending" : "Original Imagery"}</span>
        </button>

        <button
          type="button"
          onClick={() => setShowFootprints((v) => !v)}
          aria-pressed={showFootprints}
          title="Always show footprint borders (when off, borders appear on hover or selection)"
          className={`glass-hud flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
            showFootprints
              ? "text-[var(--accent-primary)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          <span>Borders</span>
        </button>

        <button
          type="button"
          onClick={() => setOverlayPopoverOpen((v) => !v)}
          className="glass-hud flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)]/60"
        >
          <Layers className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span>Science Layers</span>
        </button>

        <button
          type="button"
          onClick={() => setShowCoordinateGrid(!showCoordinateGrid)}
          className={`glass-hud flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
            showCoordinateGrid
              ? "text-[var(--accent-primary)]"
              : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          }`}
        >
          <Grid className="h-3.5 w-3.5" />
          <span>30° Grid</span>
        </button>

        <button
          type="button"
          onClick={() => void syncDiscoveryAtlas()}
          disabled={syncing}
          className="glass-hud flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
          <span>Sync</span>
        </button>
      </div>

      {/* Scientific Overlay Popover */}
      {overlayPopoverOpen && (
        <div className="glass-hud absolute top-16 left-4 z-30 w-72 rounded-xl p-4 shadow-2xl space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-display font-semibold text-[var(--text-primary)]">
              Discovery Overlays
            </span>
            <button
              type="button"
              onClick={() => setOverlayPopoverOpen(false)}
              className="text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Close
            </button>
          </div>

          <div className="space-y-2 text-[var(--text-secondary)]">
            <label className="flex items-center justify-between gap-2 cursor-pointer">
              <span>Uploaded Imagery</span>
              <input
                type="checkbox"
                checked={overlayEnabled.imagery}
                onChange={(e) => setOverlayEnabled((p) => ({ ...p, imagery: e.target.checked }))}
              />
            </label>
            {overlayEnabled.imagery && (
              <input
                type="range"
                min={0.2}
                max={1}
                step={0.05}
                value={overlayOpacities.imagery}
                onChange={(e) => setOverlayOpacities((p) => ({ ...p, imagery: Number(e.target.value) }))}
                className="w-full accent-[var(--accent-primary)]"
              />
            )}

            <label className="flex items-center justify-between gap-2 cursor-pointer">
              <span>Boulder Density</span>
              <input
                type="checkbox"
                checked={overlayEnabled.density}
                onChange={(e) => setOverlayEnabled((p) => ({ ...p, density: e.target.checked }))}
              />
            </label>

            <label className="flex items-center justify-between gap-2 cursor-pointer">
              <span>Composite Hazard</span>
              <input
                type="checkbox"
                checked={overlayEnabled.hazard}
                onChange={(e) => setOverlayEnabled((p) => ({ ...p, hazard: e.target.checked }))}
              />
            </label>

            <label className="flex items-center justify-between gap-2 cursor-pointer">
              <span>
                Terrain / Slope{" "}
                <span className="font-mono-tech text-[9px] text-[var(--text-muted)]">
                  ({intelligence?.has_measured_dem ? "Measured" : "Approx"})
                </span>
              </span>
              <input
                type="checkbox"
                checked={overlayEnabled.terrain}
                onChange={(e) => setOverlayEnabled((p) => ({ ...p, terrain: e.target.checked }))}
              />
            </label>
          </div>

          <div className="border-t border-[var(--border-subtle)] pt-2 flex items-center gap-3 font-mono-tech text-[10px]">
            <span className="inline-flex items-center gap-1 text-cyan-300">
              <span className="h-2 w-2 rounded-full bg-cyan-400" /> Current
            </span>
            <span className="inline-flex items-center gap-1 text-amber-300">
              <span className="h-2 w-2 rounded-full bg-amber-400" /> Previous
            </span>
          </div>
        </div>
      )}

      {/* Top-Right: Camera & Fullscreen Controls */}
      <div className="glass-hud absolute top-4 right-4 z-20 flex items-center gap-1 rounded-lg p-1">
        <button
          type="button"
          onClick={() => setCameraCommand({ kind: "zoom_in", seq: Date.now() })}
          className="rounded p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          title="Zoom in"
        >
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setCameraCommand({ kind: "zoom_out", seq: Date.now() })}
          className="rounded p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          title="Zoom out"
        >
          <ZoomOut className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => {
            setInspectedCoord(null);
            setCameraCommand({ kind: "reset", seq: Date.now() });
          }}
          className="rounded p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          title="Reset camera to full globe"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setFullscreen((v) => !v)}
          className="rounded p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
          title={fullscreen ? "Exit Fullscreen (Esc)" : "Fullscreen"}
        >
          {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* Compact Collapsible Discovery History & Stats Panel */}
      <div className="absolute top-16 right-4 z-20 flex flex-col items-end gap-2">
        <button
          type="button"
          onClick={() => setAtlasOpen((v) => !v)}
          aria-expanded={atlasOpen}
          className="glass-hud flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-medium text-[var(--text-primary)] shadow-lg hover:bg-[var(--bg-elevated)]"
        >
          <MapPin className="h-3.5 w-3.5 text-cyan-400" />
          <span>Discovery Atlas</span>
          {atlasOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </button>

        {atlasOpen && (
          <aside
            aria-label="Discovery Atlas"
            className="glass-hud w-[330px] sm:w-[360px] max-h-[calc(100vh-11rem)] overflow-y-auto rounded-xl p-3 shadow-2xl space-y-3 text-xs"
          >
            {/* Compact Metrics */}
            <div className="grid grid-cols-3 gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 p-2 font-mono-tech">
              <div>
                <div className="text-[9px] text-[var(--text-muted)]">ANALYZED</div>
                <div className="text-xs font-semibold text-[var(--text-primary)]">
                  {atlasStats?.total_analyzed_images ?? 0}
                </div>
              </div>
              <div>
                <div className="text-[9px] text-[var(--text-muted)]">REGISTERED</div>
                <div className="text-xs font-semibold text-cyan-300">
                  {atlasStats?.registered_regions_count ?? registeredDiscoveries.length}
                </div>
              </div>
              <div>
                <div className="text-[9px] text-[var(--text-muted)]">BOULDERS</div>
                <div className="text-xs font-semibold text-amber-300">
                  {atlasStats?.total_detected_boulders ?? 0}
                </div>
              </div>
              <div className="col-span-2">
                <div className="text-[9px] text-[var(--text-muted)]">UNIQUE MAPPED AREA</div>
                <div className="text-[11px] font-semibold text-[var(--text-primary)]">
                  {(atlasStats?.total_unique_mapped_area_km2 ?? 0).toFixed(4)} km² (
                  {(atlasStats?.lunar_surface_discovered_pct ?? 0).toFixed(6)}%)
                </div>
              </div>
              <div>
                <div className="text-[9px] text-[var(--text-muted)]">UNLOCATED</div>
                <div className="text-xs font-semibold text-[var(--text-secondary)]">
                  {atlasStats?.unregistered_images_count ?? unregisteredQueue.length}
                </div>
              </div>
            </div>

            {syncNotice && (
              <div className="rounded-lg border border-amber-500/40 bg-amber-950/50 px-2.5 py-1.5 text-[11px] text-amber-200">
                {syncNotice}
              </div>
            )}

            {/* Selected / Current Discovery Inspector */}
            {selectedRecord && (
              <div
                className={`rounded-lg border p-2.5 space-y-2 ${
                  selectedRecord.id === currentDiscoveryId
                    ? "border-cyan-400/50 bg-cyan-950/25"
                    : "border-amber-400/40 bg-amber-950/20"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-display font-semibold text-[var(--text-primary)] truncate">
                      {selectedRecord.datasetName}
                    </div>
                    <div className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                      {formatLunarLonLat(
                        selectedRecord.registration.centerLonDeg,
                        selectedRecord.registration.centerLatDeg
                      )}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded px-1.5 py-0.5 font-mono-tech text-[9px] ${
                      selectedRecord.id === currentDiscoveryId
                        ? "bg-cyan-500/20 text-cyan-300"
                        : "bg-amber-500/20 text-amber-300"
                    }`}
                  >
                    {selectedRecord.id === currentDiscoveryId ? "Current" : "Previous"} ·{" "}
                    {selectedRecord.registration.confidence != null
                      ? `${(selectedRecord.registration.confidence * 100).toFixed(0)}%`
                      : "OK"}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-1 font-mono-tech text-[10px] text-[var(--text-secondary)]">
                  <span>Boulders: {intelligence?.boulder_count ?? selectedAtlasDetail?.boulder_count ?? 0}</span>
                  <span>
                    GSD:{" "}
                    {selectedRecord.registration.resolutionMPerPx != null
                      ? `${selectedRecord.registration.resolutionMPerPx} m/px`
                      : "N/A"}
                  </span>
                </div>

                {selectedRecord.analysisId && (
                  <div className="flex items-center gap-1.5">
                    <Link
                      href={`/explorer?dataset=${encodeURIComponent(selectedRecord.datasetId)}&analysis=${encodeURIComponent(selectedRecord.analysisId)}&view=2d`}
                      className="flex-1 rounded-md bg-[var(--accent-primary)]/15 px-2 py-1 text-center text-[10px] font-semibold text-[var(--accent-primary)] hover:bg-[var(--accent-primary)]/25"
                    >
                      Regional 2D →
                    </Link>
                    <Link
                      href={`/explorer?dataset=${encodeURIComponent(selectedRecord.datasetId)}&analysis=${encodeURIComponent(selectedRecord.analysisId)}&view=3d`}
                      className="flex-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-center text-[10px] font-medium text-[var(--text-primary)] hover:border-[var(--accent-primary)]"
                    >
                      Terrain 3D →
                    </Link>
                  </div>
                )}
              </div>
            )}

            {/* Search */}
            {registeredDiscoveries.length > 0 && (
              <div className="relative">
                <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter discoveries..."
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[#070a10] py-1.5 pr-2.5 pl-8 text-[11px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                />
              </div>
            )}

            {/* Discovery History */}
            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Discovery History ({filteredRegistered.length})
              </div>
              {filteredRegistered.length === 0 ? (
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/70 p-2.5 text-[11px] leading-relaxed text-[var(--text-secondary)]">
                  Globe is blank. Upload and analyze a lunar image in{" "}
                  <Link href="/analysis" className="text-[var(--accent-primary)] underline">
                    Analysis Studio
                  </Link>{" "}
                  to automatically register it here.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {filteredRegistered.map((rec) => {
                    const isCurrent = rec.id === currentDiscoveryId;
                    const active = rec.id === selectedRecord?.id;
                    return (
                      <div
                        key={rec.id}
                        className={`rounded-lg border p-2 transition-colors ${
                          active
                            ? isCurrent
                              ? "border-cyan-400 bg-cyan-500/10"
                              : "border-amber-400 bg-amber-500/10"
                            : "border-[var(--border-subtle)] bg-[var(--bg-surface)]/75"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <button
                            type="button"
                            onClick={() => handleSelectAndFly(rec)}
                            className="flex flex-1 items-center gap-1.5 text-left font-medium text-[var(--text-primary)] truncate hover:text-cyan-300"
                          >
                            <span
                              className={`h-2 w-2 shrink-0 rounded-full ${
                                isCurrent ? "bg-cyan-400" : "bg-amber-400"
                              }`}
                            />
                            <span className="truncate">{rec.datasetName}</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => toggleDiscoveryVisibility(rec.id)}
                            title={rec.visible ? "Hide on globe" : "Show on globe"}
                            className="rounded p-1 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                          >
                            {rec.visible ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                          </button>
                        </div>
                        <div className="mt-0.5 font-mono-tech text-[10px] text-[var(--text-muted)]">
                          {formatLunarLonLat(rec.registration.centerLonDeg, rec.registration.centerLatDeg)}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Concise Unlocated Status (no manual buttons or fake placement) */}
            {unlocatedAnalyzed.length > 0 && (
              <div className="space-y-1 border-t border-[var(--border-subtle)] pt-2">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-300/90">
                  Could Not Geographically Locate ({unlocatedAnalyzed.length})
                </div>
                {unlocatedAnalyzed.slice(0, 3).map((u) => (
                  <div
                    key={u.datasetId}
                    className="rounded-md border border-amber-500/30 bg-amber-950/30 px-2 py-1.5 text-[10px] text-amber-200/90"
                  >
                    <div className="font-medium truncate">{u.name}</div>
                    <div className="text-[9px] text-amber-200/75">
                      Local analysis preserved; outside indexed lunar reference coverage.
                    </div>
                  </div>
                ))}
              </div>
            )}
          </aside>
        )}
      </div>

      {/* Bottom-Left: Selenographic Telemetry */}
      <div className="glass-hud pointer-events-none absolute bottom-4 left-4 z-20 flex flex-wrap items-center gap-3 rounded-lg px-3 py-1.5 font-mono-tech text-[11px] text-[var(--text-primary)]">
        <span className="text-cyan-300">IAU_2015:30100 · Discovery Globe</span>
        <span>{formatLunarLonLat(cameraReadout.lonDeg, cameraReadout.latDeg)}</span>
        {cameraReadout.altitudeM != null && (
          <span className="text-[var(--text-secondary)]">
            Alt {(cameraReadout.altitudeM / 1000).toFixed(1)} km
          </span>
        )}
        {inspectedCoord && (
          <span className="text-sky-300">
            Picked: {formatLunarLonLat(inspectedCoord.lonDeg, inspectedCoord.latDeg)}
          </span>
        )}
        <span className="text-[10px] text-[var(--text-muted)]" data-testid="discovery-base-source">
          Base: {baseSource}
        </span>
      </div>
    </div>
  );

  return (
    <AppShell
      title="Global Moon · Discovery Mode"
      subtitle="Automatic Lunar Spatial Registration & Discovery Atlas"
      noPadding
      topBarActions={
        <div className="flex items-center gap-2">
          <Link href="/moon">
            <Button size="xs" variant="ghost">
              Exploration Mode →
            </Button>
          </Link>
          <Link href="/explorer">
            <Button size="xs" variant="ghost">
              <Compass className="h-3.5 w-3.5" />
              Regional Explorer →
            </Button>
          </Link>
        </div>
      }
    >
      {content}
    </AppShell>
  );
}
