"use client";

import React, { useState } from "react";
import { Filter, MapPin } from "lucide-react";
import { EpistemicPill } from "@/components/hazards/EpistemicPill";
import { EPISTEMIC_STATUS_META, type HazardIntelligenceSynthesis } from "@/lib/hazards/hazardIntelligenceModel";
import { Button, PanelCard, SectionHeader } from "@/components/ui/Primitives";

export function ScenarioIntelligenceView({
  synthesis,
  onInspectScenarioOnMap,
}: {
  synthesis: HazardIntelligenceSynthesis;
  onInspectScenarioOnMap: (layerIds: string[], featureId?: string) => void;
}) {
  const [categoryFilter, setCategoryFilter] = useState<"all" | "obstacle" | "terrain" | "evidence" | "validation">(
    "all"
  );

  const filtered =
    categoryFilter === "all"
      ? synthesis.scenarios
      : synthesis.scenarios.filter((s) => s.category === categoryFilter);

  return (
    <div className="space-y-4">
      {/* Epistemic Distinction Guide */}
      <PanelCard>
        <SectionHeader
          title="Epistemic Concepts — Kept Strictly Distinct"
          subtitle="LUNARIS never conflates unmapped or unobserved terrain with safe terrain"
        />
        <div className="grid gap-2 p-3.5 sm:grid-cols-2 lg:grid-cols-3">
          {(Object.keys(EPISTEMIC_STATUS_META) as Array<keyof typeof EPISTEMIC_STATUS_META>).map((statusKey) => (
            <div
              key={statusKey}
              className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5 text-[11px]"
            >
              <EpistemicPill status={statusKey} />
              <p className="mt-1.5 leading-snug text-[var(--text-secondary)]">
                {EPISTEMIC_STATUS_META[statusKey].description}
              </p>
            </div>
          ))}
        </div>
      </PanelCard>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5">
        <div className="flex items-center gap-2 text-xs text-[var(--text-primary)]">
          <Filter className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
          <span className="font-semibold">Interpreted Hazard Scenarios ({filtered.length})</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              { id: "all", label: "All Scenarios" },
              { id: "obstacle", label: "Obstacles & Clusters" },
              { id: "terrain", label: "Terrain & Slopes" },
              { id: "evidence", label: "Evidence Gaps" },
              { id: "validation", label: "Validation & Gates" },
            ] as const
          ).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setCategoryFilter(f.id)}
              className={`rounded-[3px] border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                categoryFilter === f.id
                  ? "border-[var(--accent-primary)]/60 bg-[var(--accent-primary)]/14 text-[var(--text-primary)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-well)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {/* Structured 6-Part Scenario Cards */}
      <div className="grid gap-4 lg:grid-cols-2">
        {filtered.map((scn) => (
          <PanelCard key={scn.id}>
            <SectionHeader
              title={scn.title}
              subtitle={`Scenario: ${scn.scenarioType}`}
              action={<EpistemicPill status={scn.epistemicStatus} compact />}
            />
            <div className="space-y-2.5 p-3.5 text-xs">
              <div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  1. Finding
                </div>
                <p className="mt-0.5 leading-relaxed text-[var(--text-primary)]">{scn.finding}</p>
              </div>
              <div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  2. Location
                </div>
                <p className="mt-0.5 leading-relaxed text-[var(--text-secondary)]">{scn.location}</p>
              </div>
              <div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  3. Scientific Significance
                </div>
                <p className="mt-0.5 leading-relaxed text-[var(--text-secondary)]">{scn.scientificSignificance}</p>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    4. Supporting Evidence
                  </div>
                  <p className="mt-0.5 text-[11px] leading-snug text-[var(--text-secondary)]">
                    {scn.supportingEvidence}
                  </p>
                </div>
                <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    5. Confidence & Limitations
                  </div>
                  <p className="mt-0.5 text-[11px] leading-snug text-[var(--text-secondary)]">
                    {scn.confidenceAndLimitations}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-[4px] border border-[var(--accent-primary)]/35 bg-[var(--accent-primary)]/8 px-2.5 py-2">
                <div className="text-[11px] text-[var(--text-primary)]">
                  <strong>6. Recommended Action:</strong> {scn.recommendedAction}
                </div>
                {scn.relatedLayerIds.length > 0 && (
                  <Button
                    size="xs"
                    variant="secondary"
                    onClick={() => onInspectScenarioOnMap(scn.relatedLayerIds, scn.relatedFeatureIds[0])}
                  >
                    <MapPin className="h-3 w-3" />
                    Inspect on Map
                  </Button>
                )}
              </div>
            </div>
          </PanelCard>
        ))}
      </div>
    </div>
  );
}
