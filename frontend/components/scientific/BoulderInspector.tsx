"use client";

import React from "react";
import { AlertTriangle, ShieldAlert } from "lucide-react";
import { MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import {
  formatHeightHonest,
  formatLunarLonLat,
  formatNullableNumber,
  shortHash,
} from "@/lib/utilities/format";
import type { BoulderDetailResponse } from "@/types/lunaris";

export function BoulderInspector({
  detail,
  isLoading,
}: {
  detail?: BoulderDetailResponse;
  isLoading: boolean;
}) {
  if (isLoading) {
    return (
      <PanelCard className="p-3 text-xs text-[var(--text-secondary)]">
        Loading authoritative physical boulder measurements...
      </PanelCard>
    );
  }
  if (!detail || !detail.record) {
    return (
      <PanelCard className="p-3 text-xs text-[var(--text-secondary)]">
        Click any mapped boulder polygon on the lunar viewport to inspect physical measurements,
        coordinates, and confidence provenance.
      </PanelCard>
    );
  }

  const r = detail.record;
  const lon = r.lunar_lon_lat_deg ? r.lunar_lon_lat_deg[0] : null;
  const lat = r.lunar_lon_lat_deg ? r.lunar_lon_lat_deg[1] : null;

  return (
    <PanelCard>
      <SectionHeader
        title={`Boulder ${r.boulder_id}`}
        subtitle={`${detail.revision_id} • AI Candidate (Not Independent GT)`}
      />
      <div className="p-3">
        <MetricRow
          label="Equiv. Circular Diameter"
          value={formatNullableNumber(r.equivalent_diameter_m, 2, "m")}
        />
        <MetricRow label="Max Feret Diameter" value={formatNullableNumber(r.feret_max_m, 2, "m")} />
        <MetricRow label="Horizontal Area" value={formatNullableNumber(r.area_m2, 2, "m^2")} />
        <MetricRow label="Perimeter" value={formatNullableNumber(r.perimeter_m, 2, "m")} />
        <MetricRow
          label="Vertical Height (Photometry)"
          value={formatHeightHonest(r.height_m)}
          muted={r.height_m === null}
        />
        <MetricRow label="Lunar Coords (IAU_2015)" value={formatLunarLonLat(lon, lat)} />
        <MetricRow
          label="Raw Detection Confidence"
          value={
            r.confidence_raw !== null
              ? `${(r.confidence_raw * 100).toFixed(1)}% (detector score != safety)`
              : "N/A (Human Added)"
          }
        />
        <MetricRow
          label="Calibrated Confidence"
          value={
            r.confidence_calibrated !== null
              ? `${(r.confidence_calibrated * 100).toFixed(1)}%`
              : "Not applicable for profile"
          }
          muted={r.confidence_calibrated === null}
        />
        <MetricRow label="DEM Elevation (2.0 m/px ref)" value={formatNullableNumber(r.dem_elevation_m, 1, "m")} />
        <MetricRow label="DEM Slope (2.0 m/px ref)" value={formatNullableNumber(r.dem_slope_deg, 1, "deg")} />
        <MetricRow label="Model / Profile" value={`${r.model_id} (${r.profile_id})`} />
        <MetricRow label="Checkpoint SHA" value={shortHash(r.checkpoint_sha256, 12)} />

        {r.uncertainty_flags.length > 0 && (
          <div className="mt-2.5 rounded border border-[#e9c46a]/45 bg-[#e9c46a]/10 p-2 text-[11px] text-[#f2d27f]">
            <div className="flex items-center gap-1.5 font-semibold">
              <AlertTriangle className="h-3.5 w-3.5" />
              <span>Measurement Quality Flags</span>
            </div>
            <p className="mt-1 font-mono-tech text-[10px]">{r.uncertainty_flags.join(", ")}</p>
          </div>
        )}

        <div className="mt-2 flex items-start gap-1.5 text-[10px] text-[var(--text-secondary)]">
          <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0 text-[var(--accent-secondary)]" />
          <span>{r.detectability_note || "Detection confidence measures boulder match likelihood, never landing safety."}</span>
        </div>
      </div>
    </PanelCard>
  );
}
