"use client";

import React from "react";
import { BarChart3, X } from "lucide-react";
import type { HistogramBin } from "@/lib/hazards/boulderAnalytics";

interface SingleHistogramCardProps {
  title: string;
  subtitle: string;
  bins: HistogramBin[];
  accentColor: string;
  activeBinId: string | null;
  onSelectBin: (bin: HistogramBin) => void;
}

function SingleHistogramCard({
  title,
  subtitle,
  bins,
  accentColor,
  activeBinId,
  onSelectBin,
}: SingleHistogramCardProps) {
  const maxCount = Math.max(1, ...bins.map((b) => b.count));

  return (
    <div className="flex flex-col rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-elevated)]/75 p-2.5">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-[var(--text-primary)] uppercase">
            <BarChart3 className="h-3 w-3 shrink-0" style={{ color: accentColor }} />
            <span className="truncate">{title}</span>
          </div>
          <p className="truncate text-[10px] text-[var(--text-muted)]">{subtitle}</p>
        </div>
      </div>

      <div
        className="flex h-[84px] items-end gap-1.5 pt-2"
        role="group"
        aria-label={title}
      >
        {bins.map((bin) => {
          const pct = bin.count > 0 ? Math.max(10, Math.round((bin.count / maxCount) * 100)) : 3;
          const isActive = activeBinId === bin.id;
          const isDisabled = bin.count === 0;
          return (
            <button
              key={bin.id}
              type="button"
              disabled={isDisabled}
              title={`${bin.rangeLabel}: ${bin.count} boulder${bin.count === 1 ? "" : "s"}`}
              aria-pressed={isActive}
              onClick={() => onSelectBin(bin)}
              className={`group flex h-full flex-1 flex-col items-center justify-end gap-1 rounded-[4px] px-0.5 transition-all ${
                isDisabled
                  ? "cursor-default opacity-35"
                  : "cursor-pointer hover:bg-white/[0.04]"
              }`}
            >
              <span
                className={`font-mono-tech text-[9px] tabular-nums transition-colors ${
                  isActive
                    ? "font-bold text-[var(--text-primary)]"
                    : "text-[var(--text-muted)] group-hover:text-[var(--text-secondary)]"
                }`}
              >
                {bin.count}
              </span>
              <div className="flex w-full flex-1 items-end">
                <div
                  className="w-full rounded-t-[3px] transition-all duration-200"
                  style={{
                    height: `${pct}%`,
                    backgroundColor: isActive
                      ? "#34D399"
                      : bin.count > 0
                        ? accentColor
                        : "rgba(148,163,184,0.18)",
                    opacity: activeBinId && !isActive ? 0.35 : 0.9,
                    boxShadow: isActive ? "0 0 10px rgba(52,211,153,0.45)" : undefined,
                  }}
                />
              </div>
              <span
                className={`truncate font-mono-tech text-[9px] ${
                  isActive
                    ? "font-semibold text-emerald-300"
                    : "text-[var(--text-muted)]"
                }`}
              >
                {bin.label}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export interface BoulderIntelligenceChartsProps {
  sizeBins: HistogramBin[];
  confidenceBins: HistogramBin[];
  areaBins: HistogramBin[];
  activeBin: HistogramBin | null;
  onToggleBin: (bin: HistogramBin) => void;
  onClearBin: () => void;
}

export function BoulderIntelligenceCharts({
  sizeBins,
  confidenceBins,
  areaBins,
  activeBin,
  onToggleBin,
  onClearBin,
}: BoulderIntelligenceChartsProps) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 px-0.5">
        <span className="font-mono-tech text-[10px] tracking-[0.14em] text-[var(--text-muted)] uppercase">
          Interactive Distributions · Click a bar to highlight on terrain
        </span>
        {activeBin && (
          <button
            type="button"
            onClick={onClearBin}
            className="inline-flex items-center gap-1 rounded border border-emerald-400/40 bg-emerald-500/15 px-2 py-0.5 font-mono-tech text-[10px] text-emerald-200 transition-colors hover:bg-emerald-500/25"
          >
            <span>
              {activeBin.rangeLabel} ({activeBin.count})
            </span>
            <X className="h-3 w-3" />
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
        <SingleHistogramCard
          title="Size Distribution"
          subtitle="Equivalent diameter (m)"
          bins={sizeBins}
          accentColor="#38BDF8"
          activeBinId={activeBin?.id ?? null}
          onSelectBin={onToggleBin}
        />
        <SingleHistogramCard
          title="Detection Confidence"
          subtitle="Model confidence (not accuracy)"
          bins={confidenceBins}
          accentColor="#A78BFA"
          activeBinId={activeBin?.id ?? null}
          onSelectBin={onToggleBin}
        />
        <SingleHistogramCard
          title="Area Distribution"
          subtitle="Footprint area (m²)"
          bins={areaBins}
          accentColor="#FBBF24"
          activeBinId={activeBin?.id ?? null}
          onSelectBin={onToggleBin}
        />
      </div>
    </div>
  );
}
