"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronRight, Crosshair, Eye, EyeOff, Info } from "lucide-react";
import { AvailabilityBadge, SectionHeader } from "@/components/ui/Primitives";
import type { BoulderDisplayFilters } from "@/stores/workspaceStore";
import type { VisualizationLayerDescriptor } from "@/types/lunaris";

const LAYER_GROUPS: Array<{
  id: string;
  label: string;
  layerIds: string[];
}> = [
  { id: "surface", label: "Surface & Terrain", layerIds: ["orthomosaic", "dem_elevation", "terrain_slope"] },
  {
    id: "obstacles",
    label: "Obstacles & Boulders",
    layerIds: ["boulder_polygons", "boulder_centroids", "physical_diameter", "boulder_density"],
  },
  {
    id: "hazards",
    label: "Dynamic Hazards",
    layerIds: ["hazard_classification", "rock_abundance", "obstacle_occupancy", "obstacle_clearance"],
  },
  {
    id: "uncertainty",
    label: "Scientific Uncertainty",
    layerIds: [
      "observation_coverage",
      "visibility_proxy",
      "detectability_status",
      "mission_compatibility",
      "unknown_reason_mask",
    ],
  },
  { id: "research", label: "Research Modules", layerIds: ["shadow_photometry", "population_model", "manual_review_overlay"] },
];

export function LayerManagerPanel({
  layers,
  enabledLayers,
  layerOpacities,
  activeInspectLayerId,
  boulderFilters,
  onToggleLayer,
  onSetOpacity,
  onSetInspectLayer,
  onUpdateBoulderFilters,
}: {
  layers: VisualizationLayerDescriptor[];
  enabledLayers: Record<string, boolean>;
  layerOpacities: Record<string, number>;
  activeInspectLayerId: string;
  boulderFilters: BoulderDisplayFilters;
  onToggleLayer: (layerId: string, enabled?: boolean) => void;
  onSetOpacity: (layerId: string, opacity: number) => void;
  onSetInspectLayer: (layerId: string) => void;
  onUpdateBoulderFilters: (patch: Partial<BoulderDisplayFilters>) => void;
}) {
  const [expandedLegend, setExpandedLegend] = useState<string | null>("hazard_classification");
  const layerMap = new Map(layers.map((l) => [l.layer_id, l]));

  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5">
        <p className="font-display text-[10px] font-semibold uppercase tracking-[0.05em] text-[var(--text-primary)]">
          Boulder Vector Filters
        </p>
        <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Min Conf</span>
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              placeholder="All"
              value={boulderFilters.minConfidence ?? ""}
              onChange={(e) =>
                onUpdateBoulderFilters({
                  minConfidence: e.target.value === "" ? null : Math.max(0, Math.min(1, Number(e.target.value))),
                })
              }
              className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Min Diam (m)</span>
            <input
              type="number"
              min={0}
              max={50}
              step={0.2}
              placeholder="All"
              value={boulderFilters.minDiameterM ?? ""}
              onChange={(e) =>
                onUpdateBoulderFilters({
                  minDiameterM: e.target.value === "" ? null : Math.max(0, Number(e.target.value)),
                })
              }
              className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono-tech text-xs"
            />
          </label>
        </div>
        <div className="mt-2 flex items-center justify-between gap-2 text-[11px]">
          <span className="text-[var(--text-secondary)]">Display Geometry:</span>
          <select
            aria-label="Vector geometry detail"
            value={boulderFilters.geometryMode}
            onChange={(e) =>
              onUpdateBoulderFilters({ geometryMode: e.target.value as "simplified" | "full" | "centroid" })
            }
            className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs"
          >
            <option value="simplified">Simplified (Fast)</option>
            <option value="full">Full Precision</option>
            <option value="centroid">Centroids Only</option>
          </select>
        </div>
      </div>

      {LAYER_GROUPS.map((grp) => {
        const grpLayers = grp.layerIds.map((id) => layerMap.get(id)).filter(Boolean) as VisualizationLayerDescriptor[];
        if (grpLayers.length === 0) return null;

        return (
          <div key={grp.id} className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
            <SectionHeader title={grp.label} subtitle={`${grpLayers.length} layer(s)`} />
            <div className="divide-y divide-[var(--border-subtle)]/50">
              {grpLayers.map((layer) => {
                const isVector = layer.layer_type === "vector";
                const checked = isVector
                  ? layer.layer_id === "boulder_polygons"
                    ? boulderFilters.showPolygons
                    : layer.layer_id === "boulder_centroids"
                      ? boulderFilters.showCentroids
                      : Boolean(enabledLayers[layer.layer_id])
                  : Boolean(enabledLayers[layer.layer_id]);
                const unavailable =
                  layer.availability_status === "MISSING_REQUIRED_DATA" ||
                  layer.availability_status === "NOT_AVAILABLE";
                const opacity = layerOpacities[layer.layer_id] ?? 0.65;
                const legendOpen = expandedLegend === layer.layer_id;

                return (
                  <div key={layer.layer_id} className="p-2 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={unavailable}
                            aria-label={`Toggle layer ${layer.title}`}
                            onClick={() => {
                              if (layer.layer_id === "boulder_polygons") {
                                onUpdateBoulderFilters({ showPolygons: !boulderFilters.showPolygons });
                              } else if (layer.layer_id === "boulder_centroids") {
                                onUpdateBoulderFilters({ showCentroids: !boulderFilters.showCentroids });
                              } else {
                                onToggleLayer(layer.layer_id);
                              }
                            }}
                            className="mt-0.5 text-[var(--accent-primary)] disabled:text-[var(--text-secondary)]"
                          >
                            {checked ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5 opacity-55" />}
                          </button>
                          <span className="truncate font-medium text-[var(--text-primary)]">{layer.title}</span>
                        </div>

                        <div className="mt-1 flex flex-wrap items-center gap-1.5 pl-5">
                          <AvailabilityBadge status={layer.availability_status} />
                          {layer.native_resolution_m !== null && (
                            <span className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
                              {layer.native_resolution_m} m/px
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-1">
                        {layer.layer_type === "scientific_raster" || layer.layer_type === "rendered_overlay" || layer.layer_type === "terrain_elevation" ? (
                          <button
                            type="button"
                            title="Inspect numeric values from this layer on click"
                            onClick={() => onSetInspectLayer(layer.layer_id)}
                            className={`rounded p-1 ${
                              activeInspectLayerId === layer.layer_id
                                ? "bg-[var(--accent-primary)]/20 text-[var(--accent-primary)]"
                                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                            }`}
                          >
                            <Crosshair className="h-3.5 w-3.5" />
                          </button>
                        ) : null}
                        <button
                          type="button"
                          title="Show layer legend & limitations"
                          onClick={() => setExpandedLegend(legendOpen ? null : layer.layer_id)}
                          className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        >
                          {legendOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                        </button>
                      </div>
                    </div>

                    {checked && !isVector && layer.layer_type !== "diagnostic" && (
                      <div className="mt-2 flex items-center gap-2 pl-5">
                        <span className="text-[10px] text-[var(--text-secondary)]">Opacity</span>
                        <input
                          type="range"
                          aria-label={`${layer.title} opacity`}
                          min={0}
                          max={1}
                          step={0.05}
                          value={opacity}
                          onChange={(e) => onSetOpacity(layer.layer_id, Number(e.target.value))}
                          className="h-1 flex-1 accent-[var(--accent-primary)]"
                        />
                        <span className="w-8 text-right font-mono-tech text-[10px]">{Math.round(opacity * 100)}%</span>
                      </div>
                    )}

                    {unavailable && layer.limitations.length > 0 && (
                      <p className="mt-1.5 flex items-start gap-1 pl-5 text-[10px] text-[#f2d27f]">
                        <Info className="mt-0.5 h-3 w-3 shrink-0" />
                        <span>{layer.limitations[0]}</span>
                      </p>
                    )}

                    {legendOpen && (
                      <div className="mt-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/65 p-2 text-[10px]">
                        <p className="font-mono-tech text-[var(--text-secondary)]">
                          Kind: {layer.raster_kind} | Units: {layer.units || "categorical"}
                        </p>
                        {Array.isArray(layer.legend?.entries) && (
                          <div className="mt-1.5 flex flex-col gap-1">
                            {layer.legend.entries.map((ent, idx) => (
                              <div key={idx} className="flex items-center gap-1.5">
                                <span
                                  className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm border border-white/20"
                                  style={{ backgroundColor: ent.color || "#6c757d" }}
                                />
                                <span className="font-mono-tech text-[var(--text-primary)]">{ent.label}</span>
                              </div>
                            ))}
                          </div>
                        )}
                        {layer.legend?.vmin !== undefined && layer.legend?.vmax !== undefined && (
                          <div className="mt-1.5 flex items-center justify-between font-mono-tech text-[var(--text-secondary)]">
                            <span>Min: {String(layer.legend.vmin)}</span>
                            <span>Max: {String(layer.legend.vmax)}</span>
                          </div>
                        )}
                        {layer.limitations.length > 0 && (
                          <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[var(--text-secondary)]">
                            {layer.limitations.map((lim, i) => (
                              <li key={i}>{lim}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
