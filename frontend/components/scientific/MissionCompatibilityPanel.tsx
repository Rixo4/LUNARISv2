"use client";

import React from "react";
import { Compass, ShieldAlert } from "lucide-react";
import { Button, ErrorBanner, MetricRow, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { MissionRequirementsInput } from "@/types/lunaris";

const MISSION_PRESETS: Record<string, Partial<MissionRequirementsInput>> = {
  general: {
    mission_id: "apollo17_general_screening",
    display_name: "General Lunar Screening (Illustrative)",
    min_hazardous_diameter_m: 2.0,
    max_acceptable_slope_deg: 10.0,
    min_required_recall: 0.85,
  },
  rover: {
    mission_id: "rover_small_obstacle_illustrative",
    display_name: "Small-Obstacle Rover Screening (Illustrative)",
    min_hazardous_diameter_m: 0.5,
    max_acceptable_slope_deg: 12.0,
    min_required_recall: 0.9,
  },
  lander: {
    mission_id: "lander_macro_screening_illustrative",
    display_name: "Lander Macro-Hazard Screening (Illustrative)",
    min_hazardous_diameter_m: 1.5,
    max_acceptable_slope_deg: 8.0,
    min_required_recall: 0.9,
  },
};

export function MissionCompatibilityPanel({
  draft,
  result,
  gsdMPerPx,
  isPending,
  error,
  onUpdateDraft,
  onAssess,
}: {
  draft: MissionRequirementsInput;
  result?: Record<string, unknown> | null;
  gsdMPerPx: number | null;
  isPending: boolean;
  error?: string | null;
  onUpdateDraft: (patch: Partial<MissionRequirementsInput>) => void;
  onAssess: (req: MissionRequirementsInput) => void;
}) {
  const minDiam = draft.min_hazardous_diameter_m ?? 2.0;
  const nominalExtentPx = gsdMPerPx && gsdMPerPx > 0 ? minDiam / gsdMPerPx : null;
  const compatStatus = String(result?.overall_status ?? result?.status ?? "UNASSESSED");
  const reasons = (result?.reasons as string[] | undefined) ?? (result?.explanations as string[] | undefined) ?? [];

  return (
    <PanelCard>
      <SectionHeader
        title="Mission Compatibility Screening"
        subtitle="Illustrative screening profiles (Stage 06 footprint landing sim not active)"
      />
      <div className="space-y-2.5 p-3 text-xs">
        <div className="flex flex-wrap gap-1.5">
          <Button
            size="xs"
            variant="secondary"
            onClick={() => {
              const next = { ...draft, ...MISSION_PRESETS.general };
              onUpdateDraft(MISSION_PRESETS.general);
              onAssess(next);
            }}
          >
            General (2.0m)
          </Button>
          <Button
            size="xs"
            variant="secondary"
            onClick={() => {
              const next = { ...draft, ...MISSION_PRESETS.rover };
              onUpdateDraft(MISSION_PRESETS.rover);
              onAssess(next);
            }}
          >
            Rover (0.5m)
          </Button>
          <Button
            size="xs"
            variant="secondary"
            onClick={() => {
              const next = { ...draft, ...MISSION_PRESETS.lander };
              onUpdateDraft(MISSION_PRESETS.lander);
              onAssess(next);
            }}
          >
            Lander (1.5m)
          </Button>
        </div>

        <div className="grid grid-cols-2 gap-2 text-[11px]">
          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Min Obstacle (m)</span>
            <input
              type="number"
              min={0.1}
              max={20}
              step={0.1}
              value={minDiam}
              onChange={(e) => onUpdateDraft({ min_hazardous_diameter_m: Number(e.target.value) })}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 font-mono-tech"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[var(--text-secondary)]">Max Slope (deg)</span>
            <input
              type="number"
              min={0}
              max={45}
              step={0.5}
              value={draft.max_acceptable_slope_deg ?? 10.0}
              onChange={(e) => onUpdateDraft({ max_acceptable_slope_deg: Number(e.target.value) })}
              className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2 py-1 font-mono-tech"
            />
          </label>
        </div>

        <MetricRow
          label="Source Imagery GSD"
          value={gsdMPerPx ? `${gsdMPerPx.toFixed(2)} m/px` : "Unavailable"}
          muted={!gsdMPerPx}
        />
        <MetricRow
          label="Nominal Pixel Extent"
          value={nominalExtentPx !== null ? `${nominalExtentPx.toFixed(1)} px` : "Unavailable"}
        />

        <div className="flex justify-end">
          <Button size="sm" variant="primary" disabled={isPending} onClick={() => onAssess(draft)}>
            <Compass className="h-3.5 w-3.5" />
            {isPending ? "Assessing..." : "Assess Compatibility"}
          </Button>
        </div>

        {error && <ErrorBanner title="Compatibility Assessment Failed" detail={error} />}

        {result && (
          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-2.5 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">Compatibility Status:</span>
              <span className="rounded border border-[var(--accent-primary)]/40 bg-[var(--accent-primary)]/12 px-2 py-0.5 font-mono-tech font-semibold text-[var(--accent-primary)]">
                {compatStatus}
              </span>
            </div>
            {reasons.length > 0 && (
              <ul className="mt-2 list-disc space-y-1 pl-4 text-[var(--text-secondary)]">
                {reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        <p className="flex items-start gap-1.5 text-[10px] text-[var(--text-secondary)]">
          <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0 text-[#f2d27f]" />
          <span>Empirical model detectability is checked separately from geometric pixel span; sub-metre rover certification requires finer imagery.</span>
        </p>
      </div>
    </PanelCard>
  );
}
