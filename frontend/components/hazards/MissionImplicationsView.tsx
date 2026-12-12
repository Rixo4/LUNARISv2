"use client";

import React from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight, Compass, ShieldAlert } from "lucide-react";
import { Button, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { HazardIntelligenceSynthesis } from "@/lib/hazards/hazardIntelligenceModel";

export function MissionImplicationsView({
  synthesis,
}: {
  synthesis: HazardIntelligenceSynthesis;
}) {
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-2.5 rounded-md border border-[var(--hazard-caution)]/45 bg-[var(--hazard-caution)]/10 px-4 py-3 text-xs">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[var(--status-amber-text)]" />
        <div>
          <div className="font-semibold text-[var(--status-amber-text)]">
            No Binary SAFE / UNSAFE Conclusion or Composite Safety Score
          </div>
          <p className="mt-0.5 text-[var(--text-secondary)]">
            LUNARIS translates hazard measurements and missing evidence into mission-planning implications without
            collapsing unresolved uncertainties into a single synthetic safety percentage.
          </p>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {synthesis.implications.map((imp) => (
          <PanelCard key={imp.id}>
            <SectionHeader
              title={imp.title}
              subtitle={`Basis: ${imp.scientificBasis}`}
              action={
                imp.severity === "critical_gap" ? (
                  <AlertTriangle className="h-4 w-4 text-[var(--status-red-text)]" />
                ) : (
                  <Compass className="h-4 w-4 text-[var(--status-amber-text)]" />
                )
              }
            />
            <div className="space-y-3 p-3.5 text-xs">
              <p className="leading-relaxed text-[var(--text-primary)]">{imp.implication}</p>
              <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5 text-[11px]">
                <span className="font-semibold text-[var(--text-primary)]">Required to Resolve: </span>
                <span className="text-[var(--text-secondary)]">{imp.missingOrRequiredEvidence}</span>
              </div>
              {imp.recommendedTargetRoute && (
                <div className="flex justify-end">
                  <Link href={imp.recommendedTargetRoute.href}>
                    <Button size="xs" variant="secondary">
                      {imp.recommendedTargetRoute.label}
                      <ArrowRight className="h-3 w-3" />
                    </Button>
                  </Link>
                </div>
              )}
            </div>
          </PanelCard>
        ))}
      </div>
    </div>
  );
}
