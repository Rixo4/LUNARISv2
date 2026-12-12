"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, RefreshCw, RotateCcw, SlidersHorizontal } from "lucide-react";
import { Button, ErrorBanner, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import { computeThresholdChangeDiff, validateHazardThresholds } from "@/lib/hazards/thresholdValidation";
import type { HazardConfigurationInput, HazardSummaryResponse } from "@/types/lunaris";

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

export function AnalysisSettingsPanel({
  draft,
  summary,
  gsdMPerPx,
  g1Passed,
  isPending,
  error,
  onUpdateDraft,
  onReset,
  onApply,
}: {
  draft: HazardConfigurationInput;
  summary?: HazardSummaryResponse;
  gsdMPerPx: number | null;
  g1Passed: boolean;
  isPending: boolean;
  error?: string | null;
  onUpdateDraft: (patch: Partial<HazardConfigurationInput>) => void;
  onReset: () => void;
  onApply: (overrideCfg?: HazardConfigurationInput) => void;
}) {
  const validation = validateHazardThresholds(draft, gsdMPerPx, g1Passed);
  const diffs = computeThresholdChangeDiff(summary?.threshold_config, draft);

  const applyPreset = (key: string) => {
    const patch = PRESETS[key]?.cfg;
    if (!patch) return;
    const next = { ...draft, ...patch };
    onUpdateDraft(patch);
    const v = validateHazardThresholds(next, gsdMPerPx, g1Passed);
    if (v.valid) {
      onApply(next);
    }
  };

  return (
    <PanelCard>
      <SectionHeader
        title="Analysis Settings"
        subtitle="Threshold screening parameters (presets are illustrative only)"
        action={<SlidersHorizontal className="h-4 w-4 text-[var(--accent-primary)]" />}
      />
      <div className="space-y-3 p-3.5 text-xs">
        <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5 text-[11px] leading-relaxed text-[var(--text-secondary)]">
          Adjusting cutoffs reclassifies existing spatial layers (<span className="font-mono-tech">0</span> AI re-runs).
          Changes only alter mapped Caution/High boundaries and cannot unlock{" "}
          <span className="font-mono-tech">LOW_MAPPED_HAZARD</span> while detector validation gate{" "}
          <span className="font-mono-tech">G1</span> or resolution floors remain unmet.
        </div>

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

        <div className="grid grid-cols-2 gap-2">
          <label className="flex flex-col gap-1 text-[11px]">
            <span className="text-[var(--text-secondary)]">Analysis Mode</span>
            <select
              aria-label="Hazard analysis mode"
              value={draft.mode ?? "terrain_inclusive"}
              onChange={(e) => onUpdateDraft({ mode: e.target.value as "terrain_inclusive" | "boulder_only" })}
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

        <div className="grid gap-2.5 sm:grid-cols-2">
          <SettingInputRow
            label="Diameter Caution (m)"
            value={draft.diameter_low_upper_m ?? 2.0}
            min={0.5}
            max={12.0}
            step={0.1}
            onChange={(v) => onUpdateDraft({ diameter_low_upper_m: v })}
          />
          <SettingInputRow
            label="Diameter High Hazard (m)"
            value={draft.diameter_high_above_m ?? 4.0}
            min={0.6}
            max={15.0}
            step={0.1}
            onChange={(v) => onUpdateDraft({ diameter_high_above_m: v })}
          />
          <SettingInputRow
            label="Density Caution (/100 m^2)"
            value={draft.density_low_upper_per_100m2 ?? 2.0}
            min={0}
            max={20.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ density_low_upper_per_100m2: v })}
          />
          <SettingInputRow
            label="Density High (/100 m^2)"
            value={draft.density_high_above_per_100m2 ?? 5.0}
            min={0.5}
            max={30.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ density_high_above_per_100m2: v })}
          />
          <SettingInputRow
            label="Slope Caution (deg)"
            value={draft.slope_low_upper_deg ?? 5.0}
            min={0.5}
            max={40.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ slope_low_upper_deg: v })}
          />
          <SettingInputRow
            label="Slope High Hazard (deg)"
            value={draft.slope_high_above_deg ?? 10.0}
            min={1.0}
            max={45.0}
            step={0.5}
            onChange={(v) => onUpdateDraft({ slope_high_above_deg: v })}
          />
          <SettingInputRow
            label="Obstacle Buffer Radius (m)"
            value={draft.obstacle_buffer_m ?? 0.0}
            min={0.0}
            max={25.0}
            step={0.25}
            onChange={(v) => onUpdateDraft({ obstacle_buffer_m: v })}
          />
        </div>

        {/* Validation Blocking Errors */}
        {!validation.valid && (
          <div
            role="alert"
            className="rounded-[4px] border border-[var(--hazard-high)]/50 bg-[var(--hazard-high)]/10 p-2.5 text-[11px] text-[var(--status-red-text)]"
          >
            <div className="font-semibold">Invalid Threshold Combination</div>
            <ul className="mt-1 space-y-0.5">
              {validation.errors.map((err, idx) => (
                <li key={idx}>• {err}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Scientific Warnings */}
        {validation.warnings.length > 0 && (
          <div className="rounded-[4px] border border-[var(--hazard-caution)]/45 bg-[var(--hazard-caution)]/10 p-2.5 text-[11px] text-[var(--status-amber-text)]">
            <div className="flex items-center gap-1.5 font-semibold">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span>Scientific Caveats</span>
            </div>
            <ul className="mt-1 space-y-0.5 text-[var(--text-secondary)]">
              {validation.warnings.map((w, idx) => (
                <li key={idx}>• {w}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Pending Changes Preview */}
        {diffs.length > 0 ? (
          <div className="rounded-[4px] border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/8 p-2.5 text-[11px]">
            <div className="font-semibold text-[var(--text-primary)]">
              What Will Change When Applied ({diffs.length})
            </div>
            <ul className="mt-1.5 space-y-1.5">
              {diffs.map((d) => (
                <li key={String(d.field)} className="text-[var(--text-secondary)]">
                  <span className="font-medium text-[var(--text-primary)]">{d.label}:</span>{" "}
                  <span className="font-mono-tech">{d.previousDisplay}</span> →{" "}
                  <span className="font-mono-tech text-[var(--accent-primary)]">{d.nextDisplay}</span>{" "}
                  <span className="uppercase text-[10px] text-[var(--text-muted)]">({d.direction})</span> —{" "}
                  {d.impactExplanation}
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
            <CheckCircle2 className="h-3.5 w-3.5 text-[var(--status-green-text)]" />
            <span>Draft matches active version h{summary?.hazard_version ?? 1}.</span>
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          <Button
            variant="primary"
            size="sm"
            disabled={isPending || !validation.valid}
            onClick={() => onApply()}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isPending ? "animate-spin" : ""}`} />
            {isPending ? "Recalculating…" : "Apply Thresholds"}
          </Button>
        </div>
        {error && <ErrorBanner title="Recalculation Failed" detail={error} />}
      </div>
    </PanelCard>
  );
}

function SettingInputRow({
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
    <label className="block space-y-1 text-[11px]">
      <span className="text-[var(--text-secondary)]">{label}</span>
      <input
        type="number"
        aria-label={label}
        min={min}
        max={max}
        step={step}
        value={Number.isFinite(value) ? value : 0}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5 py-1.5 font-mono-tech text-xs text-[var(--text-primary)]"
      />
    </label>
  );
}
