"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ChevronDown,
  ChevronRight,
  Compass,
  Layers,
  MapPin,
  Maximize2,
  Minimize2,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Primitives";
import { ExplorationDynamicHost } from "@/components/viewer/ExplorationDynamicHost";
import type {
  ExplorationViewLayer,
  InspectedMoonLocation,
} from "@/components/viewer/ExplorationMoonViewer";
import {
  LUNAR_CRATERS,
  LUNAR_LANDING_SITES,
  LUNAR_MARIA,
  getRecommendedAltitudeM,
  type LunarLandmark,
} from "@/lib/lunar/landmarks";
import { SATELLITE_LAYERS, findHighResCoverageAt } from "@/lib/lunar/satelliteLayers";
import { TREK_SCIENTIFIC_LAYERS } from "@/lib/lunar/trekLayers";
import { formatLunarLonLat } from "@/lib/utilities/format";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export default function GlobalMoonPage() {
  const {
    cameraCommand,
    dispatchCameraCommand,
    cameraReadout,
    setCameraReadout,
  } = useWorkspaceStore();

  const [layerPopoverOpen, setLayerPopoverOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [explorationLayer, setExplorationLayer] = useState<ExplorationViewLayer>("photorealistic");
  const [showMaria, setShowMaria] = useState(true);
  const [showCraters, setShowCraters] = useState(true);
  const [showLandingSites, setShowLandingSites] = useState(true);
  const [sciEnabled, setSciEnabled] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(TREK_SCIENTIFIC_LAYERS.map((l) => [l.id, l.defaultEnabled]))
  );
  const [sciOpacities, setSciOpacities] = useState<Record<string, number>>(() =>
    Object.fromEntries(TREK_SCIENTIFIC_LAYERS.map((l) => [l.id, l.defaultOpacity]))
  );
  const [satEnabled, setSatEnabled] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(SATELLITE_LAYERS.map((l) => [l.id, l.defaultEnabled]))
  );
  const [satOpacities, setSatOpacities] = useState<Record<string, number>>(() =>
    Object.fromEntries(SATELLITE_LAYERS.map((l) => [l.id, l.defaultOpacity]))
  );
  const [autoHighResOnZoom, setAutoHighResOnZoom] = useState(true);
  const [showCoverageBounds, setShowCoverageBounds] = useState(true);
  const [inspectedLoc, setInspectedLoc] = useState<InspectedMoonLocation | null>(null);
  const [selectedLandmark, setSelectedLandmark] = useState<LunarLandmark | null>(null);
  const [destinationsOpen, setDestinationsOpen] = useState(true);
  const [flyToTarget, setFlyToTarget] = useState<{
    lonDeg: number;
    latDeg: number;
    altitudeM?: number;
    seq: number;
  } | null>(null);

  const handleSelectDestination = (lm: LunarLandmark) => {
    setSelectedLandmark(lm);
    setFlyToTarget({
      lonDeg: lm.lonDeg,
      latDeg: lm.latDeg,
      altitudeM: getRecommendedAltitudeM(lm),
      seq: Date.now(),
    });
  };

  const handleResetFullMoon = () => {
    setSelectedLandmark(null);
    setInspectedLoc(null);
    dispatchCameraCommand("reset");
  };

  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  const globeContent = (
    <div
      className={
        fullscreen
          ? "fixed inset-0 z-50 h-screen w-screen overflow-hidden bg-[#06090f]"
          : "relative h-full w-full overflow-hidden bg-[#06090f]"
      }
    >
      <ExplorationDynamicHost
        viewLayer={explorationLayer}
        cameraCommand={cameraCommand}
        flyToTarget={flyToTarget}
        selectedLandmarkId={selectedLandmark?.id ?? null}
        showCraters={showCraters}
        showMaria={showMaria}
        showLandingSites={showLandingSites}
        scientificLayersEnabled={sciEnabled}
        scientificLayerOpacities={sciOpacities}
        satelliteLayersEnabled={satEnabled}
        satelliteLayerOpacities={satOpacities}
        autoHighResOnZoom={autoHighResOnZoom}
        showCoverageBounds={showCoverageBounds}
        onCameraChange={setCameraReadout}
        onInspectLocation={setInspectedLoc}
        onSelectLandmark={handleSelectDestination}
        onSwitchToScientific={() => setExplorationLayer("scientific")}
        onSwitchToSatellite={() => setExplorationLayer("satellite")}
      />

      {/* Top-Left Layer Controls & Mode Link */}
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

        <div className="glass-hud hidden items-center rounded-md p-0.5 sm:inline-flex">
          <Link
            href="/moon/discovery"
            className="rounded-[3px] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            Discovery
          </Link>
          <span className="rounded-[3px] border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] font-medium text-[var(--text-primary)]">
            Exploration
          </span>
        </div>
      </div>

      {/* Top-Center: 3-Tab Exploration Selector */}
      <div
        role="tablist"
        aria-label="Exploration visualization views"
        className="glass-hud absolute top-4 left-1/2 z-20 flex -translate-x-1/2 items-center gap-1 rounded-md p-1 shadow-xl"
      >
          <button
            role="tab"
            aria-selected={explorationLayer === "photorealistic"}
            type="button"
            onClick={() => setExplorationLayer("photorealistic")}
            className={`rounded-[4px] px-3 py-1 text-xs font-medium transition-colors ${
              explorationLayer === "photorealistic"
                ? "bg-[var(--accent-primary)] font-semibold text-white shadow-[0_0_10px_rgba(59,130,246,0.3)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Photorealistic
          </button>
          <button
            role="tab"
            aria-selected={explorationLayer === "scientific"}
            type="button"
            onClick={() => setExplorationLayer("scientific")}
            className={`rounded-[4px] px-3 py-1 text-xs font-medium transition-colors ${
              explorationLayer === "scientific"
                ? "bg-[var(--accent-primary)] font-semibold text-white shadow-[0_0_10px_rgba(59,130,246,0.3)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Scientific
          </button>
          <button
            role="tab"
            aria-selected={explorationLayer === "satellite"}
            type="button"
            onClick={() => setExplorationLayer("satellite")}
            className={`rounded-[4px] px-3 py-1 text-xs font-medium transition-colors ${
              explorationLayer === "satellite"
                ? "bg-[var(--accent-primary)] font-semibold text-white shadow-[0_0_10px_rgba(59,130,246,0.3)]"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            Satellite
          </button>
        </div>

      {/* Collapsible right-side 3-col Destination Panel */}
      <div className="absolute top-16 right-4 z-20 flex flex-col items-end gap-2">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleResetFullMoon}
              className="glass-hud rounded-md px-2.5 py-1.5 text-[11px] font-medium text-[var(--accent-primary)] shadow-lg hover:bg-[var(--accent-primary)]/15"
            >
              Full Moon
            </button>
            <button
              type="button"
              onClick={() => setDestinationsOpen((v) => !v)}
              aria-expanded={destinationsOpen}
              className={`glass-hud flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-medium shadow-lg ${
                destinationsOpen
                  ? "border-[var(--accent-primary)]/50 bg-[var(--accent-primary)]/12 text-[var(--text-primary)]"
                  : "text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              <MapPin className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              <span>Destinations</span>
              {selectedLandmark && !destinationsOpen && (
                <span className="rounded-[3px] bg-sky-500/20 px-1.5 py-0.5 font-mono-tech text-[10px] text-sky-300">
                  {selectedLandmark.name}
                </span>
              )}
              {destinationsOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            </button>
          </div>

          {destinationsOpen && (
            <aside
              aria-label="Lunar destinations"
              className="glass-hud w-[320px] sm:w-[372px] max-h-[calc(100vh-11rem)] overflow-y-auto rounded-md p-3 shadow-2xl space-y-3 text-xs"
            >
              {selectedLandmark && (
                <div className="rounded-md border border-sky-400/40 border-l-2 border-l-[var(--accent-primary)] bg-sky-950/35 p-2.5 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-display text-xs font-semibold text-sky-200">
                      {selectedLandmark.name}
                    </span>
                    <span className="rounded-[3px] bg-sky-500/20 px-1.5 py-0.5 font-mono-tech text-[10px] text-sky-300">
                      {selectedLandmark.category === "landing_site"
                        ? "Historical Landing Site"
                        : selectedLandmark.category === "crater"
                          ? "Crater"
                          : "Lunar Landmark"}
                    </span>
                  </div>
                  <div className="text-[11px] text-[var(--text-secondary)]">{selectedLandmark.detail}</div>
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono-tech text-[10px] text-[var(--text-primary)]">
                    <span>{formatLunarLonLat(selectedLandmark.lonDeg, selectedLandmark.latDeg)}</span>
                    <span className="text-[var(--text-muted)]">
                      Target {(getRecommendedAltitudeM(selectedLandmark) / 1000).toFixed(0)} km
                    </span>
                  </div>
                  <div className="border-t border-sky-400/20 pt-1 font-mono-tech text-[10px] text-sky-300/90">
                    {explorationLayer === "photorealistic"
                      ? "Resolution: Cesium Moon 3D Tiles (Asset 2684829, Progressive LOD)"
                      : explorationLayer === "scientific"
                        ? "Resolution: NASA Moon Trek WMTS (WAC 303 ppd · LOLA/Kaguya 512 ppd)"
                        : (() => {
                            const nac = findHighResCoverageAt(
                              selectedLandmark.lonDeg,
                              selectedLandmark.latDeg,
                              satEnabled
                            );
                            return nac
                              ? `Resolution: ${nac.resolutionLabel} (${nac.source})`
                              : "Resolution: ~100 m/px LROC WAC (high-res NAC unavailable)";
                          })()}
                  </div>
                </div>
              )}

              {[
                { title: "Historical Landing Sites", items: LUNAR_LANDING_SITES, dotClass: "bg-cyan-400" },
                { title: "Craters", items: LUNAR_CRATERS, dotClass: "bg-amber-300" },
                { title: "Lunar Landmarks", items: LUNAR_MARIA, dotClass: "bg-violet-400" },
              ].map((group) => (
                <div key={group.title} className="space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    <span className={`h-1.5 w-1.5 rounded-full ${group.dotClass}`} />
                    <span>{group.title}</span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
                    {group.items.map((lm) => {
                      const active = selectedLandmark?.id === lm.id;
                      return (
                        <button
                          key={lm.id}
                          type="button"
                          onClick={() => handleSelectDestination(lm)}
                          title={`${lm.name} — ${lm.detail}`}
                          className={`truncate rounded-[4px] border px-2 py-1.5 text-left text-[11px] font-medium transition-colors ${
                            active
                              ? "border-sky-400 bg-sky-500/20 text-sky-100 ring-1 ring-sky-400/40"
                              : "border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 text-[var(--text-secondary)] hover:border-[var(--accent-primary)]/50 hover:text-[var(--text-primary)]"
                          }`}
                        >
                          {lm.name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </aside>
          )}
        </div>

      {/* Top-Right Camera & Fullscreen Controls */}
      <div className="glass-hud absolute top-4 right-4 z-20 flex items-center divide-x divide-[var(--border-subtle)] rounded-md p-0.5">
        <button
          type="button"
          onClick={() => dispatchCameraCommand("zoom_in")}
          className="inline-flex h-7 w-7 items-center justify-center rounded-l-[3px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          title="Zoom in"
        >
          <ZoomIn className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => dispatchCameraCommand("zoom_out")}
          className="inline-flex h-7 w-7 items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          title="Zoom out"
        >
          <ZoomOut className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={handleResetFullMoon}
          className="inline-flex h-7 w-7 items-center justify-center text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          title="Reset camera to full Moon"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => setFullscreen((v) => !v)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-r-[3px] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          title={fullscreen ? "Exit Fullscreen (Esc)" : "Fullscreen"}
        >
          {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* Collapsible Layers & Scientific Layer Manager Popover */}
      {layerPopoverOpen && (
        <div className="glass-hud absolute top-16 left-4 z-30 max-h-[75vh] w-80 overflow-y-auto rounded-md p-4 shadow-2xl space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-display font-semibold text-[var(--text-primary)]">
              {explorationLayer === "scientific"
                ? "NASA Moon Trek Scientific Layers"
                : explorationLayer === "satellite"
                  ? "LROC Satellite Imagery Layers"
                  : "Global Moon Layers"}
            </span>
            <button
              type="button"
              onClick={() => setLayerPopoverOpen(false)}
              className="text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Close
            </button>
          </div>

          {explorationLayer === "scientific" && (
            <div className="space-y-2.5 border-b border-[var(--border-subtle)] pb-3">
              {TREK_SCIENTIFIC_LAYERS.map((spec) => {
                const enabled = sciEnabled[spec.id] ?? spec.defaultEnabled;
                const opacity = sciOpacities[spec.id] ?? spec.defaultOpacity;
                return (
                  <div
                    key={spec.id}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 p-2.5 space-y-1.5"
                  >
                    <label className="flex items-start justify-between gap-2 cursor-pointer">
                      <div>
                        <div className="font-medium text-[var(--text-primary)]">{spec.name}</div>
                        <div className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                          {spec.instrument} · {spec.resolutionPpd} ppd ({spec.resolutionApproxM}) · {spec.coverage}
                        </div>
                      </div>
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={(e) => setSciEnabled((p) => ({ ...p, [spec.id]: e.target.checked }))}
                      />
                    </label>
                    {enabled && (
                      <>
                        <div className="flex items-center gap-2 text-[10px] text-[var(--text-secondary)]">
                          <span>Opacity</span>
                          <input
                            type="range"
                            min={0.1}
                            max={1}
                            step={0.05}
                            value={opacity}
                            onChange={(e) =>
                              setSciOpacities((p) => ({ ...p, [spec.id]: Number(e.target.value) }))
                            }
                            className="flex-1 accent-[var(--accent-primary)]"
                          />
                          <span className="font-mono-tech w-8 text-right">{Math.round(opacity * 100)}%</span>
                        </div>
                        <div className="space-y-0.5">
                          <div className="h-1.5 w-full rounded-full" style={{ background: spec.legendGradient }} />
                          <div className="flex justify-between font-mono-tech text-[10px] text-[var(--text-muted)]">
                            <span>{spec.minLabel}</span>
                            <span>{spec.maxLabel}</span>
                          </div>
                        </div>
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {explorationLayer === "satellite" && (
            <div className="space-y-2.5 border-b border-[var(--border-subtle)] pb-3">
              <div className="space-y-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 p-2 text-[11px] text-[var(--text-secondary)]">
                <label className="flex items-center justify-between gap-2 cursor-pointer">
                  <span>Auto High-Res NAC on Zoom (&lt;650 km)</span>
                  <input
                    type="checkbox"
                    checked={autoHighResOnZoom}
                    onChange={(e) => setAutoHighResOnZoom(e.target.checked)}
                  />
                </label>
                <label className="flex items-center justify-between gap-2 cursor-pointer">
                  <span>Show High-Res Coverage Boundaries</span>
                  <input
                    type="checkbox"
                    checked={showCoverageBounds}
                    onChange={(e) => setShowCoverageBounds(e.target.checked)}
                  />
                </label>
              </div>
              {SATELLITE_LAYERS.map((spec) => {
                const enabled = satEnabled[spec.id] ?? spec.defaultEnabled;
                const opacity = satOpacities[spec.id] ?? spec.defaultOpacity;
                const [w, s, e, n] = spec.bounds;
                return (
                  <div
                    key={spec.id}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 p-2.5 space-y-1.5"
                  >
                    <label className="flex items-start justify-between gap-2 cursor-pointer">
                      <div>
                        <div className="font-medium text-[var(--text-primary)]">{spec.name}</div>
                        <div className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                          {spec.resolutionLabel} · {spec.regionLabel}
                        </div>
                        <div className="text-[10px] text-[var(--text-muted)]">{spec.source}</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={(ev) => setSatEnabled((p) => ({ ...p, [spec.id]: ev.target.checked }))}
                      />
                    </label>
                    {enabled && (
                      <div className="flex items-center gap-2 text-[10px] text-[var(--text-secondary)]">
                        <span>Opacity</span>
                        <input
                          type="range"
                          min={0.1}
                          max={1}
                          step={0.05}
                          value={opacity}
                          onChange={(ev) =>
                            setSatOpacities((p) => ({ ...p, [spec.id]: Number(ev.target.value) }))
                          }
                          className="flex-1 accent-[var(--accent-primary)]"
                        />
                        <span className="font-mono-tech w-8 text-right">{Math.round(opacity * 100)}%</span>
                      </div>
                    )}
                    {spec.kind === "regional_nac" && (
                      <div className="flex items-center justify-between pt-0.5">
                        <span className="text-[10px] text-[var(--text-muted)]">{spec.observationNote}</span>
                        <button
                          type="button"
                          onClick={() => {
                            setFlyToTarget({
                              lonDeg: (w + e) / 2,
                              latDeg: (s + n) / 2,
                              altitudeM: spec.id === "nac_apollo17" ? 12_000 : 85_000,
                              seq: Date.now(),
                            });
                          }}
                          className="ml-2 shrink-0 rounded-[3px] bg-sky-500/20 px-2 py-0.5 font-mono-tech text-[10px] font-medium text-sky-300 hover:bg-sky-500/30"
                        >
                          Fly to
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          <div className="space-y-2 text-[var(--text-secondary)]">
            <label className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="inline-block h-2 w-2 rounded-full bg-[#9c8cff]" />
                Lunar Maria ({LUNAR_MARIA.length})
              </span>
              <input
                type="checkbox"
                checked={showMaria}
                onChange={(e) => setShowMaria(e.target.checked)}
              />
            </label>
            <label className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="inline-block h-2 w-2 rounded-full bg-[#f2d27f]" />
                Major Craters ({LUNAR_CRATERS.length})
              </span>
              <input
                type="checkbox"
                checked={showCraters}
                onChange={(e) => setShowCraters(e.target.checked)}
              />
            </label>
            <label className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="inline-block h-2 w-2 rounded-full bg-[#65d9f0]" />
                Historical Landing Sites ({LUNAR_LANDING_SITES.length})
              </span>
              <input
                type="checkbox"
                checked={showLandingSites}
                onChange={(e) => setShowLandingSites(e.target.checked)}
              />
            </label>
          </div>
        </div>
      )}

      {/* Inspected Location Card (Phase 4 Scientific / Exploration) */}
      {inspectedLoc && (
        <div className="glass-hud absolute bottom-4 right-4 z-20 w-80 rounded-md border-l-2 border-l-[var(--accent-primary)] p-3.5 text-xs shadow-xl space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-display font-semibold text-[var(--text-primary)]">
              Inspected Lunar Location
            </span>
            <button
              type="button"
              onClick={() => setInspectedLoc(null)}
              className="text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              Clear
            </button>
          </div>
          <div className="font-mono-tech text-[11px] text-[var(--accent-primary)]">
            {formatLunarLonLat(inspectedLoc.lonDeg, inspectedLoc.latDeg)}
          </div>
          {inspectedLoc.nearestLandmark && (
            <div className="text-[11px] text-[var(--text-secondary)]">
              Nearest: <strong className="text-[var(--text-primary)]">{inspectedLoc.nearestLandmark.name}</strong> (
              {inspectedLoc.nearestDistanceKm} km · {inspectedLoc.nearestLandmark.detail})
            </div>
          )}

          {explorationLayer === "satellite" && (
            <div className="space-y-2.5 border-b border-[var(--border-subtle)] pb-3">
              <div className="space-y-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 p-2 text-[11px] text-[var(--text-secondary)]">
                <label className="flex items-center justify-between gap-2 cursor-pointer">
                  <span>Auto High-Res NAC on Zoom (&lt;650 km)</span>
                  <input
                    type="checkbox"
                    checked={autoHighResOnZoom}
                    onChange={(e) => setAutoHighResOnZoom(e.target.checked)}
                  />
                </label>
                <label className="flex items-center justify-between gap-2 cursor-pointer">
                  <span>Show High-Res Coverage Boundaries</span>
                  <input
                    type="checkbox"
                    checked={showCoverageBounds}
                    onChange={(e) => setShowCoverageBounds(e.target.checked)}
                  />
                </label>
              </div>
              {SATELLITE_LAYERS.map((spec) => {
                const enabled = satEnabled[spec.id] ?? spec.defaultEnabled;
                const opacity = satOpacities[spec.id] ?? spec.defaultOpacity;
                const [w, s, e, n] = spec.bounds;
                return (
                  <div
                    key={spec.id}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)]/80 p-2.5 space-y-1.5"
                  >
                    <label className="flex items-start justify-between gap-2 cursor-pointer">
                      <div>
                        <div className="font-medium text-[var(--text-primary)]">{spec.name}</div>
                        <div className="font-mono-tech text-[10px] text-[var(--text-muted)]">
                          {spec.resolutionLabel} · {spec.regionLabel}
                        </div>
                        <div className="text-[10px] text-[var(--text-muted)]">{spec.source}</div>
                      </div>
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={(ev) => setSatEnabled((p) => ({ ...p, [spec.id]: ev.target.checked }))}
                      />
                    </label>
                    {enabled && (
                      <div className="flex items-center gap-2 text-[10px] text-[var(--text-secondary)]">
                        <span>Opacity</span>
                        <input
                          type="range"
                          min={0.1}
                          max={1}
                          step={0.05}
                          value={opacity}
                          onChange={(ev) =>
                            setSatOpacities((p) => ({ ...p, [spec.id]: Number(ev.target.value) }))
                          }
                          className="flex-1 accent-[var(--accent-primary)]"
                        />
                        <span className="font-mono-tech w-8 text-right">{Math.round(opacity * 100)}%</span>
                      </div>
                    )}
                    {spec.kind === "regional_nac" && (
                      <div className="flex items-center justify-between pt-0.5">
                        <span className="text-[10px] text-[var(--text-muted)]">{spec.observationNote}</span>
                        <button
                          type="button"
                          onClick={() => {
                            setFlyToTarget({
                              lonDeg: (w + e) / 2,
                              latDeg: (s + n) / 2,
                              altitudeM: spec.id === "nac_apollo17" ? 12_000 : 85_000,
                              seq: Date.now(),
                            });
                          }}
                          className="ml-2 shrink-0 rounded-[3px] bg-sky-500/20 px-2 py-0.5 font-mono-tech text-[10px] font-medium text-sky-300 hover:bg-sky-500/30"
                        >
                          Fly to
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          <div className="text-[10px] text-[var(--text-muted)]">
            Active WMTS: {TREK_SCIENTIFIC_LAYERS.filter((l) => sciEnabled[l.id]).map((l) => l.wmtsLayerId).join(", ") || "None"}
          </div>
          <div className="border-t border-[var(--border-subtle)] pt-1 text-[10px] text-[var(--status-amber-text)]">
            Visual WMTS tiles only — numerical elevation/slope is not derived from RGB pixels.
          </div>
        </div>
      )}

      {/* Bottom-Left Selenographic Telemetry */}
      <div className="glass-hud pointer-events-none absolute bottom-4 left-4 z-20 flex flex-wrap items-center gap-3 rounded-md px-3 py-1.5 font-mono-tech text-[11px] text-[var(--text-primary)]">
        <span className="text-[var(--accent-primary)]">IAU_2015:30100 · R = 1,737,400 m</span>
        <span>{formatLunarLonLat(cameraReadout.lonDeg, cameraReadout.latDeg)}</span>
        {cameraReadout.altitudeM != null && (
          <span className="text-[var(--text-secondary)]">
            Alt {(cameraReadout.altitudeM / 1000).toFixed(1)} km
          </span>
        )}
      </div>
    </div>
  );

  return (
    <AppShell
      title="Global Moon"
      subtitle="IAU_2015:30100 Spherical Lunar Globe"
      noPadding
      topBarActions={
        <Link href="/explorer">
          <Button size="xs" variant="ghost">
            <Compass className="h-3.5 w-3.5" />
            Regional Explorer →
          </Button>
        </Link>
      }
    >
      {globeContent}
    </AppShell>
  );
}
