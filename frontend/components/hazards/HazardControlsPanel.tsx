"use client";

import React from "react";
import { RefreshCw, RotateCcw, ShieldAlert } from "lucide-react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button, ErrorBanner, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import { formatPercent } from "@/lib/utilities/format";
import type { HazardAreaStat, HazardConfigurationInput, HazardSummaryResponse } from "@/types/lunaris";

const PRESETS: Record<string, { label: string; cfg: Partial<HazardConfigurationInput> }> = {
  conservative: {
    label: "Conservative (Illustrative)",
    cfg: {
      config_version: "v3.1-conservative-illustrative",
      diameter_low_upper_m: 1.5,
      diameter_high_above_m: 3.0,
      density_low_upper_per_100m2: 1.5,
      density_high_above_per_100m2: 4.0,
      slope_low_upper_deg: 4.0,
      slope_high_above_deg: 8.0,
    },
  },
  default: {
    label: "Default Lock (Illustrative)",
    cfg: {
      config_version: "v3.1-default",
      diameter_low_upper_m: 2.0,
      diameter_high_above_m: 4.0,
      density_low_upper_per_100m2: 2.0,
      density_high_above_per_100m2: 5.0,
      slope_low_upper_deg: 5.0,
      slope_high_above_deg: 10.0,
    },
  },
  permissive: {
    label: "Permissive (Illustrative)",
    cfg: {
      config_version: "v3.1-permissive-illustrative",
      diameter_low_upper_m: 2.5,
      diameter_high_above_m: 5.0,
      density_low_upper_per_100m2: 3.0,
      density_high_above_per_100m2: 7.0,
      slope_low_upper_deg: 7.0,
      slope_high_above_deg: 14.0,
    },
  },
};

export function HazardControlsPanel({
  draft,
  summary,
  isPending,
  error,
  onUpdateDraft,
  onReset,
  onApply,
}: {
  draft: HazardConfigurationInput;
  summary?: HazardSummaryResponse;
  isPending: boolean;
  error?: string | null;
  onUpdateDraft: (patch: Partial<HazardConfigurationInput>) => void;
  onReset: () => void;
  onApply: (overrideCfg?: HazardConfigurationInput) => void;
}) {
  const stats = summary?.area_stats ?? {};
  const high = stats.HIGH_MAPPED_HAZARD as HazardAreaStat | undefined;
  const caution = stats.CAUTION as HazardAreaStat | undefined;
  const low = stats.LOW_MAPPED_HAZARD as HazardAreaStat | undefined;
  const unknown = stats.UNKNOWN as HazardAreaStat | undefined;

  const chartData = [
    { name: "HIGH", pct: high?.pct_of_observed ?? 0, color: "#D62828" },
    { name: "CAUTION", pct: caution?.pct_of_observed ?? 0, color: "#E9C46A" },
    { name: "LOW", pct: low?.pct_of_observed ?? 0, color: "#2A9D8F" },
    { name: "UNKNOWN", pct: unknown?.pct_of_observed ?? 0, color: "#6C757D" },
  ];

  const applyPreset = (key: string) => {
    const patch = PRESETS[key]?.cfg;
    if (!patch) return;
    const next = { ...draft, ...patch };
    onUpdateDraft(patch);
    onApply(next);
  };

  return (
    <div className="flex flex-col gap-3">
      {/* Presets */}
      <PanelCard>
        <SectionHeader
          title="Dynamic Hazard Thresholds"
          subtitle="Presets are illustrative only (not certified lander standards)"
        />
        <div className="space-y-2.5 p-3 text-xs">
          <div className="flex flex-wrap gap-1.5">
            <Button size="xs" variant="secondary" onClick={() => applyPreset("conservative")}>
              Conservative
            </Button>
            <Button size="xs" variant="secondary" onClick={() => applyPreset("default")}>
              Default
            </Button>
            <Button size="xs" variant="secondary" onClick={() => applyPreset("permissive")}>
              Permissive
            </Button>
            <Button size="xs" variant="ghost" onClick={onReset} title="Reset draft thresholds">
              <RotateCcw className="h-3 w-3" />
              Reset
            </Button>
          </div>

          {/* Mode & Diameter Metric */}
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1 text-[11px]">
              <span className="text-[var(--text-secondary)]">Analysis Mode</span>
              <select
                aria-label="Hazard analysis mode"
                value={draft.mode ?? "terrain_inclusive"}
                onChange={(e) =>
                  onUpdateDraft({ mode: e.target.value as "terrain_inclusive" | "boulder_only" })
                }
                className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 text-xs"
              >
                <option value="terrain_inclusive">Terrain-Inclusive</option>
                <option value="boulder_only">Boulder-Only</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-[11px]">
              <span className="text-[var(--text-secondary)]">Diameter Metric</span>
              <select
                aria-label="Diameter metric"
                value={draft.diameter_metric ?? "feret_max_m"}
                onChange={(e) =>
                  onUpdateDraft({ diameter_metric: e.target.value as "feret_max_m" | "equivalent_diameter_m" })
                }
                className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2 py-1 text-xs"
              >
                <option value="feret_max_m">Feret Max (m)</option>
                <option value="equivalent_diameter_m">Equiv. Circular (m)</option>
              </select>
            </label>
          </div>

          {/* Numeric Threshold Controls */}
          <ThresholdSliderRow
            label="Diameter Caution Cutoff (m)"
            value={draft.diameter_low_upper_m ?? 2.0}
            min={0.5}
            max={6.0}
            step={0.1}
            onChange={(v) => onUpdateDraft({ diameter_low_upper_m: v })}
          />
          <ThresholdSliderRow
            label="Diameter High Hazard Cutoff (m)"
            value={draft.diameter_high_above_m ?? 4.0}
            min={1.0}
            max={12.0}
            step={0.1}
            onChange={(v) => onUpdateDraft({ diameter_high_above_m: v })}
          />
          <ThresholdSliderRow
            label="Density Caution (/100 m^2)"
            value={draft.density_low_upper_per_100m2 ?? 2.0}
            min={0.5}
            max={10.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ density_low_upper_per_100m2: v })}
          />
          <ThresholdSliderRow
            label="Density High Hazard (/100 m^2)"
            value={draft.density_high_above_per_100m2 ?? 5.0}
            min={1.0}
            max={20.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ density_high_above_per_100m2: v })}
          />
          <ThresholdSliderRow
            label="Slope Caution Cutoff (deg)"
            value={draft.slope_low_upper_deg ?? 5.0}
            min={1.0}
            max={20.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ slope_low_upper_deg: v })}
          />
          <ThresholdSliderRow
            label="Slope High Hazard Cutoff (deg)"
            value={draft.slope_high_above_deg ?? 10.0}
            min={2.0}
            max={35.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ slope_high_above_deg: v })}
          />
          <ThresholdSliderRow
            label="Obstacle Buffer Radius (m)"
            value={draft.obstacle_buffer_m ?? 0.0}
            min={0.0}
            max={5.0}
            step={0.25}
            onChange={(v) => onUpdateDraft({ obstacle_buffer_m: v })}
          />

          <div className="flex items-center justify-between pt-1">
            <span className="font-mono-tech text-[10px] text-[var(--text-secondary)]">
              Zero AI re-runs (cached spatial layers)
            </span>
            <Button variant="primary" size="sm" disabled={isPending} onClick={() => onApply()}>
              <RefreshCw className={`h-3.5 w-3.5 ${isPending ? "animate-spin" : ""}`} />
              {isPending ? "Recalculating..." : "Apply Thresholds"}
            </Button>
          </div>
          {error && <ErrorBanner title="Recalculation Failed" detail={error} />}
        </div>
      </PanelCard>

      {/* Hazard Class Summary */}
      <PanelCard>
        <SectionHeader
          title="Mapped Hazard Summary"
          subtitle={
            summary
              ? `Version h${summary.hazard_version} • ${
                  summary.cache_hit
                    ? summary.processing_duration_ms && summary.processing_duration_ms > 0
                      ? `Cached (${summary.processing_duration_ms.toFixed(1)} ms)`
                      : "Cached Result"
                    : summary.processing_duration_ms && summary.processing_duration_ms > 0
                      ? `${summary.processing_duration_ms.toFixed(1)} ms (Computed)`
                      : "Previously Computed (Timing N/A)"
                }`
              : "Awaiting analysis results"
          }
        />
        <div className="space-y-3 p-3 text-xs">
          {summary && (
            <>
              <div className="h-32 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} layout="vertical" margin={{ top: 0, right: 16, left: 4, bottom: 0 }}>
                    <XAxis type="number" domain={[0, 100]} tick={{ fill: "#93A4B8", fontSize: 10 }} unit="%" />
                    <YAxis type="category" dataKey="name" width={64} tick={{ fill: "#EDF2F7", fontSize: 10 }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#101620", borderColor: "#263344", fontSize: 11 }}
                      formatter={(val: unknown) => [`${Number(val).toFixed(1)}%`, "Observed Area"]}
                    />
                    <Bar dataKey="pct" radius={[0, 3, 3, 0]} isAnimationActive={false}>
                      {chartData.map((d) => (
                        <Cell key={d.name} fill={d.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="grid grid-cols-2 gap-2 font-mono-tech text-[11px]">
                <div className="rounded border border-[#d62828]/40 bg-[#d62828]/10 p-2">
                  <div className="text-[#ff8a8a]">HIGH MAPPED</div>
                  <div className="mt-0.5 font-semibold">{formatPercent(high?.pct_of_observed)}</div>
                  <div className="text-[10px] text-[var(--text-secondary)]">
                    {high?.area_m2?.toFixed(0) ?? "0"} m^2
                  </div>
                </div>
                <div className="rounded border border-[#e9c46a]/40 bg-[#e9c46a]/10 p-2">
                  <div className="text-[#f2d27f]">CAUTION</div>
                  <div className="mt-0.5 font-semibold">{formatPercent(caution?.pct_of_observed)}</div>
                  <div className="text-[10px] text-[var(--text-secondary)]">
                    {caution?.area_m2?.toFixed(0) ?? "0"} m^2
                  </div>
                </div>
                <div className="rounded border border-[#2a9d8f]/40 bg-[#2a9d8f]/10 p-2">
                  <div className="text-[#5ad4c4]">LOW MAPPED</div>
                  <div className="mt-0.5 font-semibold">{formatPercent(low?.pct_of_observed)}</div>
                  <div className="text-[10px] text-[var(--text-secondary)]">
                    {low?.area_m2?.toFixed(0) ?? "0"} m^2
                  </div>
                </div>
                <div className="rounded border border-[#6c757d]/40 bg-[#6c757d]/10 p-2">
                  <div className="text-[var(--text-secondary)]">UNKNOWN</div>
                  <div className="mt-0.5 font-semibold">{formatPercent(unknown?.pct_of_observed)}</div>
                  <div className="text-[10px] text-[var(--text-secondary)]">
                    {unknown?.area_m2?.toFixed(0) ?? "0"} m^2
                  </div>
                </div>
              </div>

              {!summary.safeguard_low_hazard_supported && (
                <div className="flex items-start gap-2 rounded border border-[#e9c46a]/40 bg-[#e9c46a]/10 p-2 text-[11px] text-[#f2d27f]">
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>
                    LOW_MAPPED_HAZARD remains blocked (0%): EXP-C detector has not passed Stage 02 G1 and 5 px
                    floor (3.0 m at 0.6 m/px) exceeds 2.0 m mission threshold.
                  </span>
                </div>
              )}
            </>
          )}
        </div>
      </PanelCard>
    </div>
  );
}

function ThresholdSliderRow({
  label,
  value,
  min,
  max,
  step,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (val: number) => void;
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2 text-[11px]">
        <span className="text-[var(--text-secondary)]">{label}</span>
        <input
          type="number"
          aria-label={label}
          min={min}
          max={max}
          step={step}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="w-16 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-1.5 py-0.5 text-right font-mono-tech text-[11px]"
        />
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1 w-full accent-[var(--accent-primary)]"
      />
    </div>
  );
}
