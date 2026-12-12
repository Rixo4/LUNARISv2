"use client";

import React from "react";
import { HelpCircle } from "lucide-react";
import { HazardClassBadge, MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import { formatLunarLonLat, formatNullableNumber, formatProjectedXY } from "@/lib/utilities/format";
import type { PointInspectionResponse } from "@/types/lunaris";

export function CellInspectorPanel({
  inspection,
  isPending,
}: {
  inspection?: PointInspectionResponse | null;
  isPending: boolean;
}) {
  if (isPending) {
    return (
      <PanelCard className="p-3 text-xs text-[var(--text-secondary)]">
        Querying authoritative raster evidence cell from backend...
      </PanelCard>
    );
  }
  if (!inspection) {
    return (
      <PanelCard className="p-3 text-xs text-[var(--text-secondary)]">
        Click on terrain outside boulder polygons to inspect exact backend hazard classification,
        evidence density, DEM slope, and unknown-reason codes.
      </PanelCard>
    );
  }

  const m = inspection.measurements;
  const lon = inspection.lunar_lon_lat_deg ? inspection.lunar_lon_lat_deg[0] : null;
  const lat = inspection.lunar_lon_lat_deg ? inspection.lunar_lon_lat_deg[1] : null;
  const px = inspection.projected_m ? inspection.projected_m[0] : null;
  const py = inspection.projected_m ? inspection.projected_m[1] : null;

  return (
    <PanelCard>
      <SectionHeader
        title={`Cell [${inspection.grid_cell.row}, ${inspection.grid_cell.col}]`}
        subtitle={`Focused layer: ${inspection.layer_id} (${inspection.artifact_version})`}
        action={<HazardClassBadge hazardClass={m.hazard_classification} />}
      />
      <div className="p-3">
        <MetricRow label="Lunar Coordinates" value={formatLunarLonLat(lon, lat)} />
        <MetricRow label="Projected Metres" value={formatProjectedXY(px, py)} />
        <MetricRow
          label={`Focused Value (${inspection.units || "code"})`}
          value={
            inspection.focused_value === null
              ? "Unavailable / NoData"
              : Array.isArray(inspection.focused_value)
                ? inspection.focused_value.join(", ")
                : String(inspection.focused_value)
          }
          muted={inspection.focused_value === null}
        />
        <MetricRow
          label="Boulder Density"
          value={formatNullableNumber(m.boulder_density_per_100m2, 2, "/100 m^2")}
          muted={m.boulder_density_per_100m2 === null}
        />
        <MetricRow
          label="Max Mapped Diameter"
          value={formatNullableNumber(m.max_mapped_diameter_m, 2, "m")}
          muted={m.max_mapped_diameter_m === null}
        />
        <MetricRow
          label="Rock Abundance"
          value={
            m.rock_abundance_fraction !== null
              ? `${(m.rock_abundance_fraction * 100).toFixed(2)}%`
              : "Unavailable"
          }
          muted={m.rock_abundance_fraction === null}
        />
        <MetricRow
          label="Mapped Clearance"
          value={formatNullableNumber(m.mapped_clearance_m, 2, "m")}
          muted={m.mapped_clearance_m === null}
        />
        <MetricRow label="DEM Elevation (2.0 m/px)" value={formatNullableNumber(m.elevation_m, 1, "m")} muted={m.elevation_m === null} />
        <MetricRow label="DEM Slope (2.0 m/px)" value={formatNullableNumber(m.slope_deg, 1, "deg")} muted={m.slope_deg === null} />
        <MetricRow label="Valid Coverage" value={m.coverage_valid ? "Observed (Valid)" : "Unobserved / Masked"} />

        {inspection.unknown_reason_flags.length > 0 && (
          <div className="mt-2.5 rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2 text-[11px]">
            <div className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
              <HelpCircle className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
              <span>Unknown Reason Codes</span>
            </div>
            <p className="mt-1 font-mono-tech text-[10px] text-[var(--text-secondary)]">
              {inspection.unknown_reason_flags.join(", ")}
            </p>
          </div>
        )}
        <p className="mt-2 text-[10px] text-[var(--text-secondary)]">{inspection.caveat}</p>
      </div>
    </PanelCard>
  );
}
