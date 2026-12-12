"use client";

import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Compass,
  HelpCircle,
  Layers,
  MapPin,
  ShieldAlert,
} from "lucide-react";
import { EpistemicPill } from "@/components/hazards/EpistemicPill";
import { Button, PanelCard, SectionHeader } from "@/components/ui/Primitives";
import type { HazardIntelligenceSynthesis } from "@/lib/hazards/hazardIntelligenceModel";
import type { ExperienceLevel } from "@/stores/workspaceStore";

export function AssessmentOverviewView({
  synthesis,
  experienceLevel,
  analysisId,
  revisionId,
  hazardVersion,
  onNavigateView,
}: {
  synthesis: HazardIntelligenceSynthesis;
  experienceLevel: ExperienceLevel;
  analysisId: string | null;
  revisionId: string;
  hazardVersion: number;
  onNavigateView: (view: "map" | "scenarios" | "evidence" | "implications" | "reports") => void;
}) {
  const { overview, stats, scenarios } = synthesis;
  const topScenarios = scenarios.slice(0, 3);
  const isGuided = experienceLevel === "guided";

  return (
    <div className="space-y-4">
      {/* Contextual Guided Banner */}
      {isGuided && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[var(--accent-primary)]/35 bg-[var(--accent-primary)]/8 px-4 py-3 text-xs">
          <div className="flex items-start gap-2.5">
            <Compass className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent-primary)]" />
            <div>
              <div className="font-semibold text-[var(--text-primary)]">
                Guided Assessment Summary — How to Read These Findings
              </div>
              <p className="mt-0.5 text-[var(--text-secondary)]">
                This overview summarizes what the AI detector and DEM actually observed, separates mapped hazards from{" "}
                <strong className="text-[var(--text-primary)]">unclassified gaps</strong>, and explains what actions
                should happen before mission planning.
              </p>
            </div>
          </div>
          <Button size="sm" variant="primary" onClick={() => onNavigateView("map")}>
            Explore Interactive Map
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      )}

      {/* Executive Narrative Header Card */}
      <PanelCard>
        <SectionHeader
          title="Assessment Overview"
          subtitle={`${synthesis.datasetName} · ${analysisId ?? "No session"} · Revision ${revisionId} (h${hazardVersion})`}
          action={<EpistemicPill status={synthesis.epistemicStatus} />}
        />
        <div className="grid gap-4 p-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-8">
            <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3.5">
              <div className="font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                1. What the System Examined
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-primary)]">{overview.examinedSummary}</p>
            </div>

            <div className="grid gap-3 md:grid-cols-2">
              <div className="rounded-[4px] border border-[var(--hazard-high)]/30 bg-[var(--hazard-high)]/6 p-3.5">
                <div className="flex items-center gap-1.5 font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--status-red-text)]">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  <span>2. Potential Hazards Detected</span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-primary)]">
                  {overview.detectedHazardsSummary}
                </p>
              </div>

              <div className="rounded-[4px] border border-[var(--hazard-unknown)]/35 bg-[var(--hazard-unknown)]/8 p-3.5">
                <div className="flex items-center gap-1.5 font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  <HelpCircle className="h-3.5 w-3.5" />
                  <span>3. Unclassified Terrain</span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-primary)]">
                  {overview.unclassifiedSummary}
                </p>
              </div>
            </div>

            <div className="rounded-[4px] border border-[var(--hazard-caution)]/35 bg-[var(--hazard-caution)]/8 p-3.5">
              <div className="flex items-center gap-1.5 font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--status-amber-text)]">
                <AlertTriangle className="h-3.5 w-3.5" />
                <span>4. What Current Scientific Limitations Mean</span>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-[var(--text-primary)]">
                {overview.limitationsMeaning}
              </p>
            </div>
          </div>

          {/* Right Column: Spatial Coverage Bar + Regions Needing Attention */}
          <div className="space-y-3 lg:col-span-4">
            <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3.5">
              <div className="flex items-center justify-between">
                <span className="font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  Mapped vs. Unclassified Area
                </span>
                <span className="font-mono-tech text-[11px] text-[var(--text-muted)]">
                  {stats.boulderCount} AI boulders
                </span>
              </div>

              {/* Honest Proportional Breakdown Bar */}
              <div
                aria-label="Observed hazard coverage breakdown"
                className="mt-2.5 flex h-2.5 w-full overflow-hidden rounded-[2px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
              >
                {stats.highPct > 0 && (
                  <div
                    style={{ width: `${stats.highPct}%`, backgroundColor: "var(--hazard-high)" }}
                    title={`High Mapped: ${stats.highPct.toFixed(1)}%`}
                  />
                )}
                {stats.cautionPct > 0 && (
                  <div
                    style={{ width: `${stats.cautionPct}%`, backgroundColor: "var(--hazard-caution)" }}
                    title={`Caution: ${stats.cautionPct.toFixed(1)}%`}
                  />
                )}
                {stats.lowPct > 0 && (
                  <div
                    style={{ width: `${stats.lowPct}%`, backgroundColor: "var(--hazard-low)" }}
                    title={`Low Mapped: ${stats.lowPct.toFixed(1)}%`}
                  />
                )}
                {stats.unknownPct > 0 && (
                  <div
                    style={{ width: `${stats.unknownPct}%`, backgroundColor: "var(--hazard-unknown)" }}
                    title={`Unknown (Unclassified): ${stats.unknownPct.toFixed(1)}%`}
                  />
                )}
              </div>

              <div className="mt-2.5 grid grid-cols-2 gap-1.5 font-mono-tech text-[11px]">
                <div className="text-[var(--status-red-text)]">◆ High Mapped: {stats.highPct.toFixed(1)}%</div>
                <div className="text-[var(--status-amber-text)]">▲ Caution: {stats.cautionPct.toFixed(1)}%</div>
                <div className="text-[var(--status-green-text)]">
                  ● Low: {stats.lowPct.toFixed(1)}%{!stats.safeguardLowSupported ? " (Withheld)" : ""}
                </div>
                <div className="text-[var(--text-secondary)]">? Unknown: {stats.unknownPct.toFixed(1)}%</div>
              </div>
            </div>

            <div className="rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3.5">
              <div className="flex items-center gap-1.5 font-display text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                <MapPin className="h-3.5 w-3.5 text-[var(--accent-primary)]" />
                <span>Regions Needing Attention</span>
              </div>
              <ul className="mt-2 space-y-1.5 text-xs text-[var(--text-secondary)]">
                {overview.regionsNeedingAttention.map((item, idx) => (
                  <li key={idx} className="leading-snug">
                    • {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </PanelCard>

      {/* Evidence Balance + Next Actions */}
      <div className="grid gap-4 lg:grid-cols-12">
        <PanelCard className="lg:col-span-4">
          <SectionHeader
            title="Evidence Available"
            subtitle="Registered observational inputs"
            action={<CheckCircle2 className="h-4 w-4 text-[var(--status-green-text)]" />}
          />
          <ul className="space-y-2 p-3.5 text-xs text-[var(--text-secondary)]">
            {overview.availableEvidence.map((item, idx) => (
              <li key={idx} className="leading-relaxed text-[var(--text-primary)]">
                • {item}
              </li>
            ))}
          </ul>
        </PanelCard>

        <PanelCard className="lg:col-span-4">
          <SectionHeader
            title="Missing or Pending Evidence"
            subtitle="Prevents certified safety conclusions"
            action={<AlertTriangle className="h-4 w-4 text-[var(--status-amber-text)]" />}
          />
          <ul className="space-y-2 p-3.5 text-xs text-[var(--text-secondary)]">
            {overview.missingEvidence.map((item, idx) => (
              <li key={idx} className="leading-relaxed text-[var(--text-primary)]">
                • {item}
              </li>
            ))}
          </ul>
        </PanelCard>

        <PanelCard className="lg:col-span-4">
          <SectionHeader
            title="Recommended Next Actions"
            subtitle="Suggested investigation sequence"
            action={<Layers className="h-4 w-4 text-[var(--accent-primary)]" />}
          />
          <div className="space-y-3 p-3.5 text-xs">
            <ul className="space-y-2 text-[var(--text-primary)]">
              {overview.nextActions.map((item, idx) => (
                <li key={idx} className="leading-relaxed">
                  {idx + 1}. {item}
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap gap-2 pt-1">
              <Button size="xs" variant="primary" onClick={() => onNavigateView("map")}>
                Open Map Explorer
              </Button>
              <Button size="xs" variant="secondary" onClick={() => onNavigateView("scenarios")}>
                All Scenarios ({scenarios.length})
              </Button>
              <Button size="xs" variant="secondary" onClick={() => onNavigateView("reports")}>
                11-Section Report
              </Button>
            </div>
          </div>
        </PanelCard>
      </div>

      {/* Top Triggered Scenarios Preview */}
      {topScenarios.length > 0 && (
        <PanelCard>
          <SectionHeader
            title="Key Interpreted Scenarios"
            subtitle="Structured scientific explanations synthesized directly from current findings"
            action={
              <Button size="xs" variant="ghost" onClick={() => onNavigateView("scenarios")}>
                View All {scenarios.length} Scenarios →
              </Button>
            }
          />
          <div className="grid gap-3 p-3.5 md:grid-cols-3">
            {topScenarios.map((scn) => (
              <div
                key={scn.id}
                className="flex flex-col justify-between rounded-[4px] border border-[var(--border-subtle)] bg-[var(--bg-well)] p-3 text-xs"
              >
                <div className="space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold text-[var(--text-primary)]">{scn.title}</span>
                    <EpistemicPill status={scn.epistemicStatus} compact />
                  </div>
                  <p className="leading-relaxed text-[var(--text-secondary)]">{scn.finding}</p>
                </div>
                <div className="mt-2.5 border-t border-[var(--border-subtle)] pt-2 text-[11px] text-[var(--text-muted)]">
                  <strong className="text-[var(--text-secondary)]">Next:</strong> {scn.recommendedAction}
                </div>
              </div>
            ))}
          </div>
        </PanelCard>
      )}
    </div>
  );
}
