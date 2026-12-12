"use client";

import React, { useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Crosshair,
  Eye,
  EyeOff,
  Info,
  Layers,
  Maximize2,
  SlidersHorizontal,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AnalysisSettingsPanel } from "@/components/hazards/AnalysisSettingsPanel";
import { FeatureInspectionPanel } from "@/components/hazards/FeatureInspectionPanel";
import Regional2DCanvas from "@/components/viewer/Regional2DCanvas";
import { AvailabilityBadge, Button, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { FeatureInspectionBrief } from "@/lib/hazards/featureInspection";
import type { HazardIntelligenceSynthesis, OrganizedMapLayer } from "@/lib/hazards/hazardIntelligenceModel";
import type { ExperienceLevel } from "@/stores/workspaceStore";
import type {
  HazardConfigurationInput,
  HazardSummaryResponse,
  LandingOptimizationResult,
  RoverRouteResult,
  SpatialBoulderFeature,
  VisualizationLayerDescriptor,
} from "@/types/lunaris";

export function HazardMapExplorerView({
  analysisId,
  synthesis,
  experienceLevel,
  rawLayers,
  boulders,
  enabledLayers,
  layerOpacities,
  activeInspectLayerId,
  selectedBoulderId,
  hoveredBoulderId,
  showPolygons,
  showCentroids,
  landingResult,
  roverResult,
  inspectionBrief,
  inspectionLoading,
  hazardDraft,
  hazardSummary,
  recalcPending,
  recalcError,
  settingsOpen,
  onToggleSettingsOpen,
  onToggleLayer,
  onSetOpacity,
  onSetInspectLayer,
  onTogglePolygons,
  onToggleCentroids,
  onSelectBoulder,
  onSelectCell,
  onUpdateDraft,
  onResetDraft,
  onApplyDraft,
}: {
  analysisId: string | null;
  synthesis: HazardIntelligenceSynthesis;
  experienceLevel: ExperienceLevel;
  rawLayers: VisualizationLayerDescriptor[];
  boulders: SpatialBoulderFeature[];
  enabledLayers: Record<string, boolean>;
  layerOpacities: Record<string, number>;
  activeInspectLayerId: string;
  selectedBoulderId: string | null;
  hoveredBoulderId: string | null;
  showPolygons: boolean;
  showCentroids: boolean;
  landingResult?: LandingOptimizationResult | null;
  roverResult?: RoverRouteResult | null;
  inspectionBrief: FeatureInspectionBrief | null;
  inspectionLoading: boolean;
  hazardDraft: HazardConfigurationInput;
  hazardSummary?: HazardSummaryResponse;
  recalcPending: boolean;
  recalcError?: string | null;
  settingsOpen: boolean;
  onToggleSettingsOpen: () => void;
  onToggleLayer: (layerId: string) => void;
  onSetOpacity: (layerId: string, val: number) => void;
  onSetInspectLayer: (layerId: string) => void;
  onTogglePolygons: () => void;
  onToggleCentroids: () => void;
  onSelectBoulder: (id: string | null) => void;
  onSelectCell: (
    layerId: string,
    cell: { row: number; col: number; lonDeg: number | null; latDeg: number | null; pxX: number; pxY: number }
  ) => void;
  onUpdateDraft: (patch: Partial<HazardConfigurationInput>) => void;
  onResetDraft: () => void;
  onApplyDraft: (overrideCfg?: HazardConfigurationInput) => void;
}) {
  const [cameraCmd, setCameraCmd] = useState<{ kind: string; seq: number } | null>(null);
  const [expandedLayerMeta, setExpandedLayerMeta] = useState<string | null>("hazard_classification");
  const [activeGroupId, setActiveGroupId] = useState<string>("all");
  const isProfessional = experienceLevel === "professional";
  const isGuided = experienceLevel === "guided";

  const visibleGroups =
    activeGroupId === "all"
      ? synthesis.layerGroups
      : synthesis.layerGroups.filter((g) => g.id === activeGroupId);

  const isLayerChecked = (layer: OrganizedMapLayer): boolean => {
    if (layer.layerId === "boulder_polygons") return showPolygons;
    if (layer.layerId === "boulder_centroids") return showCentroids;
    return Boolean(enabledLayers[layer.layerId]);
  };

  const handleLayerToggleClick = (layer: OrganizedMapLayer) => {
    if (!layer.available) return;
    if (layer.layerId === "boulder_polygons") {
      onTogglePolygons();
    } else if (layer.layerId === "boulder_centroids") {
      onToggleCentroids();
    } else {
      onToggleLayer(layer.layerId);
    }
  };

  const inspectableLayerId =
    rawLayers.some((l) => l.layer_id === activeInspectLayerId && l.layer_type !== "vector")
      ? activeInspectLayerId
      : "hazard_classification";

  return (
    <div className="space-y-4">
      {isGuided && (
        <div className="rounded-md border border-[var(--accent-primary)]/35 bg-[var(--accent-primary)]/8 px-3.5 py-2.5 text-xs text-[var(--text-secondary)]">
          <strong className="text-[var(--text-primary)]">Guided Map Tip:</strong> Use the organized layer groups on
          the right to inspect terrain slopes, AI boulder densities, or unclassified gaps. Click any boulder outline or
          terrain cell on the map to read its plain-language scientific inspection card.
        </div>
      )}

      {/* Map-prominent 12-column grid */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left/Center: Prominent Map Canvas */}
        <div className="space-y-4 lg:col-span-8">
          <div className="flex flex-col overflow-hidden rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-3.5 py-2">
              <div>
                <div className="font-display text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                  Interactive Hazard Map Explorer
                </div>
                <div className="font-mono-tech text-[11px] text-[var(--text-secondary)]">
                  Version h{hazardSummary?.hazard_version ?? 1} · Inspecting{" "}
                  <span className="text-[var(--accent-primary)]">{inspectableLayerId}</span> · Click feature or cell
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="font-mono-tech hidden items-center gap-2.5 text-[11px] xl:flex">
                  <span className="text-[var(--hazard-low)]">● Low</span>
                  <span className="text-[var(--hazard-caution)]">▲ Caution</span>
                  <span className="text-[var(--hazard-high)]">◆ High</span>
                  <span className="text-[var(--hazard-unknown)]">? Unknown</span>
                </div>

                <Button
                  size="xs"
                  variant={settingsOpen ? "primary" : "secondary"}
                  onClick={onToggleSettingsOpen}
                >
                  <SlidersHorizontal className="h-3 w-3" />
                  Analysis Settings
                </Button>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => setCameraCmd({ kind: "zoom_in", seq: Date.now() })}
                    className="inline-flex h-7 w-7 items-center justify-center rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    title="Zoom in"
                    aria-label="Zoom in"
                  >
                    <ZoomIn className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setCameraCmd({ kind: "zoom_out", seq: Date.now() })}
                    className="inline-flex h-7 w-7 items-center justify-center rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    title="Zoom out"
                    aria-label="Zoom out"
                  >
                    <ZoomOut className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setCameraCmd({ kind: "fit_analysis", seq: Date.now() })}
                    className="inline-flex h-7 items-center gap-1 rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 text-[11px] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    title="Fit to viewport"
                  >
                    <Maximize2 className="h-3 w-3" />
                    Fit
                  </button>
                </div>
              </div>
            </div>

            <div className="relative h-[520px] w-full bg-[#05070b] lg:h-[640px]">
              <Regional2DCanvas
                analysisId={analysisId}
                layers={rawLayers}
                enabledLayers={{ orthomosaic: true, ...enabledLayers }}
                layerOpacities={{ ...layerOpacities, hazard_classification: layerOpacities.hazard_classification ?? 0.65 }}
                boulders={boulders}
                selectedBoulderId={selectedBoulderId}
                hoveredBoulderId={hoveredBoulderId}
                showPolygons={showPolygons}
                showCentroids={showCentroids}
                activeInspectLayerId={inspectableLayerId}
                cameraCommand={cameraCmd}
                landingResult={enabledLayers.candidate_landing_zones ? landingResult : null}
                roverResult={enabledLayers.rover_route_corridors ? roverResult : null}
                onSelectBoulder={onSelectBoulder}
                onSelectCell={(c) => onSelectCell(inspectableLayerId, c)}
              />
            </div>
          </div>

          {/* Feature Inspection Directly Below Map */}
          <FeatureInspectionPanel
            brief={inspectionBrief}
            isLoading={inspectionLoading}
            isProfessional={isProfessional}
          />
        </div>

        {/* Right Side Panel: Organized 5-Group Layers + Analysis Settings Disclosure */}
        <div className="space-y-4 lg:col-span-4">
          {settingsOpen && (
            <AnalysisSettingsPanel
              draft={hazardDraft}
              summary={hazardSummary}
              gsdMPerPx={synthesis.stats.gsdMPerPx}
              g1Passed={synthesis.stats.g1Passed}
              isPending={recalcPending}
              error={recalcError}
              onUpdateDraft={onUpdateDraft}
              onReset={onResetDraft}
              onApply={onApplyDraft}
            />
          )}

          <PanelCard>
            <SectionHeader
              title="Map Layer Groups"
              subtitle="Source, resolution, units, legend & limits per layer"
              action={<Layers className="h-4 w-4 text-[var(--accent-primary)]" />}
            />
            <div className="space-y-2.5 p-3 text-xs">
              {/* Group Filter Strip */}
              <div className="flex flex-wrap gap-1">
                {[
                  { id: "all", label: "All (5)" },
                  { id: "terrain", label: "Terrain" },
                  { id: "boulders", label: "Boulders" },
                  { id: "hazards", label: "Hazards" },
                  { id: "evidence", label: "Evidence" },
                  { id: "mission", label: "Mission" },
                ].map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => setActiveGroupId(g.id)}
                    className={`rounded-[3px] border px-2 py-0.5 text-[10px] font-medium transition-colors ${
                      activeGroupId === g.id
                        ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/14 text-[var(--text-primary)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {g.label}
                  </button>
                ))}
              </div>

              <div className="max-h-[680px] space-y-3 overflow-y-auto pr-1">
                {visibleGroups.map((grp) => (
                  <div
                    key={grp.id}
                    className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)]"
                  >
                    <div className="border-b border-[var(--border-subtle)] px-2.5 py-1.5">
                      <div className="font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                        {grp.label}
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">{grp.description}</div>
                    </div>

                    <div className="divide-y divide-[var(--border-subtle)]/60">
                      {grp.layers.map((layer) => {
                        const checked = isLayerChecked(layer);
                        const metaOpen = expandedLayerMeta === layer.layerId;
                        const canInspectRaster =
                          layer.available && layer.kind === "backend_raster";
                        const inspectSelected = inspectableLayerId === layer.layerId;
                        const opacity = layerOpacities[layer.layerId] ?? 0.65;

                        return (
                          <div key={layer.layerId} className="p-2 text-[11px]">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center gap-1.5">
                                  <button
                                    type="button"
                                    disabled={!layer.available}
                                    aria-label={`Toggle ${layer.title}`}
                                    onClick={() => handleLayerToggleClick(layer)}
                                    className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-[3px] border ${
                                      !layer.available
                                        ? "cursor-not-allowed border-[var(--border-subtle)] text-[var(--text-muted)] opacity-45"
                                        : checked
                                          ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/18 text-[var(--accent-primary)]"
                                          : "border-[var(--border-subtle)] text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
                                    }`}
                                  >
                                    {checked ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
                                  </button>
                                  <span
                                    className={`truncate font-medium ${
                                      layer.available ? "text-[var(--text-primary)]" : "text-[var(--text-muted)]"
                                    }`}
                                    title={layer.title}
                                  >
                                    {layer.title}
                                  </span>
                                </div>
                                <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono-tech text-[10px] text-[var(--text-muted)]">
                                  <span>{layer.resolutionText}</span>
                                  <span>·</span>
                                  <span>{layer.units}</span>
                                </div>
                              </div>

                              <div className="flex shrink-0 items-center gap-1">
                                {canInspectRaster && (
                                  <button
                                    type="button"
                                    onClick={() => onSetInspectLayer(layer.layerId)}
                                    title="Focus cell inspection on this layer"
                                    className={`inline-flex h-5 items-center gap-0.5 rounded-[3px] border px-1.5 text-[10px] ${
                                      inspectSelected
                                        ? "border-[var(--accent-primary)] bg-[var(--accent-primary)]/15 text-[var(--accent-primary)]"
                                        : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
                                    }`}
                                  >
                                    <Crosshair className="h-2.5 w-2.5" />
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => setExpandedLayerMeta(metaOpen ? null : layer.layerId)}
                                  aria-label={`Layer metadata for ${layer.title}`}
                                  className="inline-flex h-5 items-center gap-0.5 rounded-[3px] border border-[var(--border-subtle)] px-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                                >
                                  <Info className="h-3 w-3" />
                                  {metaOpen ? (
                                    <ChevronDown className="h-3 w-3" />
                                  ) : (
                                    <ChevronRight className="h-3 w-3" />
                                  )}
                                </button>
                              </div>
                            </div>

                            {layer.available && layer.kind === "backend_raster" && checked && isProfessional && (
                              <div className="mt-1.5 flex items-center gap-2 pl-6 text-[10px] text-[var(--text-muted)]">
                                <span>Opacity</span>
                                <input
                                  type="range"
                                  aria-label={`${layer.title} opacity`}
                                  min={0.1}
                                  max={1}
                                  step={0.05}
                                  value={opacity}
                                  onChange={(e) => onSetOpacity(layer.layerId, Number(e.target.value))}
                                  className="h-1 flex-1 accent-[var(--accent-primary)]"
                                />
                                <span className="font-mono-tech w-8 text-right">{Math.round(opacity * 100)}%</span>
                              </div>
                            )}

                            {!layer.available && (
                              <div className="mt-1 pl-6 text-[10px] text-[var(--status-amber-text)]">
                                Unavailable ({layer.availabilityReason}): {layer.limitations[0]}
                              </div>
                            )}

                            {metaOpen && (
                              <div className="mt-2 space-y-1 rounded-[3px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2 text-[10px] text-[var(--text-secondary)]">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-[var(--text-primary)]">Source & Legend</span>
                                  <AvailabilityBadge
                                    status={layer.available ? layer.descriptor?.availability_status ?? "AVAILABLE" : "MISSING_REQUIRED_DATA"}
                                  />
                                </div>
                                <div>
                                  <strong className="text-[var(--text-primary)]">Source:</strong> {layer.source}
                                </div>
                                <div>
                                  <strong className="text-[var(--text-primary)]">Legend:</strong> {layer.legendSummary}
                                </div>
                                <div>
                                  <strong className="text-[var(--text-primary)]">Limitations:</strong>{" "}
                                  {layer.limitations.join(" ")}
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </PanelCard>
        </div>
      </div>
    </div>
  );
}
