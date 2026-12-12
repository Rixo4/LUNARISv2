"use client";

import React from "react";
import { Crosshair, HelpCircle, ShieldAlert } from "lucide-react";
import { EpistemicPill } from "@/components/hazards/EpistemicPill";
import { PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { FeatureInspectionBrief } from "@/lib/hazards/featureInspection";

export function FeatureInspectionPanel({
  brief,
  isLoading,
  isProfessional,
}: {
  brief: FeatureInspectionBrief | null;
  isLoading: boolean;
  isProfessional: boolean;
}) {
  if (isLoading) {
    return (
      <PanelCard>
        <SectionHeader title="Feature Inspection" subtitle="Querying backend record…" />
        <div className="p-4 text-xs text-[var(--text-secondary)]">
          Retrieving authoritative coordinates, dimensions, and provenance flags…
        </div>
      </PanelCard>
    );
  }

  if (!brief) {
    return (
      <PanelCard>
        <SectionHeader title="Feature Inspection" subtitle="Select any boulder polygon or raster cell on the map" />
        <div className="space-y-2 p-4 text-xs text-[var(--text-secondary)]">
          <div className="flex items-center gap-2 font-medium text-[var(--text-primary)]">
            <Crosshair className="h-4 w-4 text-[var(--accent-primary)]" />
            <span>No feature currently selected</span>
          </div>
          <p className="leading-relaxed">
            Click a mapped boulder outline to inspect its AI polygon dimensions, confidence, and missing height status —
            or click any terrain cell to inspect slope, density, hazard class, and unknown-reason codes.
          </p>
        </div>
      </PanelCard>
    );
  }

  return (
    <PanelCard>
      <SectionHeader
        title={brief.title}
        subtitle={`ID: ${brief.featureId} · ${brief.classification}`}
        action={<EpistemicPill status={brief.epistemicStatus} compact />}
      />
      <div className="space-y-3 p-3.5 text-xs">
        <div className="grid gap-2 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-2.5 text-[11px]">
          <div>
            <span className="text-[var(--text-muted)]">Geographic Coordinates: </span>
            <span className="font-mono-tech text-[var(--text-primary)]">{brief.coordinatesDisplay}</span>
          </div>
          {isProfessional && (
            <div>
              <span className="text-[var(--text-muted)]">Projected Coords: </span>
              <span className="font-mono-tech text-[var(--text-secondary)]">{brief.projectedDisplay}</span>
            </div>
          )}
          <div>
            <span className="text-[var(--text-muted)]">Source Data: </span>
            <span className="text-[var(--text-secondary)]">{brief.sourceData}</span>
          </div>
        </div>

        {/* Dimensions (honest null preservation) */}
        <div className="space-y-1">
          <div className="font-display text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            Available Dimensions
          </div>
          <div className="divide-y divide-[var(--border-subtle)]/50 rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] px-2.5">
            {brief.dimensions.map((d) => (
              <div key={d.label} className="flex items-center justify-between gap-2 py-1.5 text-[11px]">
                <span className="text-[var(--text-secondary)]">{d.label}</span>
                <span
                  className={`font-mono-tech ${
                    d.isMissing ? "text-[var(--status-amber-text)]" : "text-[var(--text-primary)]"
                  }`}
                >
                  {d.value}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-2 text-[11px]">
          <div>
            <div className="font-semibold text-[var(--text-primary)]">Why This Feature Matters</div>
            <p className="mt-0.5 leading-relaxed text-[var(--text-secondary)]">{brief.whyItMatters}</p>
          </div>
          <div>
            <div className="font-semibold text-[var(--text-primary)]">Measurement Method & Confidence</div>
            <p className="mt-0.5 leading-relaxed text-[var(--text-secondary)]">
              {brief.measurementMethod} {brief.confidenceAndUncertainty}
            </p>
          </div>
          <div>
            <div className="font-semibold text-[var(--text-primary)]">Supporting Evidence</div>
            <ul className="mt-0.5 space-y-0.5 text-[var(--text-secondary)]">
              {brief.supportingEvidence.map((item, idx) => (
                <li key={idx}>• {item}</li>
              ))}
            </ul>
          </div>
          <div className="rounded-[4px] border border-[var(--hazard-caution)]/35 bg-[var(--hazard-caution)]/8 p-2">
            <div className="flex items-center gap-1.5 font-semibold text-[var(--status-amber-text)]">
              <HelpCircle className="h-3.5 w-3.5 shrink-0" />
              <span>What Remains Unknown</span>
            </div>
            <ul className="mt-1 space-y-0.5 text-[var(--text-secondary)]">
              {brief.whatRemainsUnknown.map((u, idx) => (
                <li key={idx}>• {u}</li>
              ))}
            </ul>
          </div>
          <div className="flex items-start gap-1.5 rounded-[4px] border border-[var(--accent-primary)]/35 bg-[var(--accent-primary)]/8 p-2 text-[var(--text-primary)]">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" />
            <div>
              <span className="font-semibold">Recommended Next Action: </span>
              <span className="text-[var(--text-secondary)]">{brief.recommendedNextAction}</span>
            </div>
          </div>
        </div>
      </div>
    </PanelCard>
  );
}
