"use client";

import React, { useMemo, useState } from "react";
import { ArrowDownUp, Search, ShieldAlert } from "lucide-react";
import { PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { SpatialBoulderFeature } from "@/types/lunaris";

type SortField = "feret_max_m" | "equivalent_diameter_m" | "confidence_raw" | "boulder_id";
type SizeBand = "all" | "sub3" | "band3_5" | "over5";

export function BoulderCatalogueTable({
  boulders,
  selectedBoulderId,
  hoveredBoulderId,
  onSelectBoulder,
  onHoverBoulder,
  onStartReview,
}: {
  boulders: SpatialBoulderFeature[];
  selectedBoulderId: string | null;
  hoveredBoulderId: string | null;
  onSelectBoulder: (boulderId: string) => void;
  onHoverBoulder: (boulderId: string | null) => void;
  onStartReview?: (boulderId: string) => void;
}) {
  const [searchTerm, setSearchTerm] = useState("");
  const [sizeBand, setSizeBand] = useState<SizeBand>("all");
  const [sortField, setSortField] = useState<SortField>("feret_max_m");
  const [sortAsc, setSortAsc] = useState(false);

  const filteredAndSorted = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    const list = boulders.filter((f) => {
      const p = f.properties;
      if (q && !p.boulder_id.toLowerCase().includes(q)) return false;
      const d = p.feret_max_m ?? p.equivalent_diameter_m ?? 0;
      if (sizeBand === "sub3" && d >= 3.0) return false;
      if (sizeBand === "band3_5" && (d < 3.0 || d > 5.0)) return false;
      if (sizeBand === "over5" && d <= 5.0) return false;
      return true;
    });

    list.sort((a, b) => {
      const pa = a.properties;
      const pb = b.properties;
      let cmp = 0;
      if (sortField === "boulder_id") {
        cmp = pa.boulder_id.localeCompare(pb.boulder_id);
      } else {
        const va = Number(pa[sortField] ?? -1);
        const vb = Number(pb[sortField] ?? -1);
        cmp = va - vb;
      }
      return sortAsc ? cmp : -cmp;
    });
    return list;
  }, [boulders, searchTerm, sizeBand, sortField, sortAsc]);

  const toggleSort = (field: SortField) => {
    if (sortField === field) {
      setSortAsc((v) => !v);
    } else {
      setSortField(field);
      setSortAsc(field === "boulder_id");
    }
  };

  return (
    <PanelCard>
      <SectionHeader
        title={`Mapped Candidates (${filteredAndSorted.length}/${boulders.length})`}
        subtitle="AI predictions sorted cleanly; syncs across Globe, 2D & 3D Terrain"
      />

      <div className="space-y-2 border-b border-[var(--border-subtle)] p-2.5 text-[11px]">
        <div className="flex items-center gap-1.5">
          <div className="relative min-w-0 flex-1">
            <Search className="pointer-events-none absolute left-2 top-1.5 h-3.5 w-3.5 text-[var(--text-secondary)]" />
            <input
              type="search"
              aria-label="Filter boulder catalogue by ID"
              placeholder="Search boulder ID..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] py-1 pl-7 pr-2 font-mono-tech text-[11px] text-[var(--text-primary)]"
            />
          </div>
          <select
            aria-label="Filter by physical size band"
            value={sizeBand}
            onChange={(e) => setSizeBand(e.target.value as SizeBand)}
            className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] text-[var(--text-primary)]"
          >
            <option value="all">All Sizes</option>
            <option value="sub3">&lt; 3.0 m</option>
            <option value="band3_5">3.0 – 5.0 m</option>
            <option value="over5">&gt; 5.0 m</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-1 font-mono-tech text-[10px]">
          <span className="text-[var(--text-secondary)]">Sort:</span>
          {(
            [
              ["feret_max_m", "Feret"],
              ["equivalent_diameter_m", "Equiv"],
              ["confidence_raw", "Conf"],
              ["boulder_id", "ID"],
            ] as const
          ).map(([field, label]) => (
            <button
              key={field}
              type="button"
              onClick={() => toggleSort(field)}
              className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 transition-colors ${
                sortField === field
                  ? "bg-[var(--accent-primary)]/18 text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
              }`}
            >
              <span>{label}</span>
              {sortField === field && <ArrowDownUp className="h-2.5 w-2.5" />}
            </button>
          ))}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="p-3 text-xs text-[var(--text-secondary)]">
          No mapped boulders match the active filters.
        </div>
      ) : (
        <div className="max-h-60 overflow-y-auto">
          <table className="w-full border-collapse text-left text-[11px]">
            <thead className="sticky top-0 bg-[var(--bg-elevated)] font-mono-tech text-[10px] text-[var(--text-secondary)]">
              <tr>
                <th className="px-2.5 py-1.5">Candidate</th>
                <th className="px-2 py-1.5 text-right">Feret (m)</th>
                <th className="px-2 py-1.5 text-right">Conf</th>
                <th className="px-2 py-1.5 text-right">Height</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]/40 font-mono-tech">
              {filteredAndSorted.slice(0, 120).map((f) => {
                const p = f.properties;
                const isSel = p.boulder_id === selectedBoulderId;
                const isHov = p.boulder_id === hoveredBoulderId;
                return (
                  <tr
                    key={p.boulder_id}
                    onMouseEnter={() => onHoverBoulder(p.boulder_id)}
                    onMouseLeave={() => onHoverBoulder(null)}
                    className={`transition-colors ${
                      isSel
                        ? "bg-[var(--accent-primary)]/18 text-[var(--accent-primary)]"
                        : isHov
                          ? "bg-[var(--bg-elevated)]"
                          : "hover:bg-[var(--bg-elevated)]/70"
                    }`}
                  >
                    <td className="px-2.5 py-1.5">
                      <button
                        type="button"
                        onClick={() => onSelectBoulder(p.boulder_id)}
                        className="text-left font-medium hover:underline"
                      >
                        {p.boulder_id}
                      </button>
                      {onStartReview && isSel && (
                        <button
                          type="button"
                          onClick={() => onStartReview(p.boulder_id)}
                          className="ml-1.5 rounded border border-[var(--border-subtle)] px-1 text-[9px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        >
                          Review
                        </button>
                      )}
                    </td>
                    <td className="px-2 py-1.5 text-right tabular-nums">
                      {p.feret_max_m !== null && p.feret_max_m !== undefined
                        ? p.feret_max_m.toFixed(2)
                        : "—"}
                    </td>
                    <td className="px-2 py-1.5 text-right tabular-nums text-[var(--text-secondary)]">
                      {p.confidence_raw !== null && p.confidence_raw !== undefined
                        ? `${(p.confidence_raw * 100).toFixed(0)}%`
                        : "Manual"}
                    </td>
                    {(() => {
                      const hasHeight = p.height_m !== null && p.height_m !== undefined;
                      const uncHalf =
                        hasHeight &&
                        typeof p.height_lower_m === "number" &&
                        typeof p.height_upper_m === "number"
                          ? (p.height_upper_m - p.height_lower_m) * 0.5
                          : null;
                      const methodLabel =
                        p.height_method === "TERRAIN_CORRECTED_CONDITIONAL"
                          ? "Shadow + Slope DEM"
                          : p.height_method === "FLAT_TERRAIN_CONDITIONAL"
                            ? "Shadow Photometry"
                            : p.height_method ?? "Photometry";
                      const reasonTooltip = hasHeight
                        ? `${methodLabel}${uncHalf !== null ? ` (±${uncHalf.toFixed(2)} m)` : ""}${
                            typeof p.shadow_length_m === "number"
                              ? ` · Shadow ${p.shadow_length_m.toFixed(2)} m`
                              : ""
                          }${
                            typeof p.solar_elevation_deg === "number"
                              ? ` · Sun elev ${p.solar_elevation_deg.toFixed(1)}°`
                              : ""
                          }`
                        : p.height_rejection_reason === "SOLAR_GEOMETRY_UNAVAILABLE" ||
                            p.shadow_association_status === "SOLAR_GEOMETRY_UNAVAILABLE"
                          ? "Unavailable: Verified solar incidence/azimuth metadata is missing for this observation."
                          : p.shadow_association_status === "SHADOW_NOT_FOUND"
                            ? "Unavailable: No unambiguous cast shadow detected along the anti-solar vector."
                            : p.shadow_association_status === "MULTIPLE_CANDIDATES"
                              ? "Unavailable: Multiple overlapping shadow candidates along anti-solar vector."
                              : p.shadow_association_status === "SHADOW_CLIPPED"
                                ? "Unavailable: Associated cast shadow is clipped at image boundary."
                                : p.height_rejection_reason
                                  ? `Unavailable: ${p.height_rejection_reason.replaceAll("_", " ").toLowerCase()}.`
                                  : "Unavailable: Insufficient solar/shadow or resolving DEM evidence.";
                      return (
                        <td
                          className={`px-2 py-1.5 text-right tabular-nums ${
                            hasHeight ? "text-emerald-300" : "text-[var(--text-muted)]"
                          }`}
                          title={reasonTooltip}
                        >
                          {hasHeight ? (
                            <div className="flex flex-col items-end leading-tight">
                              <span>
                                {p.height_m!.toFixed(2)} m
                                {uncHalf !== null ? (
                                  <span className="ml-1 text-[9px] text-[var(--text-secondary)]">
                                    ±{uncHalf.toFixed(2)}
                                  </span>
                                ) : null}
                              </span>
                              <span className="text-[9px] text-[var(--text-muted)]">
                                {methodLabel}
                              </span>
                            </div>
                          ) : (
                            <span className="cursor-help underline decoration-dotted underline-offset-2">
                              Unavailable
                            </span>
                          )}
                        </td>
                      );
                    })()}
                  </tr>
                );
              })}
            </tbody>
          </table>
          {filteredAndSorted.length > 120 && (
            <div className="flex items-center gap-1.5 border-t border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-[10px] text-[var(--text-secondary)]">
              <ShieldAlert className="h-3 w-3 shrink-0 text-[var(--accent-primary)]" />
              Showing first 120 of {filteredAndSorted.length} candidates; use search or size filter to narrow.
            </div>
          )}
        </div>
      )}
    </PanelCard>
  );
}
