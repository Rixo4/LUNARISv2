"use client";

import React, { useMemo, useState } from "react";
import { ArrowDownUp, ListFilter, Search } from "lucide-react";
import type { SpatialBoulderFeature } from "@/types/lunaris";
import {
  getBoulderAreaM2,
  getBoulderConfidence,
  getBoulderDiameterM,
} from "@/lib/hazards/boulderAnalytics";

export type CatalogueSortField = "size" | "area" | "confidence";

export interface BoulderCataloguePanelProps {
  boulders: SpatialBoulderFeature[];
  selectedBoulderId: string | null;
  highlightedBoulderIds: Set<string> | null;
  onSelectBoulder: (boulder: SpatialBoulderFeature) => void;
  onHoverBoulder: (boulderId: string | null) => void;
}

export function BoulderCataloguePanel({
  boulders,
  selectedBoulderId,
  highlightedBoulderIds,
  onSelectBoulder,
  onHoverBoulder,
}: BoulderCataloguePanelProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [sortField, setSortField] = useState<CatalogueSortField>("size");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [onlyHighlighted, setOnlyHighlighted] = useState(false);

  const filteredAndSorted = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = boulders.filter((feat) => {
      if (onlyHighlighted && highlightedBoulderIds && !highlightedBoulderIds.has(feat.properties.boulder_id)) {
        return false;
      }
      if (!q) return true;
      const idMatch = feat.properties.boulder_id.toLowerCase().includes(q);
      const flagMatch = (feat.properties.uncertainty_flags ?? []).some((f) =>
        f.toLowerCase().includes(q)
      );
      return idMatch || flagMatch;
    });

    list.sort((a, b) => {
      let va = 0;
      let vb = 0;
      if (sortField === "size") {
        va = getBoulderDiameterM(a) ?? -1;
        vb = getBoulderDiameterM(b) ?? -1;
      } else if (sortField === "area") {
        va = getBoulderAreaM2(a) ?? -1;
        vb = getBoulderAreaM2(b) ?? -1;
      } else {
        va = getBoulderConfidence(a) ?? -1;
        vb = getBoulderConfidence(b) ?? -1;
      }
      return sortDir === "desc" ? vb - va : va - vb;
    });

    return list;
  }, [boulders, searchQuery, sortField, sortDir, onlyHighlighted, highlightedBoulderIds]);

  return (
    <div className="flex min-h-0 flex-1 flex-col rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/85">
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border-subtle)]/70 px-3 py-2">
        <div className="flex items-center gap-1.5">
          <ListFilter className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span className="font-mono-tech text-[11px] font-semibold tracking-wider text-[var(--text-primary)] uppercase">
            Boulder Catalogue
          </span>
        </div>
        <span className="font-mono-tech text-[10px] text-[var(--text-muted)]">
          {filteredAndSorted.length} / {boulders.length}
        </span>
      </div>

      <div className="space-y-2 border-b border-[var(--border-subtle)]/50 p-2.5">
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search boulder ID..."
            aria-label="Search boulder catalogue"
            className="w-full rounded-[5px] border border-[var(--border-subtle)] bg-[var(--bg-well)] py-1.5 pr-2.5 pl-8 text-[11px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent-primary)]/60 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-1.5">
          <div className="inline-flex rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-0.5">
            {(
              [
                { id: "size", label: "Size" },
                { id: "area", label: "Area" },
                { id: "confidence", label: "Conf" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setSortField(opt.id)}
                className={`rounded-[3px] px-2 py-0.5 font-mono-tech text-[10px] font-medium transition-colors ${
                  sortField === opt.id
                    ? "bg-[var(--accent-primary)]/20 text-[var(--text-primary)]"
                    : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1">
            {highlightedBoulderIds && highlightedBoulderIds.size > 0 && (
              <button
                type="button"
                onClick={() => setOnlyHighlighted((prev) => !prev)}
                className={`rounded-[4px] border px-1.5 py-0.5 font-mono-tech text-[10px] transition-colors ${
                  onlyHighlighted
                    ? "border-emerald-400/50 bg-emerald-500/20 text-emerald-200"
                    : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                Bin only
              </button>
            )}
            <button
              type="button"
              onClick={() => setSortDir((d) => (d === "desc" ? "asc" : "desc"))}
              title={`Sort ${sortDir === "desc" ? "descending" : "ascending"}`}
              className="inline-flex items-center gap-1 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-0.5 font-mono-tech text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <ArrowDownUp className="h-3 w-3" />
              {sortDir.toUpperCase()}
            </button>
          </div>
        </div>
      </div>

      <div className="max-h-[340px] min-h-[200px] flex-1 divide-y divide-[var(--border-subtle)]/40 overflow-y-auto">
        {filteredAndSorted.length === 0 ? (
          <div className="px-3 py-6 text-center text-[11px] text-[var(--text-muted)]">
            No boulders match the current filter.
          </div>
        ) : (
          filteredAndSorted.map((feat) => {
            const bid = feat.properties.boulder_id;
            const isSelected = bid === selectedBoulderId;
            const isHighlighted = highlightedBoulderIds?.has(bid) ?? false;
            const dM = getBoulderDiameterM(feat);
            const aM2 = getBoulderAreaM2(feat);
            const conf = getBoulderConfidence(feat);

            return (
              <button
                key={bid}
                type="button"
                onClick={() => onSelectBoulder(feat)}
                onMouseEnter={() => onHoverBoulder(bid)}
                onMouseLeave={() => onHoverBoulder(null)}
                className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition-colors ${
                  isSelected
                    ? "bg-[var(--accent-primary)]/15"
                    : isHighlighted
                      ? "bg-emerald-500/10 hover:bg-emerald-500/15"
                      : "hover:bg-white/[0.04]"
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                        isSelected
                          ? "bg-cyan-400"
                          : isHighlighted
                            ? "bg-emerald-400"
                            : "bg-amber-300/80"
                      }`}
                    />
                    <span className="truncate font-mono-tech text-[11px] font-medium text-[var(--text-primary)]">
                      {bid}
                    </span>
                  </div>
                  <div className="mt-0.5 font-mono-tech text-[10px] text-[var(--text-muted)]">
                    Area: {aM2 !== null ? `${aM2.toFixed(2)} m²` : "—"}
                  </div>
                </div>

                <div className="shrink-0 text-right font-mono-tech">
                  <div className="text-[11px] font-semibold text-sky-300">
                    {dM !== null ? `${dM.toFixed(2)} m` : "—"}
                  </div>
                  <div className="text-[10px] text-violet-300/90">
                    {conf !== null ? `${(conf * 100).toFixed(0)}%` : "—"}
                  </div>
                </div>
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
